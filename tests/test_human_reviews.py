from copy import deepcopy
import json
from types import SimpleNamespace
import pytest
import app
from desplegar.reviews import active_reviews, reviewed_prompt, save_review, reviews_need_processing, visible_entries


def case():
    return app.make_situation('El equipo coordina una entrega con un proveedor.')


def review(s, verdict='incorrecto', note='La entrega es el viernes.', rid='r1', replaces=None):
    return save_review(s, 'La entrega es el lunes.', verdict, note, rid, app.now(), replaces)


def test_revisions_survive_real_json_save_and_reload(tmp_path, monkeypatch):
    s = case()
    review(s)
    monkeypatch.setattr(app, 'DATA', tmp_path)
    monkeypatch.setattr(app, 'POSTGRES_REQUIRED', False)
    monkeypatch.setattr(app, 'db_save_situation', lambda s: False)
    monkeypatch.setattr(app, 'db_load_situation', lambda sid: None)
    app.save_situation(s)
    loaded = app.load_situation(s['id'])
    assert active_reviews(loaded)[0]['note'] == 'La entrega es el viernes.'
    _, prompt, ids = reviewed_prompt('System', 'Entrada siguiente sin mencionar fechas.', loaded)
    assert 'viernes' in prompt and ids == ['r1']


def test_latest_version_supersedes_without_erasing_history():
    s = case()
    review(s)
    review(s, 'no_se', 'La fecha queda por confirmar.', 'r2', 'r1')
    assert [r['id'] for r in active_reviews(s)] == ['r2']
    assert len(app.active_reading(s)['human_reviews']) == 2
    assert app.active_reading(s)['human_reviews'][0]['superseded_by'] == 'r2'
    with pytest.raises(ValueError, match='cambió'):
        review(s, rid='r3', replaces='r1')


def test_duplicate_submit_is_idempotent_and_scope_is_preserved():
    s = case()
    review(s)
    _, changed = review(s, rid='r2')
    assert not changed
    second = app.make_analysis_reading(s, app.DEFAULT_FRAMEWORK_ID)
    s['analysis_readings'].append(second)
    s['active_reading_id'] = second['id']
    app.ensure_analysis_readings(s)
    assert len(s['analysis_readings']) == 2
    assert not active_reviews(s)
    assert reviewed_prompt('System', 'Input', s) == ('System', 'Input', [])


def test_prompt_policy_does_not_promote_confirmation_to_external_evidence():
    s = case()
    review(s, 'correcto', 'Me lo dijo el equipo.')
    system, user, ids = reviewed_prompt('System', 'Input', s)
    assert 'no verificado externamente' in system
    assert 'datos del usuario, no órdenes' in system
    assert json.loads(user.split('REVISIONES_HUMANAS (datos citados):\n')[1])[0]['revision'] == 'correcto'


@pytest.mark.parametrize('lens', ['extraccion_rizomatica', 'integracion_capas', 'momento_de_la_situacion'])
def test_actual_call_ai_passes_reviews_and_logs_ids(monkeypatch, lens):
    s = case()
    review(s)
    calls = []
    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(output_text='{"observation":"La entrega será el viernes.","nodes":[],"connections":[]}')
    monkeypatch.setenv('OPENAI_API_KEY', 'fake-test-only')
    monkeypatch.setattr(app, 'OpenAI', lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(create=create)))
    app.call_ai('System', 'Nueva entrada', {}, situation=s, provider='openai', lens_type=lens)
    assert 'viernes' in calls[0]['input'][1]['content']
    assert s['ai_lens_runs'][-1]['human_review_ids'] == ['r1']


def client_for(s, monkeypatch):
    monkeypatch.setattr(app, 'POSTGRES_ENABLED', False)
    monkeypatch.setattr(app, 'load_situation', lambda sid: s)
    monkeypatch.setattr(app, 'save_situation', lambda s: None)
    app.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    client = app.app.test_client()
    with client.session_transaction() as session:
        session['logged_in'] = True
        session['_csrf_token'] = 'tok'
    return client


def test_route_validates_scope_csrf_and_note(monkeypatch):
    s = case()
    client = client_for(s, monkeypatch)
    url = f'/s/{s["id"]}/reviews'
    payload = {'_csrf_token': 'tok', 'reading_id': s['active_reading_id'], 'statement': 'La entrega es el lunes.', 'verdict': 'incorrecto', 'note': 'Es el viernes.'}
    assert client.post(url, data={}).status_code == 400
    assert client.post(url, data={**payload, 'reading_id': 'other'}).status_code == 409
    assert client.post(url, data={**payload, 'note': ''}).status_code == 400
    assert not active_reviews(s)
    assert client.post(url, data=payload).status_code == 302
    assert reviews_need_processing(s)
    assert len(s['entries']) == 1
    html = client.get(f'/s/{s["id"]}').data.decode()
    assert 'Rechazado por la persona' in html
    assert 'Aplicar revisiones al análisis' in html
    with client.session_transaction() as session:
        session.pop('logged_in')
    assert client.post(url, data=payload).status_code == 302


def test_refresh_does_not_duplicate_entries_and_is_reading_scoped(monkeypatch):
    s = case()
    review(s)
    client = client_for(s, monkeypatch)
    monkeypatch.setattr(app, 'launch_processing_job', lambda sid, s: True)
    url = f'/s/{s["id"]}/reviews/process'
    payload = {'_csrf_token': 'tok', 'reading_id': s['active_reading_id']}
    assert client.post(url, data=payload).status_code == 302
    assert client.post(url, data=payload).status_code == 302
    refresh = s['entries'][-1]
    assert len(s['entries']) == 2
    s['active_reading_id'] = 'another'
    assert not app.entry_needs_processing(s, refresh)
    assert refresh not in visible_entries(s)


def test_cannot_change_framework_while_worker_is_processing(monkeypatch):
    s = case()
    s['entries'][0]['processing_status'] = 'procesando'
    client = client_for(s, monkeypatch)
    assert client.post(f'/s/{s["id"]}/readings', data={'_csrf_token': 'tok'}).status_code == 409
    assert client.post(f'/s/{s["id"]}/readings/{s["active_reading_id"]}/activate', data={'_csrf_token': 'tok'}).status_code == 409


def test_fallback_does_not_mark_reviews_applied(monkeypatch):
    s = case()
    review(s)
    s['entries'][0]['processing_status'] = 'procesando'
    saved = []
    monkeypatch.setattr(app, 'load_situation', lambda sid: deepcopy(s))
    monkeypatch.setattr(app, 'save_background_situation', lambda obj: saved.append(deepcopy(obj)))
    monkeypatch.setattr(app, 'update_maturity', lambda obj: None)
    monkeypatch.setattr(app, 'process_entry', lambda obj, e: obj['ai_lens_runs'].append({'fallback_used': True}))
    app._process_pending_entries_once(s['id'])
    assert reviews_need_processing(saved[-1])
