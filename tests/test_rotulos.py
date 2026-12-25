"""Los rótulos de las IA son correlativos y no reescriben el registro de las lecturas viejas."""
import os

os.environ.setdefault("FLASK_SECRET_KEY", "prueba")

from desplegar.config import PROVIDER_LABELS
from desplegar.context_views import ai_process_steps


def test_rotulos_correlativos_sin_hueco():
    assert list(PROVIDER_LABELS.values()) == [f"IA {n}" for n in range(1, len(PROVIDER_LABELS) + 1)]
    assert PROVIDER_LABELS == {"openai": "IA 1", "claude": "IA 2", "gemini": "IA 3", "local": "IA 4"}


def test_lectura_vieja_se_muestra_con_el_rotulo_nuevo_sin_cambiar_lo_guardado():
    vieja = {"provider": "gemini", "label": "IA 5 · contrato", "layer": "contrato", "result": {}}
    otra = {"provider": "openai", "label": "IA 1 · educativa", "layer": "educativa", "result": {}}
    # Con un solo plano la pantalla muestra un recorrido genérico, así que hacen falta dos.
    situacion = {"lens_cycles": [{"outputs": [vieja, otra]}]}
    agentes = [paso["agent"] for paso in ai_process_steps(situacion)]
    assert agentes == ["IA generadora", "IA 1", "IA 3"]
    assert vieja == {"provider": "gemini", "label": "IA 5 · contrato", "layer": "contrato", "result": {}}
