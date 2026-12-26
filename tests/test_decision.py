"""Decisión del equipo y reconstrucción: apagado de entrada, visibilidad y que nada se pierda al corregir."""
import os
from datetime import date, timedelta

import pytest

URL = os.getenv("DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL.split("?")[0].endswith("_test"), reason="necesita una base de prueba")

if URL.split("?")[0].endswith("_test"):
    from tests.test_teams import frame, item_id, new_team, page, people, post, share  # noqa: F401
    from desplegar import decision as dx

FECHA = (date.today() + timedelta(days=30)).isoformat()


def crudo(eid):
    """Lo guardado sobre los desacuerdos, tal cual."""
    with dx.cursor() as cur:
        cur.execute("select desacuerdos from equipo_decisiones where equipo_id=%s", (eid,))
        return str([r["desacuerdos"] for r in cur.fetchall()])


def reading(person, eid, text):
    post(person["c"], f"/equipos/{eid}/lectura", interpretacion=text, descartado="", incierto="")


def on(ana, eid):
    post(ana["c"], f"/equipos/{eid}/decision/funcion", accion="encender")


def decide(person, eid, resp, **extra):
    data = dict(salida="decidir", que="QUE-SE-HACE", porque="PORQUE-EQUIPO", descartado="DESCARTE", abierto="DUDA",
                responsable=resp["id"], volver_el=FECHA)
    data.update(extra)
    post(person["c"], f"/equipos/{eid}/decision/registrar", **data)


def url(eid):
    return f"/equipos/{eid}/decision"


def setup(people, difiere=True):
    ana, beto, caro = people
    eid = new_team(ana, beto, caro)
    for p in people:
        frame(p, eid, "SECRETO-" + p["name"])
    share(ana, eid, "APORTE-DE-ANA")
    if difiere:
        post(beto["c"], f"/equipos/{eid}/aportes/{item_id(beto['id'], eid, 'APORTE-DE-ANA')}/postura",
             postura="difiere", nota="NOTA-DE-BETO")
    for p in people:
        reading(p, eid, "lectura de " + p["name"])
    return eid


def test_off_by_default_and_only_coordination_turns_it_on(people):
    ana, beto, _ = people
    eid = setup(people)
    assert "Está apagada" in page(ana["c"], url(eid))
    decide(ana, eid, ana)
    post(beto["c"], url(eid) + "/funcion", accion="encender")
    assert dx.vista(ana["id"], eid)["habilitada"] is False
    on(ana, eid)
    assert dx.vista(ana["id"], eid)["decision"] is None


def test_record_copies_disagreements_and_keeps_every_version(people):
    ana, beto, caro = people
    eid = setup(people)
    on(ana, eid)
    decide(beto, eid, beto)
    assert dx.vista(ana["id"], eid)["decision"] is None
    decide(ana, eid, beto, volver_el="2000-01-01")
    assert dx.vista(ana["id"], eid)["decision"] is None
    decide(ana, eid, beto)
    decide(ana, eid, caro, que="CORREGIDO")
    html = page(caro["c"], url(eid))
    for piece in ("CORREGIDO", "QUE-SE-HACE", "APORTE-DE-ANA", "NOTA-DE-BETO", "DUDA", caro["name"]):
        assert piece in html
    assert "SECRETO-" not in html
    post(beto["c"], url(eid) + "/nota", tipo="objecion", texto="OBJECION-DE-BETO")
    state = dx.vista(ana["id"], eid)
    assert [state["decision"]["version"], len(state["versiones"])] == [2, 1]
    assert state["notas"][0]["texto"] == "OBJECION-DE-BETO"


def test_needs_own_reading_first(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    for p in (ana, beto):
        frame(p, eid, "s")
    reading(ana, eid, "la de ana")
    on(ana, eid)
    decide(ana, eid, ana)
    html = page(beto["c"], url(eid))
    assert "Primero, tu lectura" in html and "PORQUE-EQUIPO" not in html
    post(beto["c"], url(eid) + "/nota", tipo="objecion", texto="sin haber leído")
    assert not dx.vista(ana["id"], eid)["notas"]


def test_restricted_or_withdrawn_items_do_not_leak(people):
    ana, beto, caro = people
    eid = setup(people, difiere=False)
    share(beto, eid, "RESERVADO-DE-BETO", visibility="coordinacion")
    share(beto, eid, "SE-VA-A-RETIRAR")
    for text in ("RESERVADO-DE-BETO", "SE-VA-A-RETIRAR"):
        post(ana["c"], f"/equipos/{eid}/aportes/{item_id(ana['id'], eid, text)}/postura", postura="difiere", nota="N-" + text)
    on(ana, eid)
    decide(ana, eid, ana)
    post(beto["c"], f"/equipos/{eid}/aportes/{item_id(beto['id'], eid, 'SE-VA-A-RETIRAR')}/visibilidad", visibilidad="retirado")
    html = page(caro["c"], url(eid))
    assert "RESERVADO-DE-BETO" not in html and "SE-VA-A-RETIRAR" not in html
    assert "restringido a la coordinación" in html and "que se retiró" in html
    assert "RESERVADO-DE-BETO" in page(ana["c"], url(eid))
    stored = crudo(eid)
    assert "N-SE-VA-A-RETIRAR" not in stored and "N-RESERVADO-DE-BETO" in stored


def test_rebuild_hides_the_record_and_others_until_closed(people):
    ana, beto, caro = people
    eid = setup(people)
    on(ana, eid)
    decide(ana, eid, ana)
    post(ana["c"], url(eid) + "/reconstruccion/abrir")
    assert dx.vista(ana["id"], eid)["modo"] == "a_la_vista"
    post(ana["c"], url(eid) + "/reconstruccion/abrir", avisado="1")
    for p in people:
        html = page(p["c"], url(eid))
        assert "Reconstrucción abierta" in html
        assert "PORQUE-EQUIPO" not in html and "NOTA-DE-BETO" not in html and "QUE-SE-HACE" not in html
    post(beto["c"], url(eid) + "/reconstruccion/entregar", porque="RECUERDO-BETO", descartado="", desacuerdo="")
    assert "RECUERDO-BETO" not in page(ana["c"], url(eid))
    post(beto["c"], url(eid) + "/nota", tipo="objecion", texto="a ciegas")
    decide(ana, eid, ana, que="CAMBIO-EN-RONDA")
    post(beto["c"], url(eid) + "/reconstruccion/cerrar")
    for p in (ana, caro):
        post(p["c"], url(eid) + "/reconstruccion/entregar", porque="RECUERDO-" + p["name"], descartado="", desacuerdo="")
    html = page(caro["c"], url(eid))
    for piece in ("PORQUE-EQUIPO", "RECUERDO-BETO", "RECUERDO-" + ana["name"], "entregaron 3 de 3"):
        assert piece in html
    assert "CAMBIO-EN-RONDA" not in html and not dx.vista(ana["id"], eid)["notas"]


def test_removing_a_member_removes_their_words_and_team_deletion_works(people):
    ana, beto, caro = people
    eid = setup(people)
    on(ana, eid)
    decide(ana, eid, beto)
    post(beto["c"], url(eid) + "/nota", tipo="seguimiento", texto="NOTA-SEGUIMIENTO")
    post(ana["c"], url(eid) + "/reconstruccion/abrir", avisado="1")
    post(beto["c"], url(eid) + "/reconstruccion/entregar", porque="RECUERDO-BETO", descartado="", desacuerdo="")
    post(ana["c"], f"/equipos/{eid}/miembros/{beto['id']}/quitar")
    assert beto["c"].get(url(eid)).status_code == 404
    post(ana["c"], url(eid) + "/reconstruccion/cerrar")
    html = page(caro["c"], url(eid))
    assert "NOTA-DE-BETO" not in html and "NOTA-SEGUIMIENTO" not in html and "RECUERDO-BETO" not in html
    assert "integrante anterior" in html and "ya no está en el equipo" in html
    assert "NOTA-DE-BETO" not in crudo(eid)
    post(ana["c"], f"/equipos/{eid}/borrar", confirmar="BORRAR")
    assert ana["c"].get(url(eid)).status_code == 404
