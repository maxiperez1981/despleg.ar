"""Del espacio de equipo a la situación privada: alias fuera del mapa, desacuerdos visibles y datos ocultos."""
import html
import os
import secrets

import pytest

from desplegar import equipo_caso as ec

URL = os.getenv("DATABASE_URL", "")
con_base = pytest.mark.skipif(not URL.split("?")[0].endswith("_test"), reason="necesita una base de prueba")


def test_alias_no_entra_al_mapa():
    lectura = {"nodes": [{"label": "Integrante 3"}, {"label": "integrante anterior"}, {"label": "Camioneta del integrante 3"}],
               "connections": [{"source_label": "Integrante 3", "target_label": "Vivero"},
                               {"source_label": "Vivero", "target_label": "Escuela"}],
               "layer_views": [{"layer": "laboral", "possible_new_actors": [{"label": "Integrante 1"}, {"label": "Cooperadora"}, "integrante 2"]}]}
    limpia = ec.sin_actores_alias(lectura)
    assert [n["label"] for n in limpia["nodes"]] == ["Camioneta del integrante 3"]
    assert [c["source_label"] for c in limpia["connections"]] == ["Vivero"]
    assert limpia["layer_views"][0]["possible_new_actors"] == [{"label": "Cooperadora"}]
    assert len(lectura["nodes"]) == 3  # no modifica la original


@pytest.mark.parametrize("valor, esperado", [
    (None, []), ({}, []), ({"tensions": "una sola"}, ["una sola"]),
    ({"tensions": ["a", "a", "", "b"]}, ["a", "b"]),
    ({"tensions": [{"between": "x", "and": "y"}]}, ["x — y"]),
    ({"tensions": [{"between": ["x", "z"], "and": "y"}]}, ["x y z — y"]),
    ({"tensions": [{"description": "d", "label": "l"}, {"otro": "o"}]}, ["d", "o"]),
])
def test_tensiones_en_cualquier_formato(valor, esperado):
    assert ec.tensiones(valor) == esperado


def test_sin_desacuerdos_el_pedido_no_cambia():
    assert ec.desacuerdos_para_integrar({}) == ""
    assert ec.desacuerdos_para_integrar({"metadata": {"equipo": "e1", "desacuerdos": []}}) == ""


@con_base
def test_situacion_privada_oculta_datos_y_conserva_el_desacuerdo():
    import app
    from desplegar import accounts, teams
    from tests.test_teams import PASSWORD, client_for, new_team, page, post

    sufijo = secrets.token_hex(3)
    personas = []
    for base in ("ana", "beto"):
        nombre = base + sufijo
        personas.append(dict(id=accounts.create_user(nombre, PASSWORD), name=nombre, c=client_for(nombre)))
    ana, beto = personas
    eid = new_team(ana, beto)
    for p in personas:
        post(p["c"], f"/equipos/{eid}/encuadre", encuadre="privado " + p["name"], amplitud="amplio", porque="porque sí")
    post(ana["c"], f"/equipos/{eid}/aportes", categoria="declaracion_persona", visibilidad="equipo", fuente="",
         texto=f"El salón admite 80. Como dijo {beto['name']}, llamen al 11 5555 1234 o a turnos@ejemplo.test.")
    aid = teams.view_state(eid, ana["id"])["items"][0]["id"]
    post(beto["c"], f"/equipos/{eid}/aportes/{aid}/postura", postura="difiere", nota="La habilitación dice 50, ver 11 5555 9999.")

    r = post(beto["c"], f"/equipos/{eid}/mi-situacion")
    sid = r.headers["Location"].rstrip("/").split("/")[-1]
    s = app.load_situation(sid)
    enviado = s["entries"][0]["raw_text"] + str(s["metadata"]["desacuerdos"]) + ec.desacuerdos_para_integrar(s)
    for privado in ("5555 1234", "5555 9999", "turnos@ejemplo.test", ana["name"], beto["name"], "privado "):
        assert privado not in enviado, privado
    assert "La habilitación dice 50" in ec.desacuerdos_para_integrar(s)
    assert "Desacuerdos marcados, sin resolver" in s["entries"][0]["raw_text"]
    pagina = html.unescape(page(beto["c"], f"/s/{sid}"))
    assert "Desacuerdos que marcó el equipo" in pagina and "La habilitación dice 50" in pagina

    descarga = page(ana["c"], f"/equipos/{eid}/contexto.md")  # la descarga para la persona no cambia
    assert "11 5555 1234" in descarga and beto["name"] in descarga and "Desacuerdos marcados" not in descarga

    app.apply_reading(s, {"nodes": [{"label": "Integrante 1", "node_type": "persona", "description": "quien aporta"},
                                    {"label": "Salón comunitario", "node_type": "lugar", "description": "el salón del centro"}]}, "x")
    assert [n["label"] for n in s["nodes"]] == ["Salón comunitario"]
