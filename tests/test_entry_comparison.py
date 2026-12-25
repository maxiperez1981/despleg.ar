from copy import deepcopy
import json
import app
from desplegar.comparison import compare_states, record_entry_comparison


def state():
    return {'nodes': [{'id': 'a', 'label': 'Equipo A', 'description': 'Entrega el lunes', 'state': 'estable'}],
            'connections': [], 'layer_integrations': [{'result': {'observation': 'La entrega es el lunes.',
                'research_questions': ['¿Quién confirma la fecha?', '¿Cuál es el costo?']}}]}


def test_changes_use_ids_and_ignore_metadata():
    before = state()
    after = deepcopy(before)
    after['nodes'][0].update(description='Entrega el viernes', updated_at='later', confidence=.9)
    after['nodes'].append({'id': 'b', 'label': 'Proveedor'})
    after['connections'].append({'id': 'c', 'source_node_id': 'a', 'target_node_id': 'b', 'description': 'Necesita el recurso del proveedor'})
    result = compare_states(before, after)
    assert [a['label'] for a in result['added']] == ['Proveedor', 'Equipo A → Proveedor']
    assert result['changed'] == [{'category': 'Actor o elemento', 'label': 'Equipo A', 'fields': [
        {'field': 'Descripción', 'before': 'Entrega el lunes', 'after': 'Entrega el viernes'}]}]
    only_metadata = deepcopy(before)
    only_metadata['nodes'][0]['updated_at'] = 'later'
    assert not compare_states(before, only_metadata)['changed']


def test_questions_disappearing_are_not_classified_as_resolved():
    before = state()
    after = deepcopy(before)
    after['layer_integrations'][-1]['result']['research_questions'] = [
        {'question': 'Quién confirma la fecha'}, '¿Hay otro proveedor?']
    result = compare_states(before, after)
    assert result['pending'][0]['continued'] is True
    assert result['pending'][1]['continued'] is False
    assert result['questions_absent'] == ['¿Cuál es el costo?']
    assert 'resolved' not in result


def test_first_analysis_and_deletions_are_explicit():
    assert not compare_states({}, state())['has_previous']
    assert compare_states(state(), {})['removed'] == [{'category': 'Actor o elemento', 'label': 'Equipo A'}]


def test_comparison_stays_with_reading_and_survives_serialization():
    case = app.make_situation('El equipo prepara una entrega')
    before = deepcopy(case)
    case['nodes'] = state()['nodes']
    entry = case['entries'][0]
    record_entry_comparison(before, case, entry, app.now())
    app.sync_active_reading_from_situation(case)
    saved = json.loads(json.dumps(case))
    assert len(app.active_reading(saved)['entry_comparisons']) == 1
    another = app.make_analysis_reading(saved, app.DEFAULT_FRAMEWORK_ID)
    saved['analysis_readings'].append(another)
    saved['active_reading_id'] = another['id']
    assert not another.get('entry_comparisons')
    record_entry_comparison(before, saved, entry, app.now())
    assert not another.get('entry_comparisons')


def test_worker_records_only_successful_analysis(monkeypatch):
    case = app.make_situation('El equipo prepara una entrega')
    case['entries'][0]['processing_status'] = 'procesando'
    saved = []
    monkeypatch.setattr(app, 'load_situation', lambda sid: deepcopy(case))
    monkeypatch.setattr(app, 'save_background_situation', lambda s: saved.append(deepcopy(s)))
    monkeypatch.setattr(app, 'update_maturity', lambda s: None)
    monkeypatch.setattr(app, 'process_entry', lambda s, e: s['nodes'].extend(state()['nodes']))
    app._process_pending_entries_once(case['id'])
    event = app.active_reading(saved[-1])['entry_comparisons'][0]
    assert event['entry_id'] == case['entries'][0]['id']
    assert event['source_text'] == case['entries'][0]['raw_text']
    assert event['added'][0]['label'] == 'Equipo A'
    def fail(s, e):
        s['nodes'].extend(state()['nodes'])
        raise RuntimeError('failed')
    monkeypatch.setattr(app, 'process_entry', fail)
    saved.clear()
    app._process_pending_entries_once(case['id'])
    assert not app.active_reading(saved[-1]).get('entry_comparisons')


def test_legacy_reading_does_not_fabricate_history_and_html_is_escaped(monkeypatch):
    case = app.make_situation('Relato de prueba')
    monkeypatch.setattr(app, 'POSTGRES_ENABLED', False)
    monkeypatch.setattr(app, 'load_situation', lambda sid: case)
    app.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    with app.app.test_client() as client:
        with client.session_transaction() as session:
            session['logged_in'] = True
        html = client.get(f'/s/{case["id"]}').data.decode()
        assert 'no tienen un registro completo' in html
        before = deepcopy(case)
        case['nodes'].append({'id': 'a', 'label': '<script>alert(1)</script>'})
        record_entry_comparison(before, case, case['entries'][0], app.now())
        html = client.get(f'/s/{case["id"]}').data.decode()
        assert 'Ver cambios y entrada de origen' in html
        assert '<script>alert(1)</script>' not in html
        assert f'id="entry-{case["entries"][0]["id"]}"' in html
