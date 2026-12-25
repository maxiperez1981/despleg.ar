"""Mapa de actores y relaciones y nombres de planos."""
from desplegar.config import CONNECTION_TYPES, INTERPRETIVE_LAYERS, NODE_TYPES, STATES
from desplegar.context_integrity import claim_category, revise_element
from desplegar.reviews import active_reviews
from desplegar.utils import choice, nid, now, pretty_text, repair_text, safe_float
import re


RELATION_FAMILIES = {
    "asiste_actualmente_a": ("hecho relacional", "Relación actual afirmada por el relato o por un dato registrado."),
    "considera_como_alternativa": ("alternativa", "Opción abierta que todavía requiere comparación y verificación."),
    "esta_cerca_de": ("condición logística", "Dato de cercanía/distancia que puede cambiar costos, tiempos o bienestar."),
    "recomienda": ("referencia", "Referencia aportada por otra persona; conviene contrastar experiencia concreta."),
    "depende_de": ("dependencia", "Un elemento condiciona el margen de acción de otro."),
    "necesita": ("condición", "Condición necesaria o información faltante para avanzar."),
    "limita": ("tensión", "Relación que reduce margen, aumenta costo o pide cuidado."),
    "contradice": ("tensión", "Relación que conserva desacuerdo o incompatibilidad."),
    "favorece": ("apoyo", "Relación que puede facilitar una evolución favorable."),
    "habilita": ("apoyo", "Relación que abre una posibilidad si se confirma."),
    "investiga": ("investigación", "Relación formulada como camino para buscar información."),
    "valida": ("validación", "Relación que podría confirmar una afirmación."),
    "consulta_material": ("material de contexto", "Material disponible que informa la situación, sin ser todavía evidencia externa."),
    "cuenta_con": ("recurso disponible", "Recurso o dato que la persona dice tener disponible."),
    "puede_solicitar_reunion": ("vínculo institucional activable", "Relación que puede activarse con una reunión o consulta formal."),
    "aporta_referencia": ("referencia", "Actor o grupo que aporta referencias; conviene contrastar experiencia concreta."),
    "expresa_deseo": ("declaración de la persona", "Deseo o preferencia expresada por un actor de la situación."),
    "gestiona_decision": ("rol de decisión", "Actor que organiza, cuida o gestiona el proceso de decisión."),
    "atraviesa_plano": ("cruce actor-plano", "El actor no pertenece a ese plano: lo atraviesa desde su rol en la situación."),
    "podria_vincularse_con": ("vínculo por verificar", "Relación débil: no debe tratarse como dato confirmado."),
}


def normalize_layers(item):
    raw = item.get("layers") or item.get("capas") or item.get("layer") or item.get("capa") or []
    if isinstance(raw, str):
        raw = [raw]
    cleaned = []
    aliases = {
        "economía": "economica", "economica": "economica", "financiera": "economica", "dinero": "economica",
        "educacion": "educativa", "educación": "educativa", "educativa": "educativa", "escuela": "educativa", "escolar": "educativa",
        "trabajo": "laboral", "laboral": "laboral", "comercial": "laboral",
        "poder": "poder", "jerarquia": "poder", "autoridad": "poder",
        "machismo": "genero_machismo", "genero": "genero_machismo", "género": "genero_machismo",
        "vinculo": "vincular", "vínculo": "vincular", "relacional": "vincular", "familiar": "vincular",
        "emocion": "emocional", "emoción": "emocional", "emocional": "emocional", "ansiedad": "emocional",
        "legal": "legal", "contrato": "legal", "patrimonial": "legal", "propiedad": "legal", "escritura": "legal", "herencia": "legal", "sucesion": "legal", "sucesión": "legal", "terreno": "legal", "ph": "legal", "subdivision": "legal", "subdivisión": "legal",
        "tiempo": "temporal_maduracion", "maduracion": "temporal_maduracion", "maduración": "temporal_maduracion",
        "operativa": "operativa", "operacion": "operativa", "operación": "operativa",
        "simbolica": "simbolica", "simbólica": "simbolica", "reputacion": "simbolica", "reputación": "simbolica",
    }
    for x in raw:
        key = str(x).strip().lower().replace(" ", "_").replace("/", "_")
        key = aliases.get(key, key)
        if key in INTERPRETIVE_LAYERS and key not in cleaned:
            cleaned.append(key)
    if cleaned:
        return cleaned[:3]
    text = f"{item.get('label','')} {item.get('description','')} {item.get('node_type','')}".lower()
    inferred = []
    for layer, words in {
        "economica": ["alquiler", "ventas", "pago", "dinero", "caja", "precio", "cuota", "costo"],
        "educativa": ["escuela", "colegio", "docente", "directivo", "vacante", "admision", "admisión", "pedagogica", "pedagógica", "grupo", "ciclo lectivo"],
        "laboral": ["local", "trabajo", "cliente", "socio", "negocio", "servicio"],
        "poder": ["dueña", "propietaria", "autoridad", "negociar", "depende"],
        "emocional": ["ansiedad", "miedo", "desesperado", "impulsiva"],
        "vincular": ["familia", "socio", "propietaria", "clientes"],
        "legal": ["terreno", "casa de los padres", "casa familiar", "propiedad", "escritura", "subdivision", "subdivisión", "ph", "herencia", "herederos", "sucesion", "sucesión", "permiso de obra", "inmueble", "titularidad", "servicios independientes"],
        "temporal_maduracion": ["esperar", "mes", "rápido", "rapido", "madurar", "cierre"],
    }.items():
        if any(w in text for w in words):
            inferred.append(layer)
    return inferred[:3] or ["temporal_maduracion"]


def node_relevance(item):
    node_type = item.get("node_type") or item.get("type") or "ambiguo"
    state = item.get("state") or item.get("stability") or "emergente"
    confidence = safe_float(item.get("confidence"), 0.45)
    base = confidence
    if node_type in {"persona", "institucion", "organizacion", "lugar", "herramienta", "regla", "documento", "recurso_concreto", "acontecimiento"}:
        base += 0.22
    if state in {"potencialmente_relevante", "en_transformacion", "bloqueado"}:
        base += 0.18
    if node_type in {"ambiguo"}:
        base -= 0.2
    return max(0.05, min(1.0, base))


def looks_like_junk_label(label):
    label = (label or "").strip()
    if len(label) < 3:
        return True
    if re.fullmatch(r"[a-f0-9]{8,12}", label.lower()):
        return True
    if re.fullmatch(r"[0-9a-f]{4,}[-_][0-9a-f]{4,}", label.lower()):
        return True
    if label.lower() in {"nodo", "node", "none", "null", "sin titulo"}:
        return True
    return False


def node_by_label(s, label):
    key = (label or "").strip().lower()
    return next((n for n in s.get("nodes", []) if n.get("label","").strip().lower() == key), None)


def node_by_id(s, node_id):
    return next((n for n in s.get("nodes", []) if n.get("id") == node_id), None)


def connection_by_id(s, connection_id):
    return next((c for c in s.get("connections", []) if c.get("id") == connection_id), None)


def relation_family(relation_type):
    return RELATION_FAMILIES.get(relation_type or "", ("relación contextual", "Relación de lectura que requiere procedencia y revisión."))


def inferred_relation_type(raw_relation, description):
    text = f"{raw_relation or ''} {description or ''}".lower()
    if "asiste" in text or "actualmente" in text:
        return "asiste_actualmente_a"
    if "alternativa" in text or "considera" in text or "evalúa la opción" in text or "evalua la opcion" in text:
        return "considera_como_alternativa"
    if "cerca" in text or "cercana" in text or "cercano" in text:
        return "esta_cerca_de"
    if "recomienda" in text or "recomendad" in text:
        return "recomienda"
    if "referencia" in text or "comentarios de conocidos" in text or "otros padres" in text:
        return "aporta_referencia"
    if "folleto" in text or "página" in text or "pagina" in text or "informe escolar" in text or "informes escolares" in text or "material informativo" in text:
        return "consulta_material"
    if "reunión" in text or "reunion" in text or "directivos" in text or "docentes" in text:
        return "puede_solicitar_reunion"
    if "deseo" in text or "quiere cambiar" in text or "expresó" in text or "expreso" in text:
        return "expresa_deseo"
    return raw_relation


def normalize_existing_nodes(s):
    changed = False
    for n in s.get("nodes", []):
        node_type = n.get("node_type")
        is_transversal = node_type in {"persona", "institucion", "organizacion"}
        if is_transversal and not n.get("is_transversal"):
            n["is_transversal"] = True
            n["primary_layer"] = "transversal"
            changed = True
        elif not n.get("primary_layer"):
            layers = n.get("layers") or []
            n["primary_layer"] = layers[0] if layers else "temporal_maduracion"
            changed = True
    return changed


def normalize_existing_connections(s):
    changed = False
    for c in s.get("connections", []):
        old = c.get("relation_type")
        inferred = inferred_relation_type(old, c.get("description"))
        if inferred and inferred in CONNECTION_TYPES and old != inferred and old == "podria_vincularse_con":
            c["relation_type"] = inferred
            c["updated_at"] = now()
            c.setdefault("trace_reason", "Relación genérica normalizada por el texto descriptivo.")
            changed = True
        c.setdefault("epistemic_category", relation_epistemic_category(c))
        c.setdefault("relation_origin", "relato/contexto")
    return changed


def relation_epistemic_category(c):
    """Fallback heuristico: se usa solo si la IA no devolvio epistemic_category
    explicito en la conexion (ver prompts en process_entry/generate_more_layers,
    que ahora piden esa clasificacion directamente al modelo)."""
    return claim_category(c)


def relation_trace(c):
    source_ids = c.get("source_entry_ids") or []
    if source_ids:
        origin = "relato/entrada: " + ", ".join(source_ids)
    else:
        origin = c.get("relation_origin") or "lectura de IA o edición manual"
    family, why = relation_family(c.get("relation_type"))
    return {
        "family": family,
        "why": c.get("trace_reason") or why,
        "origin": origin,
        "category": relation_epistemic_category(c),
        "confidence": round(safe_float(c.get("confidence"), 0), 2),
        "state": c.get("state") or "incierto",
    }


def memory_summary(ctx):
    conns = ctx.get("connections") or []
    claims = ctx.get("claims") or []

    def confidence(conn):
        try:
            return float((conn.get("trace") or {}).get("confidence", 0))
        except (TypeError, ValueError):
            return 0

    established = [
        c for c in conns
        if (c.get("trace") or {}).get("category") in {"declaracion_persona", "dato_documentado", "evidencia_externa", "evidence"}
        and confidence(c) >= 0.72
    ][:6]
    if not established:
        established = sorted(conns, key=confidence, reverse=True)[:6]

    to_verify = [
        c for c in conns
        if (c.get("trace") or {}).get("category") in {"inferencia_ia", "pregunta_abierta", "supuesto"}
        or confidence(c) < 0.72
    ][:6]

    open_claims = [
        claim for claim in claims
        if (claim.get("category") or "").lower() in {
            "inferencia_ia",
            "supuesto",
            "pregunta_abierta",
            "desconocido",
            "desconocido o pregunta abierta",
        }
    ][:6]

    entries = ctx.get("entries") or []
    latest_entry = ""
    if entries:
        last = entries[-1]
        latest_entry = last.get("text") if isinstance(last, dict) else str(last)

    return {
        "latest_entry": pretty_text(latest_entry[:420]) if latest_entry else "",
        "established": established,
        "to_verify": to_verify,
        "open_claims": open_claims,
        "crossings": (ctx.get("actor_plane_crossings") or [])[:8],
        "next_move": (ctx.get("interface_summary") or {}).get("next_move", ""),
    }


def interface_summary(ctx):
    claims = ctx.get("claims") or []
    conns = ctx.get("connections") or []
    open_claims = [c for c in claims if (c.get("category") or "").lower() in {"inferencia_ia", "supuesto", "pregunta_abierta", "desconocido", "desconocido o pregunta abierta"}]
    weak_relations = [c for c in conns if c.get("trace", {}).get("category") in {"inferencia_ia", "pregunta_abierta"} or c.get("trace", {}).get("confidence", 0) < 0.68]
    next_move = None
    for move in ctx.get("movements") or []:
        if isinstance(move, dict):
            next_move = move.get("label") or move.get("description")
        else:
            next_move = str(move)
        if next_move:
            break
    if not next_move:
        questions = ctx.get("research_questions") or []
        first_question = questions[0] if questions else "Registrar un dato nuevo o una conversación concreta."
        next_move = first_question.get("label") if isinstance(first_question, dict) else str(first_question)
    return {
        "open_inferences": len(open_claims),
        "weak_relations": len(weak_relations),
        "verified_items": len([c for c in claims if (c.get("category") or "").lower() in {"dato_documentado", "evidencia_externa", "evidence"}]),
        "next_move": next_move,
    }


def add_node(s, item, entry_id=None):
    if not isinstance(item, dict):
        return None
    label = str(item.get("label") or item.get("text") or "")[:80].strip()
    if looks_like_junk_label(label):
        return None
    description = str(item.get("description") or item.get("text") or "").strip()
    if item.get("node_type") == "ambiguo" and looks_like_junk_label(description):
        return None
    existing = node_by_label(s, label)
    if existing:
        updates = {}
        if description:
            updates['description'] = description[:700]
        if item.get('state') in STATES:
            updates['state'] = item['state']
        if item.get('epistemic_category') or item.get('category'):
            updates['epistemic_category'] = claim_category(item)
            updates['trace_reason'] = item.get('trace_reason') or item.get('evidence_source') or ''
        elif description and description[:700] != existing.get('description'):
            updates['epistemic_category'] = 'inferencia_ia'
            updates['trace_reason'] = ''
        return revise_element(existing, updates, entry_id, now(), [r['id'] for r in active_reviews(s)])
    relevance = node_relevance(item)
    layers = normalize_layers(item)
    node_type = choice(item.get("node_type") or item.get("type"), NODE_TYPES, "ambiguo")
    is_transversal = node_type in {"persona", "institucion", "organizacion"}
    n = {"id": nid(10), "situation_id": s["id"], "label": label, "node_type": node_type, "layers": layers, "primary_layer": "transversal" if is_transversal else layers[0], "is_transversal": is_transversal, "description": description[:700], "state": choice(item.get("state") or item.get("stability"), STATES, "emergente"), "confidence": safe_float(item.get("confidence"), 0.45), "relevance": relevance, "visible": relevance >= 0.48, "created_at": now(), "updated_at": now(), "source_entry_ids": [entry_id] if entry_id else []}
    n["epistemic_category"] = claim_category(item)
    n["trace_reason"] = item.get("trace_reason") or item.get("evidence_source") or ""
    s.setdefault("nodes", []).append(n)
    return n


def add_connection(s, item, entry_id=None):
    if not isinstance(item, dict):
        return None
    src = item.get("source_node_id") or (node_by_label(s, item.get("source_label")) or {}).get("id")
    dst = item.get("target_node_id") or (node_by_label(s, item.get("target_label")) or {}).get("id")
    ids = {n["id"] for n in s.get("nodes", [])}
    if not src or not dst or src == dst or src not in ids or dst not in ids:
        return None
    raw_relation = item.get("relation_type")
    description = str(item.get("description") or "").strip()
    relation_text = f"{raw_relation or ''} {description}".lower()
    inferred_relation = inferred_relation_type(raw_relation, description)
    rt = choice(inferred_relation, CONNECTION_TYPES, "podria_vincularse_con")
    if len(description) < 18:
        return None
    existing = next((c for c in s.get("connections", []) if c["source_node_id"] == src and c["target_node_id"] == dst and c["relation_type"] == rt), None)
    if existing:
        updates = {'description': description[:500], 'epistemic_category': claim_category(item),
                   'trace_reason': item.get('trace_reason') or item.get('why') or item.get('evidence_source') or ''}
        if item.get('state') in STATES:
            updates['state'] = item['state']
        if item.get('confidence') is not None:
            updates['confidence'] = safe_float(item['confidence'], 0.4)
        return revise_element(existing, updates, entry_id, now(), [r['id'] for r in active_reviews(s)])
    confidence = safe_float(item.get("confidence"), 0.4)
    state = choice(item.get("state"), STATES, "emergente")
    c = {
        "id": nid(10),
        "situation_id": s["id"],
        "source_node_id": src,
        "target_node_id": dst,
        "relation_type": rt,
        "description": description[:500],
        "state": state,
        "confidence": confidence,
        "epistemic_category": claim_category(item),
        "relation_origin": item.get("relation_origin") or item.get("source") or ("relato del usuario" if entry_id else "lectura de IA o edición manual"),
        "trace_reason": item.get("trace_reason") or item.get("why") or item.get("evidence_source") or "",
        "created_at": now(),
        "updated_at": now(),
        "source_entry_ids": [entry_id] if entry_id else [],
    }
    s.setdefault("connections", []).append(c)
    return c


def slugify_plane(value):
    value = repair_text(value or "").lower()
    value = re.sub(r"[^a-z0-9áéíóúñü]+", "_", value, flags=re.I).strip("_")
    replacements = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ñ": "n", "ü": "u"}
    for a, b in replacements.items():
        value = value.replace(a, b)
    return value[:42] or nid(8)


def situation_text_for_plane_suggestions(s):
    parts = [s.get("title") or ""]
    for entry in s.get("entries", []):
        parts.append(entry.get("raw_text") or "")
        parts.append(entry.get("change_summary") or "")
    for node in s.get("nodes", []):
        parts.append(node.get("label") or "")
        parts.append(node.get("description") or "")
    return repair_text(" ".join(parts)).lower()


def grounded_situation_text(s, current_entry=None):
    parts = []
    for entry in s.get("entries", []):
        if not isinstance(entry, dict):
            continue
        if entry.get("entry_type") in {"generacion_capas", "paso_aprovechamiento", "revision_humana"}:
            continue
        parts.append(entry.get("raw_text") or "")
    if current_entry and current_entry not in s.get("entries", []):
        parts.append(current_entry.get("raw_text") or "")
    return repair_text(" ".join(parts)).lower()


def contains_grounded_keyword(text, keyword):
    pattern = r"(?<!\w)" + re.escape(str(keyword).lower()) + r"(?!\w)"
    return bool(re.search(pattern, text))
