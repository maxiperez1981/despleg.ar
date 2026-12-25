from copy import deepcopy
import pytest
from werkzeug.datastructures import MultiDict
import app
from desplegar.plane_payload import normalize_plane_payload


def case():
    return app.make_situation('La escuela necesita coordinar horarios del equipo docente.')


@pytest.mark.parametrize('key', ['layer', 'plane', 'plano', 'capa'])
def test_aliases_survive_validation_and_storage(key):
    s = case()
    view = {key: 'educativa', 'force': 'Coordinación docente',
            'manifestations': ['Horarios del equipo docente'],
            'interest': 'Coordinar la escuela', 'leverage': 'Revisar los horarios',
            'node_reinterpretations': ['invalid', None]}
    result, quality = app.semantic_quality_gate(s, {'layer_view': view}, expected_layer='educativa')
    assert not quality['rejected']
    app.apply_layer_views(s, result)
    assert s['layer_views'][0]['layer'] == 'educativa'
    result, quality = app.semantic_quality_gate(s, {'layer_view': view}, expected_layer='laboral')
    assert quality['rejected']


def test_non_object_is_rejected():
    with pytest.raises(ValueError):
        normalize_plane_payload([], app.normalize_layer_name)


def test_framework_specific_plane_is_saved(monkeypatch):
    s = case()
    monkeypatch.setattr(app, 'framework_force_catalog', lambda s: {'mediaciones': 'Mediaciones'})
    app.apply_layer_views(s, {'layer_views': [{'layer': 'mediaciones', 'force': 'Horarios'}]})
    assert s['layer_views'][0]['layer'] == 'mediaciones'


def test_deselection_is_persistent_even_with_existing_view():
    s = case()
    s['layer_views'] = [{'layer': 'educativa', 'force': 'Horarios'}]
    app.update_plane_preferences_from_form(s, MultiDict())
    option = next(o for o in app.plane_display_options(s) if o['layer'] == 'educativa')
    assert not option['selected']
    assert not app.choose_next_layer_specs(s)
    assert not app.detect_force_specs(s, s['entries'][0], {})


def test_selection_not_silently_capped_at_five():
    s = case()
    s['plane_preferences'] = [{'layer': 'custom_plano_' + str(i), 'selected': True} for i in range(7)]
    assert len(app.choose_next_layer_specs(s)) == 7


def test_queue_snapshots_selection_without_running_models(monkeypatch):
    s = case()
    s['plane_preferences'] = [{'layer': 'educativa', 'selected': True}]
    launched = []
    monkeypatch.setattr(app, 'launch_processing_job', lambda sid, value: launched.append(deepcopy(value)) or True)
    monkeypatch.setattr(app, 'call_ai', lambda *a, **kw: pytest.fail('Synchronous AI request'))
    assert app.queue_plane_generation(s['id'], s)
    entry = launched[0]['entries'][-1]
    assert entry['processing_status'] == 'pendiente'
    assert entry['plane_specs'][0]['layer'] == 'educativa'
    assert entry['review_reading_id'] == s['active_reading_id']


def test_worker_dispatches_plane_entry_without_duplication(monkeypatch):
    s = case()
    entry = {'id': 'plane-test', 'entry_type': 'generacion_capas', 'plane_specs': []}
    s['entries'].append(entry)
    app.process_entry(s, entry)
    assert sum(e['id'] == 'plane-test' for e in s['entries']) == 1
    assert 'No hay planos' in entry['change_summary']
