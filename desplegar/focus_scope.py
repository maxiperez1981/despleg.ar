"""Amplitud de enfoque con criterios con huella, a nivel de la situación.

La persona decide qué amplitud de enfoque merece el problema, con qué criterios
y por qué. Los criterios se sostienen de un caso a otro y solo se cambian de
manera explícita, con fecha y razón. La herramienta no puntúa ni pondera los
criterios. Desde la versión 0.3.5, una lectura aparte («Según tus criterios»)
le pasa a una IA los criterios con sus notas para que ordene lo que ya dice el
contexto sobre cada uno y qué falta saber, sin ponderarlos ni decidir. La
extracción del mapa y los recorridos de planos siguen sin recibir los criterios.
"""
import re
import unicodedata

AMPLITUDES = {'estrecho': 'Enfoque estrecho', 'amplio': 'Enfoque amplio'}
BASE_CRITERIA = [
    ('tiempo', 'Cuánto tiempo hay para decidir'),
    ('costo_error', 'Cuánto cuesta equivocarse'),
    ('reversibilidad', 'Cuánto pueden revertirse la decisión y sus consecuencias'),
    ('quien_paga', 'Quién paga el error'),
]
EXTRA_CRITERIA = [
    ('lo_que_queda_afuera', 'Cuánto se sabe de lo que queda afuera'),
    ('repeticion', 'Si la decisión se repite o es única'),
    ('voz_afectados', 'Si quienes cargan con las consecuencias tuvieron voz'),
]
KNOWN_CRITERIA = dict(BASE_CRITERIA + EXTRA_CRITERIA)
CUSTOM_PREFIX = 'propio:'
MAX_CRITERIA = 10


def _key(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', value or '').casefold()).strip()


def custom_criterion_key(label):
    return CUSTOM_PREFIX + _key(label)


def focus_records(s):
    return [r for r in s.get('focus_scope_records', []) if isinstance(r, dict)]


def active_focus_scope(s):
    return next((r for r in reversed(focus_records(s)) if not r.get('superseded_by')), None)


def criteria_keys(criteria):
    return sorted(c['key'] for c in criteria or [])


def standing_criteria(situations, exclude_id=None):
    """Los criterios vigentes: los del registro activo más reciente de otro caso."""
    latest = None
    for item in situations or []:
        if not isinstance(item, dict) or item.get('id') == exclude_id:
            continue
        record = active_focus_scope(item)
        if record and (latest is None or record.get('created_at', '') > latest[0].get('created_at', '')):
            latest = (record, item)
    if latest is None:
        return None
    record, item = latest
    return {
        'criteria': [{'key': c['key'], 'label': c['label']} for c in record.get('criteria', [])],
        'criteria_reason': record.get('criteria_reason', ''),
        'situation_id': item.get('id'),
        'situation_title': item.get('title') or 'Otra situación',
        'created_at': record.get('created_at', ''),
    }


def clean_criteria(selected, notes=None, custom=None):
    """selected: claves de criterios conocidos; notes: {clave: nota}; custom: [(etiqueta, nota)]."""
    notes = notes or {}
    criteria, seen = [], set()
    for key in selected or []:
        if key in KNOWN_CRITERIA and key not in seen:
            seen.add(key)
            criteria.append({'key': key, 'label': KNOWN_CRITERIA[key], 'note': (notes.get(key) or '').strip()})
    for label, note in custom or []:
        label = (label or '').strip()
        if not label:
            continue
        key = custom_criterion_key(label)
        if key not in seen:
            seen.add(key)
            criteria.append({'key': key, 'label': label, 'note': (note or '').strip()})
    return criteria


def save_focus_scope(s, amplitude, criteria, criteria_reason, left_out, change_reason, record_id, created_at,
                     standing=None, replaces_id=None):
    criteria_reason, left_out, change_reason = criteria_reason.strip(), left_out.strip(), change_reason.strip()
    if amplitude not in AMPLITUDES:
        raise ValueError('Elegí si el problema merece un enfoque estrecho o uno amplio.')
    if not criteria:
        raise ValueError('Elegí al menos un criterio para decidir la amplitud de enfoque.')
    if len(criteria) > MAX_CRITERIA or any(len(c['label']) > 120 or len(c['note']) > 400 for c in criteria):
        raise ValueError('Usá hasta 10 criterios, con nombres de hasta 120 caracteres y notas de hasta 400.')
    if len(criteria_reason) > 1000 or len(left_out) > 600 or len(change_reason) > 600:
        raise ValueError('El porqué admite hasta 1000 caracteres; lo que queda afuera y la razón del cambio, hasta 600.')
    if not criteria_reason:
        raise ValueError('Escribí por qué elegiste estos criterios y no otros.')
    if amplitude == 'estrecho' and not left_out:
        raise ValueError('Con un enfoque estrecho, anotá aunque sea en una línea qué queda afuera.')
    previous = active_focus_scope(s)
    if replaces_id and (not previous or previous.get('id') != replaces_id):
        raise ValueError('La amplitud de enfoque cambió. Recargá la página antes de editarla.')
    if previous and (previous['amplitude'], previous['criteria'], previous['criteria_reason'], previous.get('left_out', '')) == (amplitude, criteria, criteria_reason, left_out):
        return previous, False
    if previous and not replaces_id:
        raise ValueError('Esta situación ya tiene una amplitud de enfoque. Revisala desde su registro para dejar la razón del cambio.')
    deviates = bool(standing) and criteria_keys(criteria) != criteria_keys(standing.get('criteria'))
    if previous and not change_reason:
        raise ValueError('Anotá la razón del cambio: los criterios y la amplitud se revisan de manera explícita, con fecha y razón.')
    if not previous and deviates and not change_reason:
        raise ValueError('Cambiaste los criterios que venías usando: escribí qué tiene este caso que los parecidos no tienen.')
    record = {
        'id': record_id, 'created_at': created_at, 'amplitude': amplitude, 'criteria': criteria,
        'criteria_reason': criteria_reason, 'left_out': left_out, 'change_reason': change_reason,
        'supersedes': previous['id'] if previous else None,
        'standing_from': standing.get('situation_id') if standing else None,
        'deviates_from_standing': deviates,
    }
    if previous:
        previous['superseded_by'] = record_id
    s.setdefault('focus_scope_records', []).append(record)
    return record, True


CRITERIA_READING_NOTE = ('Lo redactó una IA a partir de tus criterios: ordena lo que dice el contexto sobre cada uno '
                         'y qué falta saber. No los pondera ni decide; revisalo frente a los hechos.')
MAX_CRITERIA_READINGS = 10


def _clip(value, limit=400):
    text = re.sub(r'\s+', ' ', str(value or '')).strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def criteria_reading_system():
    return ('Ordenás lo que ya se sabe de una situación según los criterios que eligió la persona para decidir '
            'cuánto abrir el enfoque. Los criterios y sus notas son declaración de la persona: no los puntúes, '
            'no los ponderes, no decidas ni recomiendes una opción. La persona ya escribió sus notas y las ve: '
            'no las repitas ni las parafrasees. Para cada criterio, buscá en el relato y en el mapa los hechos '
            'que lo afectan (personas, plazos, cantidades, cambios previstos, recursos, condiciones) y decí qué '
            'aportan, aunque la persona no los haya vinculado con ese criterio. Si fuera de la nota el relato no '
            'agrega nada sobre un criterio, decilo así. Después decí qué falta saber para evaluarlo y qué deja '
            'afuera este ordenamiento. No inventes hechos ni actores. Devolvé solo JSON válido.')


def criteria_reading_user(record, relato, mapa):
    lines = ['Criterios que eligió la persona, en este orden:']
    for i, c in enumerate(record.get('criteria', []), 1):
        lines.append(f"{i}. {c['label']}" + (f" (nota de la persona: {c['note']})" if c.get('note') else ''))
    lines.append(f"Enfoque que decidió: {AMPLITUDES.get(record.get('amplitude'), '')}.")
    lines.append(f"Por qué eligió estos criterios: {record.get('criteria_reason', '')}")
    if record.get('left_out'):
        lines.append(f"Lo que decidió dejar afuera: {record['left_out']}")
    lines += ['', 'Relato y aportes de la persona:', relato, '', 'Mapa actual:', mapa, '',
              'JSON: {"criterios": [{"criterio": "<nombre exacto del criterio>", "lo_que_dice": "<hechos del '
              'relato o del mapa que afectan a este criterio, sin repetir la nota>", "lo_que_falta": "..."}], '
              '"queda_afuera": "..."}. Usá exactamente los nombres de los criterios y el mismo orden. Frases '
              'breves: hasta 300 caracteres por campo.']
    return '\n'.join(lines)


def normalize_criteria_reading(result, record):
    incoming = result.get('criterios') if isinstance(result, dict) else None
    incoming = [i for i in incoming if isinstance(i, dict)] if isinstance(incoming, list) else []
    by_label = {_key(str(i.get('criterio') or '')): i for i in incoming}
    items = []
    for index, c in enumerate(record.get('criteria', [])):
        found = by_label.get(_key(c['label']))
        if found is None and index < len(incoming) and _key(str(incoming[index].get('criterio') or '')) not in {_key(x['label']) for x in record.get('criteria', [])}:
            found = incoming[index]
        found = found or {}
        items.append({'key': c['key'], 'label': c['label'], 'dice': _clip(found.get('lo_que_dice')), 'falta': _clip(found.get('lo_que_falta'))})
    queda_afuera = _clip(result.get('queda_afuera') if isinstance(result, dict) else '', 500)
    return items, queda_afuera


def add_criteria_reading(s, record, result, reading_id, entry_ids, created_at, reading_uid):
    items, queda_afuera = normalize_criteria_reading(result, record)
    engine_ok = bool(result.get('_engine_ok')) if isinstance(result, dict) else False
    item = {
        'id': reading_uid, 'created_at': created_at, 'record_id': record['id'], 'reading_id': reading_id,
        'entry_ids': list(entry_ids), 'items': items, 'queda_afuera': queda_afuera,
        'ok': engine_ok and any(i['dice'] or i['falta'] for i in items),
        'provider': result.get('_engine_used') if isinstance(result, dict) else None,
        'error': result.get('_engine_error') if isinstance(result, dict) else 'sin respuesta',
    }
    readings = s.setdefault('focus_criteria_readings', [])
    readings.append(item)
    del readings[:-MAX_CRITERIA_READINGS]
    return item


SYSTEM_ENTRY_TYPES = frozenset({'conversacion', 'generacion_capas', 'revision_humana', 'paso_aprovechamiento'})


def story_entries(s):
    """Lo que contó la persona (relato y aportes), sin diálogo ni pasos que genera el sistema."""
    return [e for e in s.get('entries', []) if isinstance(e, dict) and e.get('entry_type') not in SYSTEM_ENTRY_TYPES
            and e.get('processing_status') != 'conversacion' and (e.get('raw_text') or '').strip()]


def story_entry_ids(s):
    return [e.get('id') for e in story_entries(s)]


def processed_entry_ids(s):
    return [e.get('id') for e in s.get('entries', [])
            if e.get('processing_status') == 'procesada' and e.get('entry_type') != 'conversacion']


def criteria_reading_state(s):
    """La última lectura según criterios de la lectura activa y, si quedó vieja, por qué."""
    record = active_focus_scope(s)
    reading_id = s.get('active_reading_id')
    latest = next((r for r in reversed(s.get('focus_criteria_readings', []))
                   if isinstance(r, dict) and r.get('reading_id') == reading_id), None)
    stale = ''
    included = set(latest.get('entry_ids') or []) if latest else set()
    new_entries = [e for e in story_entries(s) if e.get('id') not in included]
    if latest and record and latest.get('record_id') != record.get('id'):
        stale = 'Cambiaste la amplitud o los criterios después de esta lectura.'
    elif latest and any(e.get('processing_status') in {'pendiente', 'procesando', 'error'} for e in new_entries):
        stale = 'Hay aportes nuevos que esta lectura todavía no tomó; se actualiza al procesarlos.'
    elif latest and new_entries:
        stale = 'Hubo aportes nuevos después de esta lectura.'
    return {'reading': latest, 'stale': stale}


def focus_payload(s):
    """Versión exportable: la decisión vigente de la persona, su huella y la lectura según criterios."""
    record = active_focus_scope(s)
    if not record:
        return None
    payload = {
        'amplitud': AMPLITUDES[record['amplitude']],
        'decidida_el': record.get('created_at', '')[:10],
        'criterios': [{'criterio': c['label'], 'nota': c['note']} for c in record.get('criteria', [])],
        'por_que_estos_criterios': record.get('criteria_reason', ''),
        'que_queda_afuera': record.get('left_out', ''),
        'razon_del_ultimo_cambio': record.get('change_reason', ''),
        'cambia_criterios_vigentes': record.get('deviates_from_standing', False),
        'versiones_registradas': len(focus_records(s)),
        'nota': 'Declaración de la persona. despleg.ar no puntúa ni pondera estos criterios.',
    }
    state = criteria_reading_state(s)
    reading = state['reading']
    if reading and reading.get('ok'):
        payload['segun_tus_criterios'] = {
            'fecha': reading.get('created_at', '')[:10],
            'criterios': [{'criterio': i['label'], 'lo_que_dice_el_contexto': i['dice'], 'lo_que_falta_saber': i['falta']} for i in reading.get('items', [])],
            'lo_que_deja_afuera': reading.get('queda_afuera', ''),
            'desactualizada': state['stale'],
            'nota': CRITERIA_READING_NOTE,
        }
    return payload


def focus_markdown_lines(s):
    payload = focus_payload(s)
    if not payload:
        return []
    lines = ['## Amplitud de enfoque', f"{payload['amplitud']}. Lo decidió la persona el {payload['decidida_el']}.", '### Criterios']
    for item in payload['criterios']:
        lines.append(f"- {item['criterio']}" + (f": {item['nota']}" if item['nota'] else ''))
    lines.append(f"Por qué estos criterios: {payload['por_que_estos_criterios']}")
    if payload['que_queda_afuera']:
        lines.append(f"Qué queda afuera: {payload['que_queda_afuera']}")
    if payload['razon_del_ultimo_cambio']:
        lines.append(f"Razón del último cambio: {payload['razon_del_ultimo_cambio']}")
    lines += [payload['nota'], '']
    segun = payload.get('segun_tus_criterios')
    if segun:
        lines += ['### Según tus criterios (lectura de IA)', segun['nota'] + (f" {segun['desactualizada']}" if segun['desactualizada'] else '')]
        for item in segun['criterios']:
            dice = (item['lo_que_dice_el_contexto'] or 'nada todavía').rstrip('. ')
            lines.append(f"- {item['criterio']}. Lo que dice el contexto: {dice}. Lo que falta saber: {item['lo_que_falta_saber'] or '—'}")
        if segun['lo_que_deja_afuera']:
            lines.append(f"Lo que este ordenamiento deja afuera: {segun['lo_que_deja_afuera']}")
        lines.append('')
    return lines
