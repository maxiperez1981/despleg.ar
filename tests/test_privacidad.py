"""Privacidad: qué ve el proveedor de IA, rótulos, descarga de datos y borrado de cuenta."""
import json
import os
import pathlib
from types import SimpleNamespace

import pytest

from desplegar.export_privacy import anonymize_export_text, ocultar_para_envio

URL = os.getenv("DATABASE_URL", "")
con_base = pytest.mark.skipif(not URL.split("?")[0].endswith("_test"), reason="necesita una base de prueba")

if URL.split("?")[0].endswith("_test"):
    import app
    from tests.test_teams import PASSWORD, frame, item_id, new_case, new_team, page, people, post, share  # noqa: F401
    from desplegar import accounts, teams

DATOS = ["ana@ejemplo.test", "11 5555 1234", "+34 612 345 678", "612 34 56 78", "600123456",
         "12345678Z", "X1234567L", "30.123.456", "20-12345678-3"]


def test_identifiers_are_hidden_and_put_back():
    texto = "Datos: " + " ; ".join(DATOS)
    _, oculto, reponer = ocultar_para_envio("sistema", texto)
    for dato in DATOS:
        assert dato not in oculto, dato
    assert reponer(oculto) == texto


def test_same_value_gets_same_mark_in_system_and_user():
    system, user, _ = ocultar_para_envio("escribí a ana@ejemplo.test", "soy ana@ejemplo.test y ana@ejemplo.test")
    assert user.count("[EMAIL-1]") == 2 and "[EMAIL-1]" in system


@pytest.mark.parametrize("texto", [
    "el presupuesto es $ 15.000.000", "son 30.123.456 pesos", "cuesta 2500000000 euros",
    "los años 2025 2026 2027", "nodo a1165432100b y f612345678c", "entre 2026-12-27 y 2027-01-05", "150.000 habitantes",
])
def test_amounts_years_and_ids_are_left_alone(texto):
    assert ocultar_para_envio("", texto)[1] == texto
    assert anonymize_export_text(texto)[0] == texto


@con_base
def test_provider_never_sees_the_data_but_the_person_does(monkeypatch):
    pedidos = []

    def create(**kwargs):
        pedidos.append(kwargs)
        enviado = kwargs["input"][1]["content"]
        return SimpleNamespace(output_text=json.dumps({"eco": enviado.splitlines()[0]}))

    monkeypatch.setattr(app, "OpenAI", lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(create=create)))
    monkeypatch.setenv("OPENAI_API_KEY", "clave-falsa")
    result = app.call_ai("Sistema", "Llamar al 11 5555 1234 o a ana@ejemplo.test", {}, provider="openai")
    enviado = json.dumps(pedidos[0]["input"])
    assert "5555" not in enviado and "ana@" not in enviado
    assert pedidos[0]["store"] is False
    assert result["eco"] == "Llamar al 11 5555 1234 o a ana@ejemplo.test"


def test_privacy_page_is_public_and_shows_contact(monkeypatch):
    if not URL.split("?")[0].endswith("_test"):
        pytest.skip("necesita una base de prueba")
    monkeypatch.delenv("PRIVACY_CONTACT", raising=False)
    html = app.app.test_client().get("/privacidad")
    assert html.status_code == 200 and "[CORREO DE CONTACTO]" in html.get_data(as_text=True)
    monkeypatch.setenv("PRIVACY_CONTACT", "contacto@ejemplo.test")
    assert "contacto@ejemplo.test" in app.app.test_client().get("/privacidad").get_data(as_text=True)
    assert "/privacidad" in app.app.test_client().get("/login").get_data(as_text=True)
    texto = html.get_data(as_text=True)
    assert "se eliminan a los 14 días" in texto
    monkeypatch.delenv("PRIVACY_RESPONSIBLE", raising=False)
    assert "[RESPONSABLE DEL TRATAMIENTO]" in app.app.test_client().get("/privacidad").get_data(as_text=True)
    monkeypatch.setenv("PRIVACY_RESPONSIBLE", "Persona de Ejemplo")
    con_nombre = app.app.test_client().get("/privacidad").get_data(as_text=True)
    assert "Persona de Ejemplo" in con_nombre and "[RESPONSABLE DEL TRATAMIENTO]" not in con_nombre
    assert "Al entrar confirmás que leíste" in app.app.test_client().get("/login").get_data(as_text=True)
    assert "no guarda registro de visitas" not in texto


@con_base
def test_exports_say_the_content_is_ai_generated(people):
    ana = people[0]
    sid = new_case(ana, "Una situación inventada sobre una entrega que se demora con un proveedor.")
    export = lambda ext: ana["c"].get(f"/s/{sid}/export/contexto.{ext}")
    assert "contenido-generado-por-ia" not in export("md").get_data(as_text=True)  # todavía no corrió ninguna IA
    assert "contenido_generado_por_ia" not in export("json").get_json()
    s = app.load_situation(sid)
    s.setdefault("ai_lens_runs", []).append({"id": "r" + sid[:8], "provider": "openai", "lens_type": "lectura",
                                              "fallback_used": False, "output": {}})
    app.save_situation(s)
    assert "contenido-generado-por-ia" in export("md").get_data(as_text=True)
    assert export("json").get_json()["contenido_generado_por_ia"]["incluye"]
    assert "Generado por IA." in page(ana["c"], f"/s/{sid}")


def borrar(person, clave=None, confirmar="BORRAR"):
    return post(person["c"], "/cuenta/borrar", actual=clave or PASSWORD, confirmar=confirmar)


def equipo(people):
    ana, beto, caro = people
    eid = new_team(ana, beto, caro)
    for p in people:
        frame(p, eid, "PRIVADO-DE-" + p["name"])
    share(ana, eid, "APORTE-DE-ANA")
    share(beto, eid, "APORTE-DE-BETO")
    post(beto["c"], f"/equipos/{eid}/aportes/{item_id(beto['id'], eid, 'APORTE-DE-ANA')}/postura",
         postura="difiere", nota="NOTA-DE-BETO")
    for p in people:
        post(p["c"], f"/equipos/{eid}/lectura", interpretacion="LECTURA-DE-" + p["name"], descartado="", incierto="")
    return eid


@con_base
def test_download_includes_own_data_only(people):
    ana, beto, _ = people
    equipo(people)
    new_case(beto, "Relato de beto, inventado, sobre una reunión que no se pudo hacer a tiempo.")
    r = beto["c"].get("/cuenta/mis-datos.json")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    body = r.get_data(as_text=True)
    for propio in ("APORTE-DE-BETO", "NOTA-DE-BETO", "Relato de beto", "PRIVADO-DE-" + beto["name"]):
        assert propio in body, propio
    for ajeno in ("APORTE-DE-ANA", "PRIVADO-DE-" + ana["name"], "LECTURA-DE-" + ana["name"], "password"):
        assert ajeno not in body, ajeno
    assert app.app.test_client().get("/cuenta/mis-datos.json").status_code == 302


@con_base
def test_delete_needs_password_and_confirmation(people):
    beto = people[1]
    borrar(beto, clave="otra-clave-cualquiera")
    borrar(beto, confirmar="no")
    assert accounts.get_user(beto["id"])["username"] == beto["name"]


@con_base
def test_coordinator_with_people_cannot_delete_until_team_is_gone(people):
    ana = people[0]
    eid = equipo(people)
    borrar(ana)
    assert accounts.get_user(ana["id"])["username"] == ana["name"]
    assert "APORTE-DE-ANA" in page(ana["c"], f"/equipos/{eid}")


@con_base
def test_delete_removes_my_words_and_keeps_other_peoples(people):
    ana, beto, _ = people
    eid = equipo(people)
    sid = new_case(beto, "Relato de beto, inventado, sobre una reunión que no se pudo hacer a tiempo.")
    solo = new_team(beto)
    assert borrar(beto).headers["Location"].endswith("/privacidad?cuenta=borrada")
    assert accounts.case_owner(sid) is None
    assert beto["c"].get("/").status_code == 302
    assert accounts.authenticate(beto["name"], PASSWORD) is None
    user = accounts.get_user(beto["id"])
    assert user["username"].startswith("(cuenta borrada") and not user["is_active"]
    assert beto["id"] not in [u["id"] for u in accounts.list_users()]
    html = page(ana["c"], f"/equipos/{eid}")
    assert "APORTE-DE-ANA" in html and "borró su cuenta" in html
    for resto in (beto["name"], "APORTE-DE-BETO", "NOTA-DE-BETO", "LECTURA-DE-" + beto["name"]):
        assert resto not in html, resto
    with accounts.cursor() as cur:
        cur.execute("select count(*) as n from equipos where id=%s", (solo,))
        assert cur.fetchone()["n"] == 0
    assert accounts.create_user(beto["name"], PASSWORD)  # el nombre queda libre


@con_base
def test_admin_account_cannot_be_deleted():
    from desplegar import mis_datos
    with pytest.raises(ValueError):
        mis_datos.borrar_cuenta(accounts.ADMIN_ID)


def test_no_screen_keeps_the_old_privacy_notice():
    carpeta = pathlib.Path(app.__file__).parent / "templates"
    for archivo in carpeta.glob("*.html"):
        assert "sin anonimización previa" not in archivo.read_text(encoding="utf-8"), archivo.name
