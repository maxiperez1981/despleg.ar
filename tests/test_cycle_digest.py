"""Ningún plano queda afuera de lo que se envía a los modelos."""
import json

import app
from desplegar.cycle_digest import INTEGRATION_BUDGET, fit_items

LAYERS = ['educativa', 'laboral', 'vincular', 'economica', 'maduracion']


def reading(layer, size=6000):
    return {'observation': f'OBS-{layer} ' + 'x' * size, 'nodes': [], 'connections': [],
            'layer_views': [{'layer': layer, 'force': f'FUERZA-{layer}', 'manifestations': ['y' * 900] * 8}],
            '_engine_ok': True}


def test_small_readings_travel_complete_and_without_engine_metadata():
    items = [{'layer': 'educativa', 'result': {'observation': 'Horarios', '_engine_ok': True}}]
    assert json.loads(fit_items(items, 1000)) == [{'layer': 'educativa', 'result': {'observation': 'Horarios'}}]
    assert fit_items([], 1000) == '[]'


def test_every_plane_fits_within_budget():
    items = [{'layer': layer, 'result': reading(layer, 20000)} for layer in LAYERS]
    for budget in (30000, 8000, 2000):
        text = fit_items(items, budget)
        assert len(text) <= budget + 2 * len(items)
        assert all(layer in text for layer in LAYERS)


def test_unused_share_goes_to_larger_planes():
    items = [{'a': 'corto'}, {'b': 'z' * 900}]
    assert 'z' * 900 in fit_items(items, 1000)


def run_with_fake_models(monkeypatch, action):
    prompts = []

    def fake(system, user, fallback, provider='openai', lens_type='', **kwargs):
        prompts.append((lens_type, user))
        for prefix in ('expansion_capa_', 'capa_'):
            if lens_type.startswith(prefix):
                return reading(lens_type[len(prefix):])
        return dict(fallback)

    monkeypatch.setattr(app, 'call_ai', fake)
    s = app.make_situation('La escuela necesita coordinar los horarios del equipo docente antes del próximo ciclo lectivo.')
    s['plane_preferences'] = [{'layer': layer, 'selected': True} for layer in LAYERS]
    action(s)
    return prompts


def assert_all_planes_arrive(prompts, integration, prefix):
    final = next(user for lens, user in prompts if lens == integration)
    assert all(f'FUERZA-{layer}' in final for layer in LAYERS)
    assert len(final) < INTEGRATION_BUDGET + 12000
    last = next(user for lens, user in prompts if lens == prefix + LAYERS[-1])
    assert all(f'FUERZA-{layer}' in last for layer in LAYERS[:-1])


def test_first_reading_integrates_every_plane(monkeypatch):
    prompts = run_with_fake_models(monkeypatch, lambda s: app.process_entry(s, s['entries'][0]))
    assert_all_planes_arrive(prompts, 'integracion_capas', 'capa_')


def test_plane_round_integrates_every_plane(monkeypatch):
    prompts = run_with_fake_models(monkeypatch, app.generate_more_layers)
    final = next(user for lens, user in prompts if lens == 'integracion_expansion_capas')
    assert all(f'FUERZA-{layer}' in final for layer in LAYERS)
