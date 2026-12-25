"""Conexiones entre casos contra una base PostgreSQL de prueba. Todos los casos son ficticios.

Se saltea sin base. Para correrlo: DATABASE_URL=<base cuyo nombre termine en _test> pytest tests/test_conexiones.py
"""
import json
import re

import pytest

from test_teams import URL, client_for, frame, new_case, new_team, page, people, post  # noqa: F401

pytestmark = pytest.mark.skipif(not URL.split("?")[0].endswith("_test"), reason="necesita una base de prueba")

if URL.split("?")[0].endswith("_test"):
    import app
    from desplegar import accounts, teams
    from desplegar import conexiones as cx

UNO = "La cooperativa Faro Azul prometió entregar los paneles en marzo. El depósito norte no tiene seguro."
DOS = "La cooperativa Faro Azul avisó que la entrega pasa a junio. Nadie confirmó quién paga el flete."


def activar(persona, sid):
    post(persona["c"], f"/s/{sid}/conexiones/activar", confirmo="1")


def clave(uid, sid, fragmento):
    return next(e["clave"] for e in cx.vista_caso(uid, sid)["elementos"] if fragmento in e["texto"])


def ref(uid, sid, fragmento):
    return f"{sid}|{clave(uid, sid, fragmento)}"


def filas(sql, *args):
    with accounts.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def dos_casos(persona, texto_a=UNO, texto_b=DOS):
    a, b = new_case(persona, texto_a), new_case(persona, texto_b)
    activar(persona, a)
    activar(persona, b)
    return a, b


def conectar(persona, a, b, tipo="difiere", eid=None):
    url = f"/equipos/{eid}/conexiones" if eid else "/conexiones"
    post(persona["c"], url, a=ref(persona["id"], a, "marzo"), b=ref(persona["id"], b, "junio"), tipo=tipo)


def pantalla_de_compartir(persona, sid, eid):
    """Lo que el formulario tiene a la vista en este momento: todos los incluidos y la visibilidad actual."""
    datos = cx.vista_caso(persona["id"], sid)
    equipo = next(q for q in datos["equipos"] if q["id"] == eid)
    return {"visto": [f"{o['clave']}|{o['h']}" for o in equipo["opciones"]],
            "visibilidad_vista": equipo["compartida"]["visibilidad"] if equipo["compartida"] else ""}


def compartir(persona, sid, eid, visibilidad="equipo", nombre="", pantalla=None):
    pantalla = pantalla or pantalla_de_compartir(persona, sid, eid)
    persona["c"].post(f"/s/{sid}/conexiones/compartir", data=dict(pantalla, _csrf_token="t", equipo=eid,
                      visibilidad=visibilidad, nombre=nombre, confirmo="1"))


def propuesta_para(monkeypatch, pedidos, fragmento_a, fragmento_b, tipo="difiere"):
    """Reemplaza la llamada al modelo: registra lo enviado y propone unir las líneas que contienen cada fragmento."""
    def falso(system, user, fallback, **kwargs):
        pedidos.append(user)
        codigos = [next((m.group(1) for linea in user.splitlines() if f in linea
                         for m in [re.match(r"(C\d+\.\d+) ", linea)] if m), None) for f in (fragmento_a, fragmento_b)]
        return {"propuestas": [{"a": codigos[0], "b": codigos[1], "tipo": tipo, "motivo": "texto que no se debe guardar"}],
                "_engine_ok": True}
    monkeypatch.setattr(app, "call_ai", falso)


# --- apagado por defecto, activar y desactivar ------------------------------------------------

def test_off_by_default(people):
    ana, _, _ = people
    a, b = new_case(ana, UNO), new_case(ana, DOS)
    assert cx.vista_caso(ana["id"], a)["activa"] is False
    assert cx.vista(ana["id"])["casos"] == {}
    assert "Situaciones que participan · 0" in page(ana["c"], "/conexiones")
    post(ana["c"], "/conexiones", a=ref(ana["id"], a, "marzo"), b=ref(ana["id"], b, "junio"), tipo="difiere")
    assert filas("select 1 from conexiones where creada_por=%s", ana["id"]) == []
    assert filas("select 1 from conexion_casos where user_id=%s", ana["id"]) == []


def test_activation_needs_the_confirmation_and_says_who_will_see(people):
    ana, _, _ = people
    a = new_case(ana, UNO)
    pantalla = page(ana["c"], f"/s/{a}/conexiones")
    assert "Apagadas" in pantalla and f"solo vos ({ana['name']})" in pantalla and "proveedor externo" in pantalla
    post(ana["c"], f"/s/{a}/conexiones/activar")
    assert cx.vista_caso(ana["id"], a)["activa"] is False
    activar(ana, a)
    assert cx.vista_caso(ana["id"], a)["activa"] is True
    assert "no se borra" in page(ana["c"], f"/s/{a}/conexiones")


def test_deactivating_hides_the_connections_and_is_logged(people):
    ana, _, _ = people
    a, b = dos_casos(ana)
    conectar(ana, a, b)
    assert [c["estado"] for c in cx.vista(ana["id"])["conexiones"]] == ["cuenta"]
    post(ana["c"], f"/s/{b}/conexiones/desactivar")
    vista = cx.vista(ana["id"])
    assert vista["conexiones"] == [] and list(vista["casos"]) == [a]
    acciones = [r["accion"] for r in cx.vista_caso(ana["id"], b)["registro"]]
    assert acciones == ["desactivó las conexiones", "activó las conexiones"]
    activar(ana, b)
    assert len(cx.vista(ana["id"])["conexiones"]) == 1


def test_each_person_only_sees_their_own(people):
    ana, beto, _ = people
    a, b = dos_casos(ana)
    conectar(ana, a, b)
    propio = new_case(beto, "Beto anota que el taller cierra los lunes por inventario.")
    activar(beto, propio)
    assert beto["c"].get(f"/s/{a}/conexiones").status_code == 404
    assert post(beto["c"], f"/s/{a}/conexiones/activar", confirmo="1").status_code == 404
    assert post(beto["c"], f"/s/{a}/conexiones/desactivar").status_code == 404
    vista = cx.vista(beto["id"])
    assert list(vista["casos"]) == [propio] and vista["conexiones"] == []
    assert "Faro Azul" not in page(beto["c"], "/conexiones")
    post(beto["c"], "/conexiones", a=ref(ana["id"], a, "marzo"), b=ref(beto["id"], propio, "taller"), tipo="coincide")
    assert filas("select 1 from conexiones where creada_por=%s", beto["id"]) == []
    xid = cx.vista(ana["id"])["conexiones"][0]["id"]
    assert post(beto["c"], f"/conexiones/{xid}/borrar").status_code == 404
    assert post(beto["c"], f"/conexiones/{xid}/revisar", veredicto="correcto").status_code == 404


# --- exclusión de elementos ------------------------------------------------------------------

def test_excluding_an_element_removes_it_and_its_connections(people, monkeypatch):
    ana, _, _ = people
    a, b = dos_casos(ana)
    conectar(ana, a, b)
    elementos = cx.vista_caso(ana["id"], a)["elementos"]
    fuera = clave(ana["id"], a, "marzo")
    ana["c"].post(f"/s/{a}/conexiones/elementos", data={"_csrf_token": "t", "mostrado": [e["clave"] for e in elementos],
                  "incluir": [e["clave"] for e in elementos if e["clave"] != fuera]})
    vista = cx.vista(ana["id"])
    assert fuera not in vista["casos"][a]["elementos"] and vista["conexiones"] == []
    assert f"{a}|{fuera}" not in page(ana["c"], "/conexiones")
    pedidos = []
    propuesta_para(monkeypatch, pedidos, "seguro", "junio")
    post(ana["c"], "/conexiones/proponer", confirmo="1")
    assert pedidos and "en marzo" not in pedidos[0] and "seguro" in pedidos[0]


def test_the_whole_narrative_can_be_excluded_leaving_only_chosen_statements(people):
    ana, _, _ = people
    a = new_case(ana, UNO)
    activar(ana, a)
    post(ana["c"], f"/s/{a}/conexiones/excluir-relato")
    post(ana["c"], f"/s/{a}/conexiones/afirmaciones", texto="Supongo que marzo no se cumple.", clase="supuesto")
    post(ana["c"], f"/s/{a}/conexiones/afirmaciones", texto="Hay una nota firmada.", clase="dato_documentado")
    assert [e["texto"] for e in cx.vista(ana["id"])["casos"][a]["elementos"].values()] == ["Supongo que marzo no se cumple."]


# --- borrado ---------------------------------------------------------------------------------

def test_deleting_a_situation_deletes_its_connections(people):
    ana, _, _ = people
    a, b = dos_casos(ana)
    conectar(ana, a, b)
    xid = cx.vista(ana["id"])["conexiones"][0]["id"]
    post(ana["c"], f"/conexiones/{xid}/revisar", veredicto="correcto")
    post(ana["c"], f"/s/{b}/borrar", confirmar="BORRAR")
    for tabla, columna in (("conexiones", "b_caso"), ("conexiones", "a_caso"), ("conexion_casos", "caso_id"),
                           ("conexion_elementos", "caso_id"), ("conexion_afirmaciones", "caso_id")):
        assert filas(f"select 1 from {tabla} where {columna}=%s", b) == []
    assert filas("select 1 from conexion_revisiones where conexion_id=%s", xid) == []
    assert cx.vista(ana["id"])["conexiones"] == []


# --- propuestas de la IA ---------------------------------------------------------------------

def test_ai_proposal_is_labelled_and_waits_for_a_person(people, monkeypatch):
    ana, _, _ = people
    a, b = dos_casos(ana)
    pedidos = []
    propuesta_para(monkeypatch, pedidos, "marzo", "junio")
    post(ana["c"], "/conexiones/proponer")
    assert pedidos == []  # sin confirmar el envío no sale nada
    post(ana["c"], "/conexiones/proponer", confirmo="1")
    conexion = cx.vista(ana["id"])["conexiones"][0]
    assert conexion["origen"] == "ia" and conexion["estado"] == "propuesta"
    assert a not in pedidos[0] and b not in pedidos[0] and ana["name"] not in pedidos[0]
    pantalla = page(ana["c"], "/conexiones")
    assert "Propuesta de la IA" in pantalla and "Propuestas de la IA sin confirmar · 1" in pantalla and "Conexiones · 0" in pantalla
    for texto in ("Esto es correcto según lo que sé", "Esto es incorrecto", "Todavía no lo sé"):
        assert texto in pantalla
    url = f"/conexiones/{conexion['id']}/revisar"
    for veredicto, nota, estado in (("no_se", "", "propuesta"), ("incorrecto", "", "propuesta"),
                                    ("incorrecto", "Son dos pedidos distintos.", "rechazada"), ("correcto", "", "cuenta")):
        post(ana["c"], url, veredicto=veredicto, nota=nota)
        assert cx.vista(ana["id"])["conexiones"][0]["estado"] == estado, veredicto
    post(ana["c"], "/conexiones/proponer", confirmo="1")
    assert len(cx.vista(ana["id"])["conexiones"]) == 1  # no se duplica


def test_proposals_survive_the_real_model_pipeline(people, monkeypatch):
    """Sin reemplazar call_ai: solo el cliente del proveedor, para ver que la respuesta no se pierde en los filtros."""
    class Cliente:
        def __init__(self, **kwargs):
            self.responses = self

        def create(self, **kwargs):
            texto = kwargs["input"][1]["content"]
            codigos = [re.search(r"(C\d+\.\d+) [^\n]*" + f, texto).group(1) for f in ("marzo", "junio")]
            return type("R", (), {"output_text": json.dumps(
                {"propuestas": [{"a": codigos[0], "b": codigos[1], "tipo": "difiere", "motivo": "m"}]})})()

    ana, _, _ = people
    dos_casos(ana)
    monkeypatch.setattr(app, "OpenAI", Cliente)
    monkeypatch.setenv("OPENAI_API_KEY", "clave-falsa")
    post(ana["c"], "/conexiones/proponer", confirmo="1", proveedor="openai")
    assert [c["tipo"] for c in cx.vista(ana["id"])["conexiones"]] == ["difiere"]


def test_failed_model_call_saves_nothing(people, monkeypatch):
    ana, _, _ = people
    dos_casos(ana)
    monkeypatch.setattr(app, "call_ai", lambda *a, **k: {"propuestas": [], "_engine_ok": False})
    post(ana["c"], "/conexiones/proponer", confirmo="1")
    assert cx.vista(ana["id"])["conexiones"] == []


def test_ai_requests_count_against_the_daily_limit(people, monkeypatch):
    ana, _, _ = people
    dos_casos(ana)
    propuesta_para(monkeypatch, [], "marzo", "junio")
    post(ana["c"], "/conexiones/proponer", confirmo="1")
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "1")
    assert post(ana["c"], "/conexiones/proponer", confirmo="1").status_code == 429


def test_a_changed_text_leaves_the_connection_out_of_the_count(people):
    ana, _, _ = people
    a, b = dos_casos(ana)
    post(ana["c"], f"/s/{a}/nodes", label="Depósito norte", node_type="lugar", description="Sin seguro")
    post(ana["c"], f"/s/{b}/nodes", label="Depósito norte", node_type="lugar", description="Asegurado")
    assert [r["nombre"] for r in cx.vista(ana["id"])["repetidos"]] == ["Depósito norte"]
    repetido = cx.vista(ana["id"])["repetidos"][0]
    post(ana["c"], "/conexiones", a=repetido["a"], b=repetido["b"], tipo="difiere")
    assert cx.vista(ana["id"])["repetidos"] == []
    nodo = repetido["a"].split("|n:")
    post(ana["c"], f"/s/{nodo[0]}/nodes/{nodo[1]}", label="Depósito norte", node_type="lugar", description="Otra cosa")
    assert [c["estado"] for c in cx.vista(ana["id"])["conexiones"]] == ["desactualizada"]


# --- equipo: visibilidad entre personas ------------------------------------------------------

def equipo_con_casos(people, visibilidad_beto="equipo"):
    ana, beto, caro = people
    eid = new_team(ana, beto, caro)
    for persona in people:
        frame(persona, eid, "Encuadre ficticio de " + persona["name"])
    a = new_case(ana, UNO)
    b = new_case(beto, DOS)
    activar(ana, a)
    activar(beto, b)
    compartir(ana, a, eid, "equipo", "Entrega de paneles")
    compartir(beto, b, eid, visibilidad_beto, "Cambio de fecha")
    return eid, a, b


def test_activating_for_myself_shares_nothing_with_the_team(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    frame(ana, eid, "x1"), frame(beto, eid, "x2")
    activar(ana, new_case(ana, UNO))
    assert cx.vista(beto["id"], eid)["casos"] == {} and cx.vista(ana["id"], eid)["casos"] == {}
    assert "Faro Azul" not in page(beto["c"], f"/equipos/{eid}/conexiones")


def test_sharing_needs_activation_framing_and_confirmation(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    b = new_case(beto, DOS)
    compartir(beto, b, eid)
    activar(beto, b)
    compartir(beto, b, eid)  # todavía sin encuadre
    frame(beto, eid, "x2")
    post(beto["c"], f"/s/{b}/conexiones/compartir", equipo=eid, visibilidad="equipo")  # sin confirmar
    assert filas("select 1 from conexion_equipo where caso_id=%s", b) == []
    pantalla = page(beto["c"], f"/s/{b}/conexiones")
    assert "Antes de compartir" in pantalla and ana["name"] in pantalla and "proveedor externo" in pantalla
    compartir(beto, b, eid)
    assert filas("select 1 from conexion_equipo where caso_id=%s", b)


def test_coordination_only_is_hidden_from_other_members(people, monkeypatch):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people, "coordinacion")
    assert set(cx.vista(ana["id"], eid)["casos"]) == {a, b}
    assert set(cx.vista(beto["id"], eid)["casos"]) == {a, b}
    assert set(cx.vista(caro["id"], eid)["casos"]) == {a}
    post(ana["c"], f"/equipos/{eid}/conexiones", a=ref(ana["id"], a, "marzo"), b=ref(beto["id"], b, "junio"), tipo="difiere")
    assert len(cx.vista(ana["id"], eid)["conexiones"]) == 1
    assert cx.vista(caro["id"], eid)["conexiones"] == []
    pantalla = page(caro["c"], f"/equipos/{eid}/conexiones")
    assert "junio" not in pantalla and "Cambio de fecha" not in pantalla
    xid = cx.vista(ana["id"], eid)["conexiones"][0]["id"]
    assert post(caro["c"], f"/equipos/{eid}/conexiones/{xid}/revisar", veredicto="correcto").status_code == 404
    # La IA de una persona no recibe lo que esa persona no puede ver.
    d = new_case(caro, "Caro anota que el galpón sur está ocupado hasta agosto.")
    activar(caro, d)
    compartir(caro, d, eid)
    pedidos = []
    propuesta_para(monkeypatch, pedidos, "marzo", "galpón")
    post(caro["c"], f"/equipos/{eid}/conexiones/proponer", confirmo="1")
    assert "galpón" in pedidos[0] and "marzo" in pedidos[0] and "junio" not in pedidos[0]
    assert any("pidió a la IA" in r["detalle"] for r in teams.view_state(eid, beto["id"])["log"])


def test_private_situations_never_reach_another_persons_model_request(people, monkeypatch):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    privado = new_case(caro, "Caro guarda en privado que hay una auditoría reservada en curso.")
    activar(caro, privado)  # activada para sí, no compartida
    pedidos = []
    propuesta_para(monkeypatch, pedidos, "marzo", "junio")
    post(ana["c"], f"/equipos/{eid}/conexiones/proponer", confirmo="1")
    post(ana["c"], "/conexiones/proponer", confirmo="1")  # alcance propio: un solo caso, no envía
    assert len(pedidos) == 1 and "auditoría" not in pedidos[0]


def test_provenance_no_titles_and_visibility_log(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    post(beto["c"], f"/equipos/{eid}/conexiones", a=ref(ana["id"], a, "marzo"), b=ref(beto["id"], b, "junio"), tipo="difiere")
    pantalla = page(caro["c"], f"/equipos/{eid}/conexiones")
    for esperado in ("en marzo", "a junio", "Entrega de paneles", "Cambio de fecha", f"Aportó: {ana['name']}",
                     f"Aportó: {beto['name']}", "Declaración propia", "Relato inicial del", f"Creada por {beto['name']}"):
        assert esperado in pantalla, esperado
    # El título suele repetir la primera oración del relato: nunca se muestra al equipo.
    c = new_case(beto, "Expediente Zeta de uso propio. La cooperativa Faro Azul cambió de sede en abril.")
    activar(beto, c)
    elementos = cx.vista_caso(beto["id"], c)["elementos"]
    fuera = clave(beto["id"], c, "Expediente Zeta")
    beto["c"].post(f"/s/{c}/conexiones/elementos", data={"_csrf_token": "t", "mostrado": [e["clave"] for e in elementos],
                   "incluir": [e["clave"] for e in elementos if e["clave"] != fuera]})
    compartir(beto, c, eid)
    assert "Expediente Zeta" in cx.vista_caso(beto["id"], c)["titulo"]
    pantalla_c = page(caro["c"], f"/equipos/{eid}/conexiones")
    assert "cambió de sede" in pantalla_c and "Expediente Zeta" not in pantalla_c
    post(beto["c"], f"/s/{c}/conexiones/desactivar")
    compartir(beto, b, eid, "coordinacion")
    post(beto["c"], f"/s/{b}/conexiones/desactivar")
    registro = " | ".join(r["detalle"] for r in teams.view_state(eid, ana["id"])["log"])
    for esperado in (f"activó las conexiones de una situación suya (ref. {b[:4]}) con: todo el equipo",
                     f"cambió la visibilidad de una situación suya (ref. {b[:4]}): todo el equipo → solo la coordinación",
                     f"desactivó las conexiones de una situación suya (ref. {b[:4]})"):
        assert esperado in registro, esperado
    assert set(cx.vista(caro["id"], eid)["casos"]) == {a} and cx.vista(caro["id"], eid)["conexiones"] == []


def test_new_or_edited_content_is_not_shared_until_confirmed(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    post(beto["c"], f"/s/{b}/entries", raw_text="Además apareció una deuda que no quiero compartir todavía.")
    assert "deuda" not in page(caro["c"], f"/equipos/{eid}/conexiones")
    assert cx.vista(beto["id"], eid)["casos"][b]["sin_confirmar"] >= 1
    compartir(beto, b, eid)
    assert "deuda" in page(caro["c"], f"/equipos/{eid}/conexiones")


def test_coordination_can_restrict_but_members_cannot(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    post(caro["c"], f"/equipos/{eid}/conexiones/restringir/{b}")
    assert b in cx.vista(caro["id"], eid)["casos"]
    post(ana["c"], f"/equipos/{eid}/conexiones/restringir/{b}")
    assert b not in cx.vista(caro["id"], eid)["casos"] and b in cx.vista(beto["id"], eid)["casos"]


def test_non_members_get_nothing(people):
    ana, beto, caro = people
    eid = new_team(ana, beto)
    assert caro["c"].get(f"/equipos/{eid}/conexiones").status_code == 404
    assert post(caro["c"], f"/equipos/{eid}/conexiones/proponer", confirmo="1").status_code == 404


def test_removing_a_person_deletes_their_team_connections(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    post(beto["c"], f"/equipos/{eid}/conexiones", a=ref(ana["id"], a, "marzo"), b=ref(beto["id"], b, "junio"), tipo="difiere")
    d = new_case(caro, "Caro suma que el galpón sur está libre desde junio.")
    activar(caro, d)
    compartir(caro, d, eid)
    post(caro["c"], f"/equipos/{eid}/conexiones", a=ref(ana["id"], a, "seguro"), b=ref(caro["id"], d, "galpón"), tipo="coincide")
    xid = next(c["id"] for c in cx.vista(ana["id"], eid)["conexiones"] if c["tipo"] == "coincide")
    post(beto["c"], f"/equipos/{eid}/conexiones/{xid}/revisar", veredicto="correcto")
    post(ana["c"], f"/equipos/{eid}/miembros/{beto['id']}/quitar")
    assert [c["tipo"] for c in cx.vista(ana["id"], eid)["conexiones"]] == ["coincide"]
    assert filas("select 1 from conexion_equipo where equipo_id=%s and user_id=%s", eid, beto["id"]) == []
    assert filas("select 1 from conexion_revisiones where conexion_id=%s", xid) == []
    assert b not in cx.vista(ana["id"], eid)["casos"]
    assert beto["c"].get(f"/equipos/{eid}/conexiones").status_code == 404
    # Sus situaciones y sus conexiones propias siguen siendo suyas.
    assert b in cx.vista(beto["id"])["casos"]


# --- hallazgos de la revisión independiente ---------------------------------------------------

def test_no_free_text_from_the_model_is_stored_or_shown(people, monkeypatch):
    ana, _, _ = people
    dos_casos(ana)
    propuesta_para(monkeypatch, [], "marzo", "junio")
    post(ana["c"], "/conexiones/proponer", confirmo="1")
    assert "no se debe guardar" not in page(ana["c"], "/conexiones")
    assert "no se debe guardar" not in str(filas("select * from conexiones where creada_por=%s", ana["id"]))


def test_sharing_covers_only_what_the_form_showed_and_was_left_checked(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    pantalla = pantalla_de_compartir(beto, b, eid)
    post(beto["c"], f"/s/{b}/entries", raw_text="Dato agregado en otra pestaña después de abrir la pantalla.")
    compartir(beto, b, eid, pantalla=pantalla)
    assert "otra pestaña" not in page(caro["c"], f"/equipos/{eid}/conexiones")
    pantalla = pantalla_de_compartir(beto, b, eid)
    flete = clave(beto["id"], b, "flete")
    pantalla["visto"] = [v for v in pantalla["visto"] if not v.startswith(flete + "|")]
    compartir(beto, b, eid, pantalla=pantalla)
    assert flete not in cx.vista(caro["id"], eid)["casos"][b]["elementos"]
    assert "hoy no se comparte" in page(beto["c"], f"/s/{b}/conexiones")


def test_changing_class_or_source_needs_a_new_confirmation(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    elemento = clave(beto["id"], b, "flete")
    beto["c"].post(f"/s/{b}/conexiones/elementos", data={"_csrf_token": "t", "mostrado": [elemento], "incluir": [elemento],
                   f"clase:{elemento}": "dato_documentado", f"fuente:{elemento}": "correo privado ficticio"})
    assert elemento not in cx.vista(caro["id"], eid)["casos"][b]["elementos"]
    assert "correo privado ficticio" not in page(caro["c"], f"/equipos/{eid}/conexiones")


def test_reincluding_an_excluded_element_does_not_share_it_again(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    elemento = clave(beto["id"], b, "flete")
    for incluir in ([], [elemento]):
        beto["c"].post(f"/s/{b}/conexiones/elementos", data={"_csrf_token": "t", "mostrado": [elemento], "incluir": incluir})
    assert elemento not in cx.vista(caro["id"], eid)["casos"][b]["elementos"]


def test_an_old_screen_does_not_undo_the_coordinations_restriction(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    pantalla = pantalla_de_compartir(beto, b, eid)
    post(ana["c"], f"/equipos/{eid}/conexiones/restringir/{b}")
    compartir(beto, b, eid, "equipo", pantalla=pantalla)
    assert b not in cx.vista(caro["id"], eid)["casos"]
    registro = " | ".join(r["detalle"] for r in teams.view_state(eid, caro["id"])["log"])
    assert f"restringió a la coordinación la situación ref. {b[:4]} de {beto['name']}" in registro
    assert f"{ana['name']} restringió" in page(beto["c"], f"/s/{b}/conexiones")


def test_a_proposal_about_a_text_that_changed_meanwhile_is_discarded(people, monkeypatch):
    ana, _, _ = people
    a, b = dos_casos(ana)
    post(ana["c"], f"/s/{a}/nodes", label="Depósito norte", node_type="lugar", description="Sin seguro")
    post(ana["c"], f"/s/{b}/nodes", label="Depósito norte", node_type="lugar", description="Sin seguro tampoco")
    nodo = clave(ana["id"], a, "Depósito norte")[2:]
    pedidos = []
    propuesta_para(monkeypatch, pedidos, "Sin seguro", "Sin seguro tampoco", "coincide")
    interno = app.call_ai

    def cambia_mientras_tanto(*args, **kwargs):
        resultado = interno(*args, **kwargs)
        post(ana["c"], f"/s/{a}/nodes/{nodo}", label="Depósito norte", node_type="lugar", description="Ya asegurado")
        return resultado

    monkeypatch.setattr(app, "call_ai", cambia_mientras_tanto)
    post(ana["c"], "/conexiones/proponer", confirmo="1")
    assert pedidos and cx.vista(ana["id"])["conexiones"] == []


def test_removal_waits_for_a_connection_being_created(people):
    """Quien quita a alguien espera a que termine la conexión en curso, y entonces también la borra."""
    import threading

    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    ref_a, ref_b = ref(ana["id"], a, "marzo"), ref(beto["id"], b, "junio")
    fijado, seguir = threading.Event(), threading.Event()
    original = cx._insertar

    def lento(*args, **kwargs):
        fijado.set()
        seguir.wait(10)
        return original(*args, **kwargs)

    cx._insertar = lento
    try:
        creando = threading.Thread(target=cx.crear, args=(caro["id"], eid, ref_a, ref_b, "difiere"))
        creando.start()
        assert fijado.wait(10)
        quitando = threading.Thread(target=teams.remove_member, args=(eid, ana["id"], beto["id"]))
        quitando.start()
        quitando.join(1)
        assert quitando.is_alive()
        seguir.set()
        creando.join(10), quitando.join(10)
    finally:
        cx._insertar = original
    assert filas("select 1 from conexiones where equipo_id=%s", eid) == []


def test_deactivated_accounts_and_deleted_teams(people):
    ana, beto, caro = people
    eid, a, b = equipo_con_casos(people)
    accounts.set_active(beto["id"], False)
    assert set(cx.vista(caro["id"], eid)["casos"]) == {a}
    post(ana["c"], f"/equipos/{eid}/borrar", confirmar="BORRAR")
    assert filas("select 1 from conexion_equipo where equipo_id=%s", eid) == []
    assert cx.vista_caso(ana["id"], a)["activa"] is True


def test_what_goes_to_the_model_is_masked_and_the_model_is_recorded(people, monkeypatch):
    ana, _, _ = people
    a, b = dos_casos(ana, UNO + " Escribir a taller@ficticio.example.", DOS)
    pedidos = []
    propuesta_para(monkeypatch, pedidos, "marzo", "junio")
    monkeypatch.setenv("OPENAI_MODEL", "modelo-de-prueba")
    post(ana["c"], "/conexiones/proponer", confirmo="1", proveedor="openai")
    assert "ficticio.example" not in pedidos[0] and "[EMAIL-1]" in pedidos[0]
    assert cx.vista(ana["id"])["conexiones"][0]["modelo"] == "modelo-de-prueba"
    assert "modelo-de-prueba" in page(ana["c"], "/conexiones")
