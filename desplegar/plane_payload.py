"""Normalize documented plane response variants before semantic validation."""
from copy import deepcopy


def normalize_plane_payload(payload, normalize_layer):
    if not isinstance(payload, dict):
        raise ValueError('La respuesta debe ser un objeto JSON.')
    result = deepcopy(payload)
    for key in ('nodes', 'connections'):
        value = result.get(key, [])
        result[key] = [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []
    views = result.get('layer_views') or result.get('capas') or result.get('layer_view') or []
    if isinstance(views, dict):
        views = [views]
    normalized = []
    for view in views if isinstance(views, list) else []:
        if not isinstance(view, dict):
            continue
        view['layer'] = normalize_layer(view.get('layer') or view.get('capa') or view.get('plane') or view.get('plano') or '')
        for key in ('node_reinterpretations', 'relation_reinterpretations', 'connection_reinterpretations'):
            items = view.get(key, [])
            view[key] = [item for item in items if isinstance(item, dict)] if isinstance(items, list) else []
        normalized.append(view)
    result['layer_views'] = normalized
    result.pop('capas', None)
    result.pop('layer_view', None)
    return result
