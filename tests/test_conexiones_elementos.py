"""Reglas de las conexiones que no necesitan base de datos. Casos ficticios."""
from desplegar import conexiones_elementos as ce


def caso(**extra):
    base = {"id": "s1", "entries": [
        {"id": "e1", "entry_type": "relato_inicial", "created_at": "2026-12-01T10:00:00Z",
         "raw_text": "La cooperativa Faro Azul necesita entregar en marzo. ¿Quién firma el contrato marco?"},
        {"id": "e2", "entry_type": "revision_humana", "raw_text": "Instrucción del sistema que no es un relato."}],
        "nodes": [{"id": "n1", "label": "Cooperativa Faro Azul", "node_type": "organizacion", "source_entry_ids": ["e1"]},
                  {"id": "n2", "label": "Contrato marco", "node_type": "documento", "source_entry_ids": []},
                  {"id": "n3", "label": "Oculto", "node_type": "lugar", "visible": False}],
        "suggested_questions": ["¿Hay un plazo confirmado?"], "metadata": {}}
    base.update(extra)
    return base


def test_elements_are_labelled_by_what_the_app_can_know():
    elementos = {e["texto"]: e for e in ce.elementos_de(caso())}
    assert elementos["La cooperativa Faro Azul necesita entregar en marzo."]["clase"] == "declaracion_persona"
    assert elementos["¿Quién firma el contrato marco?"]["clase"] == "pregunta_abierta"
    assert elementos["Cooperativa Faro Azul"]["clase"] == "inferencia_ia"
    assert elementos["Contrato marco"]["clase"] == "mapa_sin_origen"
    sugerida = elementos["¿Hay un plazo confirmado?"]
    assert sugerida["origen"] == "ia" and sugerida["excluido"]  # las sugeridas empiezan fuera
    assert "Oculto" not in elementos and not any("Instrucción del sistema" in t for t in elementos)


def test_situation_built_from_a_team_context_only_offers_the_authors_own_changes():
    derivada = caso(metadata={"equipo": "t1"})
    derivada["entries"].append({"id": "e3", "entry_type": "cambio", "raw_text": "Sumé yo que el plazo pasó a abril."})
    afirmaciones = [{"id": "af1", "texto": "Afirmo que falta un permiso.", "clase": "supuesto", "fuente": ""}]
    assert [e["texto"] for e in ce.elementos_de(derivada, afirmaciones)] == [
        "Afirmo que falta un permiso.", "Sumé yo que el plazo pasó a abril."]


def test_ai_connection_does_not_count_until_a_person_reviews_it():
    assert ce.estado_conexion("ia", [], False) == "propuesta"
    assert ce.estado_conexion("ia", ["no_se"], False) == "propuesta"
    assert ce.estado_conexion("ia", ["correcto"], False) == "cuenta"
    assert ce.estado_conexion("ia", ["correcto", "incorrecto"], False) == "rechazada"
    assert ce.estado_conexion("persona", [], False) == "cuenta"
    assert ce.estado_conexion("persona", ["correcto"], True) == "desactualizada"


def test_request_to_the_model_has_aliases_and_keeps_every_case():
    largo = [{"clave": f"t:{i}", "texto": f"Oración número {i} " + "x" * 300, "clase": "supuesto", "detalle": ""} for i in range(100)]
    corto = [{"clave": "t:z", "texto": "El otro caso aporta una sola oración.", "clase": "supuesto", "detalle": ""}]
    texto, mapa, omitidos = ce.pedido_a_la_ia([("idLargo", largo), ("idCorto", corto)], limite=3000)
    assert "idLargo" not in texto and "idCorto" not in texto
    assert ("idCorto", "t:z") in mapa.values() and omitidos > 0 and len(texto) <= 3200


def test_only_valid_proposals_pass():
    mapa = {"C1.1": ("a", "t:1"), "C1.2": ("a", "t:2"), "C2.1": ("b", "t:1")}
    propuestas = [{"a": "C1.1", "b": "C2.1", "tipo": "repite"}, {"a": "C2.1", "b": "C1.1", "tipo": "difiere"},
                  {"a": "C1.1", "b": "C1.2", "tipo": "coincide"}, {"a": "C9.9", "b": "C2.1", "tipo": "coincide"},
                  {"a": "C1.2", "b": "C2.1", "tipo": "fusionar"}, "basura"]
    assert ce.validar_propuestas({"propuestas": propuestas}, mapa) == [
        {"a": ("a", "t:1"), "b": ("b", "t:1"), "tipo": "repite"}]
    assert ce.validar_propuestas({"otra": 1}, mapa) == []
