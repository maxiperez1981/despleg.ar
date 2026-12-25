from copy import deepcopy
import pytest
import app as module


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(module, 'POSTGRES_ENABLED', False)
    module.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    with module.app.test_client() as client:
        with client.session_transaction() as session:
            session['logged_in'] = True
            session['_csrf_token'] = 'tok'
        yield client


@pytest.mark.parametrize('text', ['Mi pareja cambió de trabajo', 'Mi sueño es estudiar música', 'Me preocupa el presupuesto'])
def test_acknowledgement_does_not_invent_an_interpretation(text):
    reply = module.build_dialogue_reply({'title': 'Trabajo'}, text)
    assert 'Todavía no lo analicé' in reply
    assert 'barco' not in reply
    assert 'compra' not in reply


def test_failed_entry_rolls_back_partial_analysis_and_releases_waiting_entries(monkeypatch):
    case = {'id': 'abcdef123456', 'entries': [
        {'id': str(i), 'entry_type': 'cambio', 'processing_status': 'procesando', 'processing_started_at': module.now()}
        for i in range(3)
    ], 'nodes': []}
    saves = []
    calls = []
    monkeypatch.setattr(module, 'load_situation', lambda sid: deepcopy(case))
    monkeypatch.setattr(module, 'save_background_situation', lambda s: saves.append(deepcopy(s)))
    monkeypatch.setattr(module, 'active_reading', lambda s: None)
    monkeypatch.setattr(module, 'update_maturity', lambda s: None)
    def process(s, e):
        calls.append(e['id'])
        s['nodes'].append({'id': e['id']})
        if e['id'] == '1':
            raise RuntimeError('provider unavailable')
    monkeypatch.setattr(module, 'process_entry', process)
    module._process_pending_entries_once(case['id'])
    final = saves[-1]
    assert calls == ['0', '1']
    assert final['nodes'] == [{'id': '0'}]
    assert [e['processing_status'] for e in final['entries']] == ['procesada', 'error', 'pendiente']
    assert 'processing_started_at' not in final['entries'][2]


def test_retry_reuses_entries_without_reprocessing_completed_ones(client, monkeypatch):
    case = module.make_situation('El equipo debe acordar las fechas.')
    case['entries'][0]['processing_status'] = 'procesada'
    case['entries'].extend([
        {'id': 'failed', 'entry_type': 'cambio', 'processing_status': 'error', 'raw_text': 'La fecha cambió', 'processing_error': 'RuntimeError'},
        {'id': 'pending', 'entry_type': 'cambio', 'processing_status': 'pendiente', 'raw_text': 'Falta confirmar el recurso'},
    ])
    monkeypatch.setattr(module, 'load_situation', lambda sid: case)
    monkeypatch.setattr(module, 'save_situation', lambda s: None)
    launched = []
    class Thread:
        def __init__(self, target, args, daemon):
            launched.append(args)
        def start(self):
            pass
    monkeypatch.setattr(module.threading, 'Thread', Thread)
    try:
        result = client.post(f'/s/{case["id"]}/entries/retry', data={'_csrf_token': 'tok'})
        assert result.status_code == 302
        assert len(case['entries']) == 3
        assert [e['processing_status'] for e in case['entries']] == ['procesada', 'procesando', 'procesando']
        assert case['entries'][1]['raw_text'] == 'La fecha cambió'
        assert 'processing_error' not in case['entries'][1]
        again = client.post(f'/s/{case["id"]}/entries/retry', data={'_csrf_token': 'tok'})
        assert again.status_code == 409
        assert len(launched) == 1
    finally:
        module.PROCESSING_SITUATIONS.discard(case['id'])


def test_retry_requires_csrf_and_login(client, monkeypatch):
    monkeypatch.setattr(module, 'load_situation', lambda sid: pytest.fail('unauthorized access'))
    assert client.post('/s/abcdef123456/entries/retry').status_code == 400
    with client.session_transaction() as session:
        session.pop('logged_in')
    assert client.post('/s/abcdef123456/entries/retry', data={'_csrf_token': 'tok'}).status_code == 302
    assert client.get('/s/abcdef123456/processing-status').status_code == 302


def test_status_returns_only_counts_without_writing(client, monkeypatch):
    case = module.make_situation('Contenido privado que no debe salir en el estado')
    monkeypatch.setattr(module, 'load_situation', lambda sid: case)
    monkeypatch.setattr(module, 'save_situation', lambda s: pytest.fail('status must not write'))
    response = client.get(f'/s/{case["id"]}/processing-status')
    assert response.status_code == 200
    assert response.json == {'pendiente': 1, 'procesando': 0, 'procesada': 0, 'error': 0}
    assert response.headers['Cache-Control'] == 'no-store'
    assert b'Contenido privado' not in response.data


def test_failed_entry_exposes_retry_and_preserves_text(client, monkeypatch):
    case = module.make_situation('Relato que debe conservarse')
    case['entries'][0]['processing_status'] = 'error'
    monkeypatch.setattr(module, 'load_situation', lambda sid: case)
    response = client.get(f'/s/{case["id"]}')
    html = response.data.decode()
    assert response.status_code == 200
    assert 'Reintentar análisis' in html
    assert 'Relato que debe conservarse' in html
    assert 'El análisis de esta entrada falló' in html
