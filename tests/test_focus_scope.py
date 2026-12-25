from types import SimpleNamespace
import pytest
import app
from desplegar.focus_scope import (active_focus_scope, clean_criteria, criteria_reading_state, focus_records, save_focus_scope, standing_criteria)


def case(text='El equipo decide si renueva un contrato con un proveedor.'):
    return app.make_situation(text)


def criteria(*keys, custom=None):
    return clean_criteria(keys or ('tiempo', 'costo_error'), {'tiempo': 'Hay que responder esta semana.'}, custom)


def save(s, amplitude='amplio', crit=None, reason='Son los que uso en mi área.', left_out='', change='', rid='f1', standing=None, replaces=None):
    return save_focus_scope(s, amplitude, crit if crit is not None else criteria(), reason, left_out, change, rid, app.now(), standing, replaces)


def test_validates_the_method_without_scoring_criteria():
    s = case()
    with pytest.raises(ValueError, match='estrecho o uno amplio'):
        save(s, amplitude='')
    with pytest.raises(ValueError, match='al menos un criterio'):
        save(s, crit=[])
    with pytest.raises(ValueError, match='por qué elegiste'):
        save(s, reason='  ')
    with pytest.raises(ValueError, match='qué queda afuera'):
        save(s, amplitude='estrecho')
    record, changed = save(s, amplitude='estrecho', left_out='No miro a otros proveedores.')
    assert changed and active_focus_scope(s) is record
    assert record['criteria'][0] == {'key': 'tiempo', 'label': 'Cuánto tiempo hay para decidir', 'note': 'Hay que responder esta semana.'}
    assert not any('score' in c or 'weight' in c for c in record['criteria'])


def test_clean_criteria_ignores_unknown_keys_and_normalizes_custom_ones():
    crit = clean_criteria(['tiempo', 'inventado', 'tiempo'], {}, [('  Impacto en  el equipo ', 'Alto'), ('impacto en el equipo', ''), ('', 'sin nombre')])
    assert [c['key'] for c in crit] == ['tiempo', 'propio:impacto en el equipo']
    assert crit[1]['label'] == 'Impacto en  el equipo'


def test_duplicate_submit_is_idempotent_and_revision_keeps_the_trace():
    s = case()
    save(s)
    _, changed = save(s, rid='f2')
    assert not changed and len(focus_records(s)) == 1
    with pytest.raises(ValueError, match='Revisala desde su registro'):
        save(s, amplitude='estrecho', left_out='Nada más.', rid='f2')
    with pytest.raises(ValueError, match='razón del cambio'):
        save(s, amplitude='estrecho', left_out='Nada más.', rid='f2', replaces='f1')
    with pytest.raises(ValueError, match='Recargá'):
        save(s, amplitude='estrecho', left_out='Nada más.', change='Ya no hay tiempo.', rid='f2', replaces='otro')
    record, changed = save(s, amplitude='estrecho', left_out='Nada más.', change='Ya no hay tiempo.', rid='f2', replaces='f1')
    assert changed and record['supersedes'] == 'f1'
    assert focus_records(s)[0]['superseded_by'] == 'f2'
    assert active_focus_scope(s)['id'] == 'f2' and len(focus_records(s)) == 2


def test_standing_criteria_are_sustained_across_cases_and_changes_need_a_reason():
    first, second = case('Primer caso.'), case('Segundo caso.')
    save(first, crit=criteria('tiempo', 'quien_paga'))
    standing = standing_criteria([first, second], exclude_id=second['id'])
    assert [c['key'] for c in standing['criteria']] == ['tiempo', 'quien_paga']
    assert standing['situation_id'] == first['id']
    assert standing_criteria([first], exclude_id=first['id']) is None
    with pytest.raises(ValueError, match='qué tiene este caso que los parecidos no tienen'):
        save(second, crit=criteria('tiempo'), standing=standing)
    record, _ = save(second, crit=criteria('tiempo'), change='Acá nadie más paga el error.', standing=standing)
    assert record['deviates_from_standing'] and record['standing_from'] == first['id']
    third = case('Tercer caso.')
    record, _ = save(third, crit=criteria('quien_paga', 'tiempo'), standing=standing)
    assert not record['deviates_from_standing']


def test_record_survives_real_json_save_and_reload(tmp_path, monkeypatch):
    s = case()
    save(s)
    monkeypatch.setattr(app, 'DATA', tmp_path)
    monkeypatch.setattr(app, 'POSTGRES_REQUIRED', False)
    monkeypatch.setattr(app, 'db_save_situation', lambda s: False)
    monkeypatch.setattr(app, 'db_load_situation', lambda sid: None)
    app.save_situation(s)
    loaded = app.load_situation(s['id'])
    assert active_focus_scope(loaded)['criteria_reason'] == 'Son los que uso en mi área.'


def test_export_includes_the_decision_as_a_human_declaration():
    s = case()
    save(s, amplitude='estrecho', left_out='No comparo otros contratos.')
    payload = app.context_package(s)['focus_scope']
    assert payload['amplitud'] == 'Enfoque estrecho' and payload['que_queda_afuera'] == 'No comparo otros contratos.'
    md = app.context_markdown(s)
    assert '## Amplitud de enfoque' in md and 'Cuánto cuesta equivocarse' in md
    assert 'no puntúa ni pondera estos criterios' in md
    assert '## Amplitud de enfoque' not in app.context_markdown(case())


def test_map_extraction_does_not_receive_the_criteria(monkeypatch):
    s = case()
    save(s, reason='FRASE-TESTIGO-DE-CRITERIOS')
    calls = []
    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(output_text='{"observation":"ok","nodes":[],"connections":[]}')
    monkeypatch.setenv('OPENAI_API_KEY', 'fake-test-only')
    monkeypatch.setattr(app, 'OpenAI', lambda **kwargs: SimpleNamespace(responses=SimpleNamespace(create=create)))
    app.call_ai('System', 'Nueva entrada', {}, situation=s, provider='openai', lens_type='extraccion_rizomatica')
    assert calls and 'FRASE-TESTIGO-DE-CRITERIOS' not in str(calls[0]['input'])


def fake_ai(calls, payload):
    def fake(system, user, fallback, **kwargs):
        calls.append({'system': system, 'user': user, **kwargs})
        return {**payload, '_engine_ok': True, '_engine_used': 'openai'}
    return fake


def test_criteria_reading_sends_the_criteria_and_keeps_them_as_a_declaration(monkeypatch):
    s = case('La cooperativa decide si toma un pedido grande. La harina subió.')
    crit = clean_criteria(['tiempo', 'reversibilidad'], {'tiempo': 'Tres semanas.'}, [('Si el precio cubre los costos', 'No lo sabemos.')])
    save(s, crit=crit, reason='FRASE-TESTIGO')
    calls = []
    monkeypatch.setattr(app, 'call_ai', fake_ai(calls, {'criterios': [
        {'criterio': 'Si el precio cubre los costos', 'lo_que_dice': 'La harina subió.', 'lo_que_falta': 'El costo por unidad.'},
        {'criterio': 'Cuánto tiempo hay para decidir', 'lo_que_dice': 'Tres semanas.', 'lo_que_falta': ''},
    ], 'queda_afuera': 'Otros clientes.'}))
    item = app.run_criteria_reading(s)
    assert len(calls) == 1 and calls[0]['lens_type'] == 'lectura_criterios'
    assert 'FRASE-TESTIGO' in calls[0]['user'] and 'Si el precio cubre los costos (nota de la persona: No lo sabemos.)' in calls[0]['user']
    assert 'La harina subió.' in calls[0]['user'] and 'no los ponderes' in calls[0]['system']
    assert [i['label'] for i in item['items']] == ['Cuánto tiempo hay para decidir', 'Cuánto pueden revertirse la decisión y sus consecuencias', 'Si el precio cubre los costos']
    assert item['items'][0]['dice'] == 'Tres semanas.' and item['items'][1]['dice'] == '' and item['items'][2]['falta'] == 'El costo por unidad.'
    assert item['ok'] and item['queda_afuera'] == 'Otros clientes.'
    payload = app.context_package(s)['focus_scope']['segun_tus_criterios']
    assert payload['criterios'][2]['lo_que_falta_saber'] == 'El costo por unidad.' and payload['desactualizada'] == ''
    md = app.context_markdown(s)
    assert '### Según tus criterios (lectura de IA)' in md and 'No los pondera ni decide' in md


def test_criteria_reading_does_not_call_the_ai_without_a_record():
    assert app.run_criteria_reading(case()) is None


def test_criteria_reading_says_when_it_is_stale(monkeypatch):
    s = case()
    save(s)
    monkeypatch.setattr(app, 'call_ai', fake_ai([], {'criterios': [{'criterio': 'Cuánto tiempo hay para decidir', 'lo_que_dice': 'Esta semana.', 'lo_que_falta': 'La prórroga.'}]}))
    app.run_criteria_reading(s)
    assert criteria_reading_state(s)['stale'] == ''
    s['entries'].append({'id': 'nueva', 'raw_text': 'Dato nuevo.', 'processing_status': 'procesada', 'entry_type': 'aporte'})
    assert 'aportes nuevos' in criteria_reading_state(s)['stale']
    save(s, amplitude='estrecho', left_out='Nada más.', change='Cambió el plazo.', rid='f2', replaces='f1')
    assert 'Cambiaste la amplitud o los criterios' in criteria_reading_state(s)['stale']


def test_background_processing_reads_according_to_the_criteria(monkeypatch):
    s = case()
    save(s)
    s['entries'][0]['processing_status'] = 'procesando'
    calls = []
    monkeypatch.setattr(app, 'load_situation', lambda sid: s)
    monkeypatch.setattr(app, 'save_background_situation', lambda s: None)
    monkeypatch.setattr(app, 'process_entry', lambda s, e: None)
    monkeypatch.setattr(app, 'record_entry_comparison', lambda *a, **k: None)
    monkeypatch.setattr(app, 'call_ai', fake_ai(calls, {'criterios': [{'criterio': 'Cuánto tiempo hay para decidir', 'lo_que_dice': 'Esta semana.', 'lo_que_falta': ''}]}))
    app._process_pending_entries_once(s['id'])
    assert s['entries'][0]['processing_status'] == 'procesada'
    assert [c['lens_type'] for c in calls] == ['lectura_criterios']
    assert criteria_reading_state(s)['reading']['entry_ids'] == [s['entries'][0]['id']]


def client_for(s, monkeypatch, others=()):
    monkeypatch.setattr(app, 'POSTGRES_ENABLED', False)
    monkeypatch.setattr(app, 'load_situation', lambda sid: s)
    monkeypatch.setattr(app, 'save_situation', lambda s: None)
    monkeypatch.setattr(app, 'list_situations', lambda: [s, *others])
    app.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    client = app.app.test_client()
    with client.session_transaction() as session:
        session['logged_in'] = True
        session['_csrf_token'] = 'tok'
    return client


def test_route_saves_revises_and_renders_the_panel(monkeypatch):
    s = case()
    client = client_for(s, monkeypatch)
    url = f'/s/{s["id"]}/amplitud'
    payload = {'_csrf_token': 'tok', 'criteria': ['tiempo', 'reversibilidad'], 'nota_tiempo': 'Una semana.', 'propio_label_1': 'Impacto en el equipo', 'criteria_reason': 'Comparo así decisiones de compras.', 'amplitude': 'estrecho', 'left_out': ''}
    html = client.get(f'/s/{s["id"]}').data.decode()
    assert '¿Qué amplitud de enfoque merece este problema?' in html and 'Es opcional' in html
    assert client.post(url, data={}).status_code == 400
    assert client.post(url, data=payload).status_code == 400
    assert not focus_records(s)
    response = client.post(url, data={**payload, 'left_out': 'No miro precios de otros proveedores.'})
    assert response.status_code == 302 and response.headers['Location'].endswith('#amplitud-enfoque')
    record = active_focus_scope(s)
    assert [c['key'] for c in record['criteria']] == ['tiempo', 'reversibilidad', 'propio:impacto en el equipo']
    html = client.get(f'/s/{s["id"]}').data.decode()
    assert 'Enfoque estrecho' in html and 'Impacto en el equipo' in html and 'Guardar nueva versión' in html
    revision = {**payload, 'amplitude': 'amplio', 'replaces_id': record['id']}
    assert client.post(url, data=revision).status_code == 400
    assert client.post(url, data={**revision, 'change_reason': 'Apareció otra área afectada.'}).status_code == 302
    html = client.get(f'/s/{s["id"]}').data.decode()
    assert 'Huella de cambios · 1 versión(es) anterior(es)' in html and 'Apareció otra área afectada.' in html


def test_route_reads_according_to_the_criteria_and_renders_it(monkeypatch):
    s = case()
    client = client_for(s, monkeypatch)
    url = f'/s/{s["id"]}/amplitud/leer'
    assert client.post(url, data={'_csrf_token': 'tok'}).status_code == 400
    save(s)
    html = client.get(f'/s/{s["id"]}').data.decode()
    assert 'Según tus criterios' in html and 'Leer el contexto según estos criterios' in html
    monkeypatch.setattr(app, 'call_ai', fake_ai([], {'criterios': [{'criterio': 'Cuánto tiempo hay para decidir', 'lo_que_dice': 'Hay que responder esta semana.', 'lo_que_falta': 'Si el proveedor acepta una prórroga.'}], 'queda_afuera': 'Otros proveedores.'}))
    response = client.post(url, data={'_csrf_token': 'tok'})
    assert response.status_code == 302 and response.headers['Location'].endswith('#lectura-criterios')
    html = client.get(f'/s/{s["id"]}').data.decode()
    assert 'Si el proveedor acepta una prórroga.' in html and 'Otros proveedores.' in html and 'Volver a leer según estos criterios' in html
    s['entries'][0]['processing_status'] = 'procesando'
    assert client.post(url, data={'_csrf_token': 'tok'}).status_code == 409


def test_new_case_starts_from_the_standing_criteria(monkeypatch):
    previous, s = case('Caso anterior.'), case()
    save(previous, crit=criteria('quien_paga'), reason='Lo que más pesa es quién paga.')
    html = client_for(s, monkeypatch, [previous]).get(f'/s/{s["id"]}').data.decode()
    assert 'Venís usando estos criterios desde' in html and 'Lo que más pesa es quién paga.' in html
    assert 'Allí escribiste por qué: «Lo que más pesa es quién paga.»' in html
    assert '>Lo que más pesa es quién paga.</textarea>' not in html
    assert 'value="quien_paga" checked' in html and 'value="tiempo" checked' not in html
