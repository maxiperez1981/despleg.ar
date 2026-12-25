from copy import deepcopy
import pytest
import app
from desplegar.context_integrity import proposed_movements
from desplegar.reviews import save_review


def case():
    return app.make_situation('La escuela prepara una prueba con docentes voluntarios.')


def test_node_revision_preserves_identity_history_and_review_provenance():
    s = case()
    n = app.add_node(s, {'label': 'Escuela', 'description': 'El proyecto está aprobado.'}, 'first')
    original_id = n['id']
    save_review(s, 'El proyecto está aprobado.', 'incorrecto', 'Solo se autorizó explorar.', 'r1', app.now())
    app.add_node(s, {'label': 'Escuela', 'description': 'Solo se autorizó explorar.', 'epistemic_category': 'declaracion_persona'}, 'second')
    assert len(s['nodes']) == 1 and n['id'] == original_id
    assert n['description'] == 'Solo se autorizó explorar.'
    assert n['revision_history'][0]['before']['description'] == 'El proyecto está aprobado.'
    assert n['revision_history'][0]['human_review_ids'] == ['r1']
    assert n['source_entry_ids'] == ['first', 'second']
    app.add_node(s, {'label': 'Escuela'}, 'third')
    assert n['description'] == 'Solo se autorizó explorar.'


def test_connection_is_revised_instead_of_ignored():
    s = case()
    for label in ('Escuela', 'Docentes'):
        app.add_node(s, {'label': label}, 'first')
    item = {'source_label': 'Escuela', 'target_label': 'Docentes', 'relation_type': 'favorece',
            'description': 'La escuela financia la implementación de IA.'}
    c = app.add_connection(s, item, 'first')
    app.add_connection(s, dict(item, description='La escuela habilita explorar sin presupuesto confirmado.'), 'second')
    assert len(s['connections']) == 1
    assert 'sin presupuesto' in c['description']
    assert c['revision_history'][0]['entry_id'] == 'second'


def test_failed_model_output_cannot_overwrite_current_map():
    s = case()
    app.add_node(s, {'label': 'Escuela', 'description': 'Dato vigente'}, 'first')
    before = deepcopy(s['nodes'])
    app.apply_reading(s, {'_engine_ok': False, 'nodes': [{'label': 'Escuela', 'description': 'Fallback genérico'}]}, 'second')
    assert s['nodes'] == before


@pytest.mark.parametrize('relation', ['confirma', 'valida', 'asiste_actualmente_a', 'esta_cerca_de'])
def test_relation_label_and_confidence_do_not_establish_evidence(relation):
    assert app.relation_epistemic_category({'relation_type': relation, 'confidence': .99}) == 'inferencia_ia'


def test_new_inference_does_not_inherit_old_human_category():
    s = case()
    n = app.add_node(s, {'label': 'Escuela', 'description': 'Dato inicial', 'epistemic_category': 'declaracion_persona'}, 'first')
    app.add_node(s, {'label': 'Escuela', 'description': 'Interpretación nueva'}, 'second')
    assert n['epistemic_category'] == 'inferencia_ia'
    assert app.context_claims(s)[0]['claim'] == 'Interpretación nueva'


def test_model_cannot_confirm_execution_or_inflate_maturity():
    payload = {'leverage_moves': [{'label': 'Consultar a docentes', 'status': 'completado', 'evidence_generated': 'Una entrevista supuesta'}],
               'maturity_details': {'movimientos_iniciados': 2, 'movimientos_completados': 1}}
    result = proposed_movements(payload)
    assert result['leverage_moves'][0]['status'] == 'disponible'
    assert 'evidence_generated' not in result['leverage_moves'][0]
    assert result['maturity_details']['movimientos_completados'] == 0
    assert payload['leverage_moves'][0]['status'] == 'completado'
    s = case()
    s['lens_cycles'] = [{'integration': payload}]
    assert app.latest_integration(s)['leverage_moves'][0]['status'] == 'disponible'


def test_revision_survives_save_reload(tmp_path, monkeypatch):
    s = case()
    app.add_node(s, {'label': 'Escuela', 'description': 'Antes'}, 'first')
    app.add_node(s, {'label': 'Escuela', 'description': 'Después'}, 'second')
    monkeypatch.setattr(app, 'DATA', tmp_path)
    monkeypatch.setattr(app, 'POSTGRES_REQUIRED', False)
    monkeypatch.setattr(app, 'db_save_situation', lambda s: False)
    monkeypatch.setattr(app, 'db_load_situation', lambda sid: None)
    app.save_situation(s)
    loaded = app.load_situation(s['id'])
    assert loaded['nodes'][0]['description'] == 'Después'
    assert loaded['nodes'][0]['revision_history'][0]['before']['description'] == 'Antes'
