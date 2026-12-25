"""Vínculos propuestos por IA dentro del equipo, contra una base PostgreSQL de prueba. Casos ficticios."""
import json
import re

import pytest

from test_teams import URL, client_for, frame, item_id, new_team, page, people, post, share  # noqa: F401

pytestmark = pytest.mark.skipif(not URL.split("?")[0].endswith("_test"), reason="necesita una base de prueba")

if URL.split("?")[0].endswith("_test"):
    import app
    from desplegar import accounts, teams
    from desplegar import vinculos as vx

PLAZOS = "Los plazos de la obra me preocupan desde octubre."
PROVEEDOR = "El proveedor de aberturas avisó que entrega en mayo."
RESERVADO = "Hay un reclamo interno que prefiero no abrir todavía."


def filas(sql, *args):
    with accounts.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def lectura(persona, eid, texto):
    post(persona["c"], f"/equipos/{eid}/lectura", interpretacion=texto, descartado="", incierto="")


def encender(persona, eid):
    post(persona["c"], f"/equipos/{eid}/vinculos/funcion", accion="encender", confirmo="1")


def participar(persona, eid):
    post(persona["c"], f"/equipos/{eid}/vinculos/participar", accion="entrar", confirmo="1")


def equipo(people, publicar=True):
    ana, beto, caro = people
    eid = new_team(ana, beto, caro)
    for p in people:
        frame(p, eid, "ENCUADRE-SECRETO de " + p["id"])
    share(ana, eid, PLAZOS)
    share(beto, eid, PROVEEDOR)
    share(beto, eid, RESERVADO, visibility="coordinacion")
    share(caro, eid, "No sabemos quién firma los certificados.", category="pregunta_abierta")
    if publicar:
        for p in people:
            lectura(p, eid, f"Lectura de cierre escrita por {p['name']} sobre la obra.")
    return eid


def encendido(people, publicar=True):
    eid = equipo(people, publicar)
    encender(people[0], eid)
    for p in people:
        participar(p, eid)
    return eid


def modelo_falso(monkeypatch, pedidos, pares):
    """pares: [(fragmento_a, fragmento_b, tipo)] que se traducen a los códigos del pedido."""
    def falso(system, user, fallback, **kwargs):
        pedidos.append(user)
        salida = []
        for a, b, tipo in pares:
            codigos = [next((l.split(" ")[0] for l in user.splitlines() if f in l), None) for f in (a, b)]
            salida.append({"a": codigos[0], "b": codigos[1], "tipo": tipo, "motivo": "texto que no se guarda"})
        return {"vinculos": salida, "_engine_ok": True}
    monkeypatch.setattr(app, "call_ai", falso)


def pedir(persona, eid):
    return post(persona["c"], f"/equipos/{eid}/vinculos/proponer")


def test_off_by_default_and_the_team_page_is_the_same(people, monkeypatch):
    ana, beto, _ = people
    eid = equipo(people)
    pedidos = []
    modelo_falso(monkeypatch, pedidos, [("plazos", "proveedor", "complementa")])
    pedir(ana, eid)
    v = vx.vista(ana["id"], eid)
    assert pedidos == [] and v["habilitada"] is False and v["entro"] is False and v["vinculos"] == []
    assert "Apagado para el equipo" in page(beto["c"], f"/equipos/{eid}/vinculos")


def test_only_coordination_enables_and_each_person_decides(people):
    ana, beto, _ = people
    eid = equipo(people)
    participar(beto, eid)  # apagado: no se puede entrar
    encender(beto, eid)  # no es coordinación
    post(ana["c"], f"/equipos/{eid}/vinculos/funcion", accion="encender")  # sin confirmar
    assert vx.vista(beto["id"], eid)["habilitada"] is False
    pantalla = page(ana["c"], f"/equipos/{eid}/vinculos")
    assert "proveedor externo" in pantalla and "Quién lo va a ver" in pantalla and ana["name"] in pantalla
    encender(ana, eid)
    post(beto["c"], f"/equipos/{eid}/vinculos/participar", accion="entrar")  # sin confirmar
    assert vx.vista(beto["id"], eid)["entro"] is False
    participar(beto, eid)
    assert vx.vista(beto["id"], eid)["entro"] is True
    post(beto["c"], f"/equipos/{eid}/vinculos/participar", accion="salir")
    post(ana["c"], f"/equipos/{eid}/vinculos/funcion", accion="apagar")
    registro = [f"{r['username']} {r['detalle']}" for r in teams.view_state(eid, ana["id"])["log"]]
    for esperado in (f"{ana['name']} encendió los vínculos", f"{beto['name']} sumó sus aportes",
                     f"{beto['name']} retiró sus aportes", f"{ana['name']} apagó los vínculos"):
        assert any(l.startswith(esperado) for l in registro), esperado


def test_nothing_until_every_member_published_a_reading(people, monkeypatch):
    ana, beto, caro = people
    eid = encendido(people, publicar=False)
    lectura(ana, eid, "Lectura de ana."), lectura(beto, eid, "Lectura de beto.")
    pedidos = []
    modelo_falso(monkeypatch, pedidos, [("plazos", "proveedor", "complementa")])
    pedir(ana, eid)
    assert pedidos == [] and vx.vista(ana["id"], eid)["faltan"] == 1
    assert "Pedir propuestas" not in page(ana["c"], f"/equipos/{eid}/vinculos")
    lectura(caro, eid, "Lectura de caro.")
    pedir(ana, eid)
    assert len(pedidos) == 1 and len(vx.vista(beto["id"], eid)["vinculos"]) == 1


def test_private_framings_never_reach_the_model_and_people_are_numbered(people, monkeypatch):
    ana, beto, _ = people
    eid = encendido(people)
    share(beto, eid, f"Me escribió {ana['name']} desde obra@ficticia.example con el cronograma.")
    pedidos = []
    modelo_falso(monkeypatch, pedidos, [])
    pedir(ana, eid)
    texto = pedidos[0]
    assert "ENCUADRE-SECRETO" not in texto and "porque de " not in texto
    for p in people:
        assert p["name"] not in texto
    assert "ficticia.example" not in texto and "[EMAIL-1]" in texto and "integrante 1" in texto
    assert "INTEGRANTE C1" in texto and "Lectura publicada" in texto


def test_only_participants_material_is_sent(people, monkeypatch):
    ana, beto, caro = people
    eid = encendido(people)
    post(caro["c"], f"/equipos/{eid}/vinculos/participar", accion="salir")
    pedidos = []
    modelo_falso(monkeypatch, pedidos, [])
    pedir(ana, eid)
    assert "certificados" not in pedidos[0] and f"escrita por" in pedidos[0] and "plazos" in pedidos[0]


def test_restricted_item_does_not_leak_through_proposals(people, monkeypatch):
    ana, beto, caro = people
    eid = encendido(people)
    modelo_falso(monkeypatch, [], [("plazos", "reclamo interno", "complementa"), ("plazos", "proveedor", "contradice")])
    pedir(ana, eid)
    assert len(vx.vista(ana["id"], eid)["vinculos"]) == 2  # coordinación
    assert len(vx.vista(beto["id"], eid)["vinculos"]) == 2  # autor
    assert len(vx.vista(caro["id"], eid)["vinculos"]) == 1
    pantalla = page(caro["c"], f"/equipos/{eid}/vinculos")
    assert "reclamo interno" not in pantalla and "Se contradicen" in pantalla
    oculto = next(v["id"] for v in vx.vista(ana["id"], eid)["vinculos"] if v["tipo"] == "complementa")
    assert post(caro["c"], f"/equipos/{eid}/vinculos/{oculto}/revisar", veredicto="correcto").status_code == 404
    # Si se restringe después, la propuesta deja de verse para el resto.
    post(ana["c"], f"/equipos/{eid}/aportes/{item_id(ana['id'], eid, PROVEEDOR)}/visibilidad", visibilidad="coordinacion")
    assert vx.vista(caro["id"], eid)["vinculos"] == []


def test_proposals_are_labelled_keep_both_texts_and_wait_for_review(people, monkeypatch):
    ana, beto, _ = people
    eid = encendido(people)
    modelo_falso(monkeypatch, [], [("plazos", "proveedor", "mismo"), ("plazos", "plazos", "mismo"), ("plazos", "proveedor", "gana")])
    monkeypatch.setenv("OPENAI_MODEL", "modelo-de-prueba")
    post(ana["c"], f"/equipos/{eid}/vinculos/proponer", proveedor="openai")
    v, = vx.vista(beto["id"], eid)["vinculos"]
    assert v["estado"] == "propuesta" and v["modelo"] == "modelo-de-prueba" and v["proveedor"] == "openai"
    pantalla = page(beto["c"], f"/equipos/{eid}/vinculos")
    for esperado in (PLAZOS, PROVEEDOR, "Propuesta de la IA", "Podrían ser lo mismo", "integrante 1", "integrante 2",
                     "Esto es correcto según lo que sé", "Esto es incorrecto", "Todavía no lo sé", "modelo-de-prueba"):
        assert esperado in pantalla, esperado
    assert "que no se guarda" not in pantalla
    url = f"/equipos/{eid}/vinculos/{v['id']}/revisar"
    for veredicto, nota, estado in (("no_se", "", "propuesta"), ("correcto", "", "cuenta"), ("incorrecto", "", "cuenta"),
                                    ("incorrecto", "Son dos cosas.", "rechazada")):
        post(beto["c"], url, veredicto=veredicto, nota=nota)
        assert vx.vista(ana["id"], eid)["vinculos"][0]["estado"] == estado, (veredicto, nota)


def _con_propuesta(people, monkeypatch):
    eid = encendido(people)
    modelo_falso(monkeypatch, [], [("plazos", "proveedor", "complementa")])
    pedir(people[0], eid)
    assert filas("select 1 from vinculos where equipo_id=%s", eid)
    return eid


def test_withdrawing_an_item_deletes_its_proposals(people, monkeypatch):
    ana, beto, _ = people
    eid = _con_propuesta(people, monkeypatch)
    post(beto["c"], f"/equipos/{eid}/aportes/{item_id(beto['id'], eid, PROVEEDOR)}/visibilidad", visibilidad="retirado")
    assert filas("select 1 from vinculos where equipo_id=%s", eid) == []


def test_leaving_or_being_removed_deletes_proposals(people, monkeypatch):
    ana, beto, _ = people
    eid = _con_propuesta(people, monkeypatch)
    post(beto["c"], f"/equipos/{eid}/vinculos/participar", accion="salir")
    assert filas("select 1 from vinculos where equipo_id=%s", eid) == []
    participar(beto, eid)
    pedir(ana, eid)
    assert filas("select 1 from vinculos where equipo_id=%s", eid)
    post(ana["c"], f"/equipos/{eid}/miembros/{beto['id']}/quitar")
    assert filas("select 1 from vinculos where equipo_id=%s", eid) == []
    assert filas("select 1 from ia_consentimiento where equipo_id=%s and user_id=%s", eid, beto["id"]) == []


def test_turning_off_hides_and_non_members_get_nothing(people, monkeypatch):
    ana, beto, _ = people
    eid = _con_propuesta(people, monkeypatch)
    post(ana["c"], f"/equipos/{eid}/vinculos/funcion", accion="apagar")
    assert vx.vista(beto["id"], eid)["vinculos"] == []
    extra = accounts.create_user("fuera" + eid[-6:], "clave-de-prueba-123")
    fuera = client_for("fuera" + eid[-6:])
    assert extra and fuera.get(f"/equipos/{eid}/vinculos").status_code == 404
    assert post(fuera, f"/equipos/{eid}/vinculos/proponer").status_code == 404


def test_item_withdrawn_while_the_model_answers_is_not_linked(people, monkeypatch):
    ana, beto, _ = people
    eid = encendido(people)
    modelo_falso(monkeypatch, [], [("plazos", "proveedor", "complementa")])
    interno = app.call_ai
    aid = item_id(beto["id"], eid, PROVEEDOR)

    def retira_mientras_tanto(*args, **kwargs):
        resultado = interno(*args, **kwargs)
        teams.change_visibility(eid, beto["id"], aid, "retirado")
        return resultado

    monkeypatch.setattr(app, "call_ai", retira_mientras_tanto)
    pedir(ana, eid)
    assert filas("select 1 from vinculos where equipo_id=%s", eid) == []


def test_answer_survives_the_real_model_pipeline_and_counts_toward_the_limit(people, monkeypatch):
    class Cliente:
        def __init__(self, **kwargs):
            self.responses = self

        def create(self, **kwargs):
            texto = kwargs["input"][1]["content"]
            codigos = [re.search(r"(C\d+\.\d+) [^\n]*" + f, texto).group(1) for f in ("plazos", "proveedor")]
            return type("R", (), {"output_text": json.dumps(
                {"vinculos": [{"a": codigos[0], "b": codigos[1], "tipo": "complementa"}]})})()

    ana, _, _ = people
    eid = encendido(people)
    monkeypatch.setattr(app, "OpenAI", Cliente)
    monkeypatch.setenv("OPENAI_API_KEY", "clave-falsa")
    post(ana["c"], f"/equipos/{eid}/vinculos/proponer", proveedor="openai")
    assert len(vx.vista(ana["id"], eid)["vinculos"]) == 1
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "1")
    assert pedir(ana, eid).status_code == 429


def test_masking_hides_whole_emails_and_former_members(people, monkeypatch):
    ana, beto, caro = people
    eid = encendido(people)
    share(beto, eid, f"Escribir a maria.{ana['name']}@ficticia.example antes de que {caro['name']} cierre.")
    post(ana["c"], f"/equipos/{eid}/miembros/{caro['id']}/quitar")
    pedidos = []
    modelo_falso(monkeypatch, pedidos, [])
    pedir(ana, eid)
    texto = pedidos[0]
    assert "ficticia.example" not in texto and "maria." not in texto and "[EMAIL-1]" in texto
    assert caro["name"] not in texto and "integrante anterior" in texto


def test_long_texts_are_sent_whole(people, monkeypatch):
    ana, beto, _ = people
    eid = encendido(people)
    share(beto, eid, "Detalle. " * 150 + "FINAL-DEL-TEXTO")
    pedidos = []
    modelo_falso(monkeypatch, pedidos, [])
    pedir(ana, eid)
    assert "FINAL-DEL-TEXTO" in pedidos[0]


def test_turning_off_or_adding_a_person_asks_for_consent_again(people, monkeypatch):
    ana, beto, _ = people
    eid = _con_propuesta(people, monkeypatch)
    post(ana["c"], f"/equipos/{eid}/vinculos/funcion", accion="apagar")
    encender(ana, eid)
    assert vx.vista(beto["id"], eid)["entro"] is False and vx.vista(beto["id"], eid)["vinculos"] == []
    participar(beto, eid)
    nueva = "nueva" + eid[-6:]
    accounts.create_user(nueva, "clave-de-prueba-123")
    post(ana["c"], f"/equipos/{eid}/miembros", username=nueva)
    assert vx.vista(beto["id"], eid)["entro"] is False


def test_a_deleted_proposal_stays_deleted_and_is_logged(people, monkeypatch):
    ana, beto, _ = people
    eid = _con_propuesta(people, monkeypatch)
    v, = vx.vista(ana["id"], eid)["vinculos"]
    post(beto["c"], f"/equipos/{eid}/vinculos/{v['id']}/revisar", veredicto="incorrecto", nota="No tiene que ver.")
    post(ana["c"], f"/equipos/{eid}/vinculos/{v['id']}/borrar")
    pedir(ana, eid)
    assert vx.vista(ana["id"], eid)["vinculos"] == []
    assert filas("select 1 from vinculo_revisiones where vinculo_id=%s", v["id"])
    assert any("borró una propuesta" in r["detalle"] for r in teams.view_state(eid, ana["id"])["log"])
