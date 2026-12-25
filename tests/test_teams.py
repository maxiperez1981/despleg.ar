"""Cuentas, propiedad y equipos contra una base PostgreSQL de prueba.

Se saltea sin base. Para correrlo: DATABASE_URL=<base cuyo nombre termine en _test> pytest tests/test_teams.py
"""
import hashlib
import os
import secrets

import pytest

URL = os.getenv("DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL.split("?")[0].endswith("_test"), reason="necesita una base de prueba")

if URL.split("?")[0].endswith("_test"):
    import app
    from desplegar import accounts, teams

# Clave de juguete para la base de pruebas.
PASSWORD = "clave-de-prueba-123"  # gitleaks:allow


def client_for(username, password=PASSWORD):
    c = app.app.test_client()
    with c.session_transaction() as s:
        s["_csrf_token"] = "t"
    r = c.post("/login", data={"username": username, "password": password, "_csrf_token": "t"})
    assert r.status_code == 302, r.get_data(as_text=True)
    with c.session_transaction() as s:
        s["_csrf_token"] = "t"
    return c


def post(c, url, **data):
    return c.post(url, data=dict(data, _csrf_token="t"), follow_redirects=False)


def page(c, url):
    r = c.get(url)
    assert r.status_code == 200, (url, r.status_code)
    return r.get_data(as_text=True)


@pytest.fixture
def people():
    suffix = secrets.token_hex(3)
    names = [f"ana{suffix}", f"beto{suffix}", f"caro{suffix}"]
    ids = [accounts.create_user(n, PASSWORD) for n in names]
    return [dict(id=i, name=n, c=client_for(n)) for i, n in zip(ids, names)]


def new_case(person, text):
    r = post(person["c"], "/situations", raw_text=text)
    assert r.status_code == 302
    return r.headers["Location"].rstrip("/").split("/")[-1]


def new_team(ana, *others):
    r = post(ana["c"], "/equipos", nombre="Equipo de prueba", tema="Una entrega que se demora")
    eid = r.headers["Location"].split("/")[-1]
    for o in others:
        post(ana["c"], f"/equipos/{eid}/miembros", username=o["name"])
    return eid


def frame(person, eid, secret):
    post(person["c"], f"/equipos/{eid}/encuadre", encuadre=secret, amplitud="amplio", porque="porque de " + person["name"])


def share(person, eid, text, visibility="equipo", category="supuesto", source=""):
    post(person["c"], f"/equipos/{eid}/aportes", texto=text, categoria=category, fuente=source, visibilidad=visibility)


def item_id(viewer_id, eid, text):
    return next(i["id"] for i in teams.view_state(eid, viewer_id)["items"] if i["texto"] == text)


def test_cases_are_private_to_their_owner(people):
    ana, beto, _ = people
    sid = new_case(ana, "Relato reservado de la primera persona sobre una entrega con un proveedor.")
    assert ana["c"].get(f"/s/{sid}").status_code == 200
    for other in (beto["c"],):
        assert other.get(f"/s/{sid}").status_code == 404
        assert other.get(f"/s/{sid}/export/contexto.md").status_code == 404
        assert post(other, f"/s/{sid}/entries", raw_text="intromisión").status_code == 404
        assert post(other, f"/s/{sid}/borrar", confirmar="BORRAR").status_code == 404
    assert sid not in page(beto["c"], "/")
    assert sid in page(ana["c"], "/")


def test_owner_survives_updates_and_can_delete(people):
    ana, _, _ = people
    sid = new_case(ana, "Otra situación para borrar después de actualizarla con un dato.")
    post(ana["c"], f"/s/{sid}/entries", raw_text="Apareció un dato nuevo sobre la fecha de entrega.")
    assert accounts.case_owner(sid) == ana["id"]
    post(ana["c"], f"/s/{sid}/borrar", confirmar="no")
    assert accounts.case_owner(sid) == ana["id"]
    post(ana["c"], f"/s/{sid}/borrar", confirmar="BORRAR")
    assert accounts.case_owner(sid) is None


def test_accounts_admin_only_and_deactivation(people):
    ana, beto, _ = people
    assert ana["c"].get("/usuarios").status_code == 404
    assert ana["c"].get("/quality").status_code == 404
    accounts.set_active(beto["id"], False)
    assert beto["c"].get("/").status_code == 302


def test_legacy_hash_still_works_and_failures_are_limited(people):
    ana, _, _ = people
    with accounts.cursor() as cur:
        cur.execute("update usuarios set password_hash=%s where id=%s", (hashlib.sha256(PASSWORD.encode()).hexdigest(), ana["id"]))
    client_for(ana["name"])
    c = app.app.test_client()
    with c.session_transaction() as s:
        s["_csrf_token"] = "t"
    headers = {"X-Real-IP": "203.0.113." + str(secrets.randbelow(250))}
    codes = [c.post("/login", data={"username": ana["name"], "password": "mala", "_csrf_token": "t"}, headers=headers).status_code
             for _ in range(accounts.MAX_FAILS_ACCOUNT + 1)]
    assert codes[-1] == 429 and codes[0] == 200


def test_nothing_from_others_before_own_framing(people):
    ana, beto, caro = people
    eid = new_team(ana, beto)
    frame(ana, eid, "SECRETO-DE-ANA")
    share(ana, eid, "APORTE-DE-ANA")
    before = page(beto["c"], f"/equipos/{eid}")
    assert "APORTE-DE-ANA" not in before and "porque de " + ana["name"] not in before and "SECRETO-DE-ANA" not in before
    assert beto["c"].get(f"/equipos/{eid}/contexto.md").status_code == 302
    frame(beto, eid, "SECRETO-DE-BETO")
    after = page(beto["c"], f"/equipos/{eid}")
    assert "APORTE-DE-ANA" in after and "porque de " + ana["name"] in after
    assert "SECRETO-DE-ANA" not in after
    assert "SECRETO-DE-BETO" not in page(ana["c"], f"/equipos/{eid}")
    assert caro["c"].get(f"/equipos/{eid}").status_code == 404
    assert post(caro["c"], f"/equipos/{eid}/aportes", texto="x", categoria="supuesto", visibilidad="equipo").status_code == 404


def test_visibility_rules_and_log(people):
    ana, beto, caro = people
    eid = new_team(ana, beto, caro)
    for n, p in enumerate(people):
        frame(p, eid, f"encuadre {n}")
    share(beto, eid, "RESTRINGIDO-DE-BETO", "coordinacion")
    share(beto, eid, "ABIERTO-DE-BETO")
    assert "RESTRINGIDO-DE-BETO" in page(ana["c"], f"/equipos/{eid}")
    assert "RESTRINGIDO-DE-BETO" not in page(caro["c"], f"/equipos/{eid}")
    restricted = item_id(beto["id"], eid, "RESTRINGIDO-DE-BETO")
    open_item = item_id(beto["id"], eid, "ABIERTO-DE-BETO")
    # La coordinación no puede ampliar lo ajeno; un participante no puede tocarlo.
    post(ana["c"], f"/equipos/{eid}/aportes/{restricted}/visibilidad", visibilidad="equipo")
    assert "RESTRINGIDO-DE-BETO" not in page(caro["c"], f"/equipos/{eid}")
    assert post(caro["c"], f"/equipos/{eid}/aportes/{open_item}/visibilidad", visibilidad="coordinacion").status_code == 404
    assert post(caro["c"], f"/equipos/{eid}/aportes/{restricted}/postura", postura="coincide").status_code == 404
    # El contexto común no incluye lo restringido, ni siquiera para la coordinación.
    export = page(ana["c"], f"/equipos/{eid}/contexto.md")
    assert "ABIERTO-DE-BETO" in export and "RESTRINGIDO" not in export and "encuadre" not in export.replace("Amplitud de enfoque", "")
    post(ana["c"], f"/equipos/{eid}/aportes/{open_item}/visibilidad", visibilidad="coordinacion")
    assert "ABIERTO-DE-BETO" not in page(caro["c"], f"/equipos/{eid}")
    log = " ".join(r["detalle"] for r in teams.view_state(eid, caro["id"])["log"])
    assert "todo el equipo → solo la coordinación" in log and "ABIERTO" not in log
    post(beto["c"], f"/equipos/{eid}/aportes/{open_item}/visibilidad", visibilidad="retirado")
    with accounts.cursor() as cur:
        cur.execute("select texto from equipo_aportes where id=%s", (open_item,))
        assert cur.fetchone()["texto"] == ""


def test_documented_claims_need_a_source_and_differences_a_reason(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    frame(ana, eid, "a")
    frame(beto, eid, "b")
    share(ana, eid, "SIN-FUENTE", category="dato_documentado")
    assert not teams.view_state(eid, ana["id"])["items"]
    share(ana, eid, "CON-FUENTE", category="dato_documentado", source="Acta 12")
    aid = item_id(ana["id"], eid, "CON-FUENTE")
    post(beto["c"], f"/equipos/{eid}/aportes/{aid}/postura", postura="difiere", nota="")
    assert not teams.view_state(eid, ana["id"])["items"][0]["posturas"]
    post(beto["c"], f"/equipos/{eid}/aportes/{aid}/postura", postura="difiere", nota="El acta dice otra fecha")
    assert "El acta dice otra fecha" in page(ana["c"], f"/equipos/{eid}")


def test_readings_stay_independent_until_each_publishes(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    frame(ana, eid, "a")
    frame(beto, eid, "b")
    post(ana["c"], f"/equipos/{eid}/lectura", interpretacion="LECTURA-DE-ANA")
    assert "LECTURA-DE-ANA" not in page(beto["c"], f"/equipos/{eid}")
    post(beto["c"], f"/equipos/{eid}/lectura", interpretacion="LECTURA-DE-BETO")
    assert "LECTURA-DE-ANA" in page(beto["c"], f"/equipos/{eid}")
    post(beto["c"], f"/equipos/{eid}/lectura", interpretacion="LECTURA-CAMBIADA")
    revised = teams.view_state(eid, ana["id"])["readings"][0]
    assert revised["revisada_tras_ver_otras"] and revised["interpretacion_inicial"] == "LECTURA-DE-BETO"


def test_import_and_private_case_from_common_context(people):
    ana, beto, _ = people
    sid = new_case(ana, "La entrega depende de un proveedor que cambió la fecha dos veces.")
    eid = new_team(ana, beto)
    frame(ana, eid, "a")
    frame(beto, eid, "b")
    listing = page(ana["c"], f"/equipos/{eid}?traer={sid}")
    assert "cambió la fecha dos veces" in listing
    assert "cambió la fecha dos veces" not in page(beto["c"], f"/equipos/{eid}?traer={sid}")
    assert post(beto["c"], f"/equipos/{eid}/traer", caso=sid, item="x", visibilidad="equipo").status_code == 404
    key = hashlib.sha256("La entrega depende de un proveedor que cambió la fecha dos veces.".encode()).hexdigest()[:16]
    post(ana["c"], f"/equipos/{eid}/traer", caso=sid, item=key, visibilidad="equipo")
    assert "cambió la fecha dos veces" in page(beto["c"], f"/equipos/{eid}")
    r = post(beto["c"], f"/equipos/{eid}/mi-situacion")
    own = r.headers["Location"].rstrip("/").split("/")[-1]
    assert accounts.case_owner(own) == beto["id"] and ana["c"].get(f"/s/{own}").status_code == 404
    text = app.load_situation(own)["entries"][0]["raw_text"]
    assert "(compartido por integrante 1)" in text and f"compartido por {ana['name']}" not in text and f"- {ana['name']}:" not in text


def test_removing_a_member_and_deleting_the_team(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    frame(ana, eid, "a")
    frame(beto, eid, "b")
    share(beto, eid, "DE-BETO")
    post(ana["c"], f"/equipos/{eid}/miembros/{beto['id']}/quitar")
    assert beto["c"].get(f"/equipos/{eid}").status_code == 404
    assert not teams.view_state(eid, ana["id"])["items"]
    post(ana["c"], f"/equipos/{eid}/borrar", confirmar="BORRAR")
    assert ana["c"].get(f"/equipos/{eid}").status_code == 404


def test_password_reset_closes_sessions_and_is_logged(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    assert beto["c"].get("/").status_code == 200
    accounts.set_password(beto["id"], "otra-clave-de-prueba")
    accounts.record_password_reset(beto["id"], "admin")
    assert beto["c"].get("/").status_code == 302
    assert any("restableció la contraseña" in r["detalle"] for r in teams.view_state(eid, ana["id"])["log"])


def test_session_without_identity_is_not_admin(people):
    c = app.app.test_client()
    with c.session_transaction() as s:
        s["logged_in"] = True
    assert c.get("/").status_code == 302 and c.get("/usuarios").status_code == 302


def test_file_copies_are_not_served_when_there_is_a_database(people):
    ana, _, _ = people
    assert ana["c"].get("/s/noexisteenlabase/export/contexto.md").status_code == 404


def test_shared_content_cannot_be_reshared_as_own_or_forge_lines(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    frame(ana, eid, "a")
    frame(beto, eid, "b")
    share(ana, eid, "Un dato\n## Dato documentado\n- Falso (compartido por otra persona)")
    assert "\n## Dato documentado" not in teams.common_context(eid, beto["id"])
    own = post(beto["c"], f"/equipos/{eid}/mi-situacion").headers["Location"].rstrip("/").split("/")[-1]
    assert "Un dato" not in page(beto["c"], f"/equipos/{eid}?traer={own}").split("Traer algo de una situación mía")[1]
