"""Deterministic comparisons of saved analysis states; no additional AI calls."""
import re
import unicodedata


def text(value):
    if isinstance(value, dict):
        value = next((value[k] for k in ('question', 'label', 'text', 'description') if value.get(k)), '')
    return str(value or '').strip()


def integration(state):
    items = state.get('layer_integrations') or []
    if items:
        return items[-1].get('result') or {}
    cycles = state.get('lens_cycles') or []
    return (cycles[-1].get('integration') or {}) if cycles else {}


def questions(state):
    result = integration(state)
    values = result.get('research_questions') or state.get('suggested_questions') or []
    if not values and result.get('next_question'):
        values = [result['next_question']]
    unique = {}
    for value in values:
        label = text(value)
        key = re.sub(r'[^\w]+', ' ', unicodedata.normalize('NFKC', label).casefold()).strip()
        if key:
            unique.setdefault(key, label)
    return unique


def elements(state, kind):
    labels = {n.get('id'): text(n.get('label')) for n in state.get('nodes', [])}
    result = {}
    fields = ('label', 'node_type', 'description', 'content', 'state') if kind == 'nodes' else (
        'source_node_id', 'target_node_id', 'relation_type', 'description', 'state', 'epistemic_category', 'trace_reason')
    for item in state.get(kind, []):
        key = item.get('id')
        if not key:
            continue
        label = text(item.get('label')) if kind == 'nodes' else '{} → {}'.format(
            labels.get(item.get('source_node_id')) or item.get('source_label') or 'Origen sin nombre',
            labels.get(item.get('target_node_id')) or item.get('target_label') or 'Destino sin nombre')
        values = {field: text(item.get(field)) for field in fields}
        result[key] = {'label': label or 'Elemento sin nombre', 'values': values}
    return result


FIELD_LABELS = {'label': 'Nombre', 'node_type': 'Tipo', 'description': 'Descripción',
                'content': 'Contenido', 'state': 'Estado', 'source_node_id': 'Origen (ID)',
                'target_node_id': 'Destino (ID)', 'relation_type': 'Relación',
                'epistemic_category': 'Tipo de afirmación', 'trace_reason': 'Fundamento'}


def compare_states(before, after):
    added, changed, removed = [], [], []
    for kind, category in (('nodes', 'Actor o elemento'), ('connections', 'Relación')):
        old, new = elements(before, kind), elements(after, kind)
        for key, item in new.items():
            display = {'category': category, 'label': item['label']}
            if key not in old:
                added.append(dict(display, description=item['values'].get('description') or item['values'].get('content') or ''))
            else:
                differences = [{'field': FIELD_LABELS[field], 'before': old[key]['values'][field], 'after': value}
                               for field, value in item['values'].items() if value != old[key]['values'][field]]
                if differences:
                    changed.append(dict(display, fields=differences))
        removed.extend({'category': category, 'label': item['label']} for key, item in old.items() if key not in new)
    old_questions, new_questions = questions(before), questions(after)
    old_summary, new_summary = text(integration(before).get('observation')), text(integration(after).get('observation'))
    return {'added': added, 'changed': changed, 'removed': removed,
            'summary_before': old_summary, 'summary_after': new_summary,
            'summary_changed': old_summary != new_summary,
            'pending': [{'text': value, 'continued': key in old_questions} for key, value in new_questions.items()],
            'questions_absent': [value for key, value in old_questions.items() if key not in new_questions],
            'has_previous': bool(old_summary or before.get('nodes') or before.get('connections') or before.get('snapshots') or old_questions)}


def record_entry_comparison(before, after, entry, created_at):
    rid = after.get('active_reading_id')
    if not rid or rid != before.get('active_reading_id') or entry.get('entry_type') == 'conversacion' or entry.get('processing_status') == 'conversacion':
        return
    reading = next((r for r in after.get('analysis_readings', []) if r.get('id') == rid), None)
    if reading is None:
        return
    event = compare_states(before, after)
    event.update(entry_id=entry.get('id'), source_text=entry.get('raw_text', ''),
                 reading_id=rid, created_at=created_at, schema_version=1)
    runs = after.get('ai_lens_runs', [])[len(before.get('ai_lens_runs', [])):]
    event['fallback_used'] = any(run.get('fallback_used') for run in runs)
    reading.setdefault('entry_comparisons', []).append(event)
