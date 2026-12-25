"""Lecturas por plano que viajan a un modelo: entran todas, repartiéndose el espacio.

Antes se cortaba el JSON completo en un número fijo de caracteres, así que los
últimos planos quedaban afuera. Acá cada plano recibe su parte del presupuesto
(lo que no usa uno chico pasa a los demás) y, si no le alcanza, se acortan sus
textos y listas antes de cortar nada.
"""
import json

PREVIOUS_PLANES_BUDGET = 8000   # lo que ve cada plano de los anteriores
INTEGRATION_BUDGET = 30000      # lo que ve la integración de una ronda
LAYERS_BUDGET = 16000           # planos ya guardados que se vuelven a enviar
PREFERENCES_BUDGET = 8000       # planos elegidos o propuestos por la persona

# (largo máximo de cada texto, elementos máximos de cada lista)
_LEVELS = ((1200, 10), (700, 7), (450, 5), (300, 3), (180, 2), (100, 1))
_EMPTY = (None, '', [], {})


def _prune(value, text_limit=None, list_limit=None):
    """Quita metadatos del motor («_…») y vacíos; acorta si se le pide."""
    if isinstance(value, dict):
        pruned = ((k, _prune(v, text_limit, list_limit)) for k, v in value.items() if not str(k).startswith('_'))
        return {k: v for k, v in pruned if v not in _EMPTY}
    if isinstance(value, list):
        pruned = (_prune(v, text_limit, list_limit) for v in value[:list_limit])
        return [v for v in pruned if v not in _EMPTY]
    if isinstance(value, str) and text_limit is not None and len(value) > text_limit:
        return value[:text_limit - 1] + '…'
    return value


def _dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), default=str)


def _fit(item, limit):
    for text_limit, list_limit in _LEVELS:
        text = _dump(_prune(item, text_limit, list_limit))
        if len(text) <= limit:
            return text
    return text[:max(limit - 1, 0)] + '…'


def fit_items(items, budget):
    """Todos los elementos, en su orden, dentro de un presupuesto de caracteres."""
    items = list(items or [])
    full = [_dump(_prune(item)) for item in items]
    out = [''] * len(items)
    left = budget
    by_size = sorted(range(len(items)), key=lambda i: len(full[i]))
    for position, i in enumerate(by_size):
        share = left // (len(items) - position)
        out[i] = full[i] if len(full[i]) <= share else _fit(items[i], share)
        left -= len(out[i])
    return '[' + ',\n'.join(out) + ']'
