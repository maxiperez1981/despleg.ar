"""Conservative provenance and revision handling for generated context."""
from copy import deepcopy

CATEGORIES = {'declaracion_persona', 'inferencia_ia', 'dato_documentado',
              'evidencia_externa', 'supuesto', 'condicion', 'pregunta_abierta'}


def claim_category(item):
    category = item.get('epistemic_category') or item.get('category')
    if category not in CATEGORIES:
        return 'inferencia_ia'
    if category in {'dato_documentado', 'evidencia_externa'} and not (
            item.get('evidence_source') or item.get('trace_reason')):
        return 'inferencia_ia'
    return category


def revise_element(existing, updates, entry_id, timestamp, review_ids=()):
    changes = {key: value for key, value in updates.items() if existing.get(key) != value}
    if changes:
        existing.setdefault('revision_history', []).append({
            'entry_id': entry_id, 'created_at': timestamp,
            'human_review_ids': list(review_ids),
            'before': {key: deepcopy(existing.get(key)) for key in changes},
            'after': deepcopy(changes),
        })
        existing.update(changes)
        existing['updated_at'] = timestamp
        existing['version'] = len(existing['revision_history']) + 1
    if entry_id and entry_id not in existing.setdefault('source_entry_ids', []):
        existing['source_entry_ids'].append(entry_id)
    return existing


def proposed_movements(payload):
    """Model output is a proposal, never confirmation that an action occurred.

    Operates on a copy so historical provider responses remain inspectable.
    This application has no authenticated movement-confirmation workflow yet.
    """
    result = deepcopy(payload)
    if not isinstance(result, dict):
        return {}
    moves = result.get('leverage_moves')
    if isinstance(moves, list):
        for move in moves:
            if not isinstance(move, dict):
                continue
            status = move.get('status')
            if status and status != 'disponible':
                move.setdefault('suggested_status', status)
            move['status'] = 'disponible'
            move['status_note'] = 'Propuesta de IA; ejecución sin confirmar por la persona.'
            if move.get('evidence_generated'):
                move['suggested_evidence'] = move.pop('evidence_generated')
    details = result.get('maturity_details')
    if isinstance(details, dict):
        for key in ('movimientos_iniciados', 'movimientos_completados'):
            details[key] = 0
    return result
