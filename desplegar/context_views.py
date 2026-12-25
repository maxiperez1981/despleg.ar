"""Vistas derivadas del contexto: resumen, afirmaciones, desarrollo y hallazgos."""
from .graph_model import relation_trace
from desplegar.config import PROVIDER_LABELS
from desplegar.context_integrity import claim_category, proposed_movements
from desplegar.utils import pretty_text, repair_text, safe_float
import json
import re


LAYER_ALIASES = {
    "educativo": "educativa", "educativo/institucional": "educativa", "educativa/institucional": "educativa",
    "económica": "economica", "económico/financiero": "economica", "economico/financiero": "economica",
    "laboral/productivo": "laboral", "bienestar/cuerpo": "bienestar", "contrato/reglas": "contrato",
    "patrimonial/legal": "legal", "temporal/maduración": "maduracion", "temporal/maduracion": "maduracion",
    "género/poder": "genero_machismo", "genero/poder": "genero_machismo",
    "operativo/material": "operativa", "simbólica": "simbolica", "tecnológica": "tecnologica",
    "maduracion": "maduracion",
    "maduración": "maduracion",
    "temporal_maduracion": "maduracion",
    "tecnica": "tecnologica",
    "técnica": "tecnologica",
    "tecnologia": "tecnologica",
    "tecnología": "tecnologica",
    "inteligencia_artificial": "inteligencia_artificial",
    "economico": "economica",
    "económico": "economica",
    "simbolico": "simbolica",
    "simbólico": "simbolica",
}


def summarize(s):
    nodes = s.get("nodes", [])[-25:]
    conns = s.get("connections", [])[-25:]
    by = {n["id"]: n for n in s.get("nodes", [])}
    ns = "\n".join(f"- {n['id']} {n['label']} ({n['node_type']}, {n['state']}): {n['description'][:150]}" for n in nodes) or "(sin nodos)"
    cs = "\n".join(f"- {c['id']} {by.get(c['source_node_id'],{}).get('label','?')} {c['relation_type']} {by.get(c['target_node_id'],{}).get('label','?')}: {c.get('description','')[:130]}" for c in conns) or "(sin conexiones)"
    return f"Nodos:\n{ns}\nConexiones:\n{cs}"


def node_label_map(s):
    return {n.get("id"): n.get("label", "?") for n in s.get("nodes", [])}


def context_claims(s):
    insights = s.get("context_insights") or {}
    claims = insights.get("claims") if isinstance(insights, dict) else None
    if isinstance(claims, list) and claims:
        normalized = []
        for c in claims:
            if not isinstance(c, dict):
                continue
            normalized.append({
                "id": c.get("id") or c.get("claim_id") or c.get("title") or c.get("element"),
                "element": c.get("element") or c.get("title") or c.get("subject") or "Afirmacion",
                "claim": c.get("claim") or c.get("body") or c.get("statement") or "",
                "category": c.get("category") or c.get("epistemic_category") or "desconocido",
                "why": c.get("why") or c.get("evidence_source") or "",
                "source": c.get("source") or c.get("evidence_source") or "relato/contexto",
                "date": c.get("date") or c.get("created_at") or s.get("updated_at") or "sin fecha",
                "generated_by": c.get("generated_by") or c.get("provider") or "despleg.ar",
                "version": c.get("version") or "actual",
                "modified_by_movement": c.get("modified_by_movement") or c.get("movement") or "pendiente",
            })
        return normalized
    by = node_label_map(s)
    out = []
    for n in s.get("nodes", [])[:18]:
        label = (n.get("label") or "").strip()
        if not label:
            continue
        out.append({
            "element": label,
            "claim": n.get("description") or f"Elemento identificado por el sistema: {label}.",
            "category": claim_category(n),
            "why": n.get("description", ""),
            "source": ", ".join(n.get("source_entry_ids") or []) or "lectura de IA sin fuente explícita",
            "date": n.get("updated_at") or n.get("created_at") or "sin fecha",
            "generated_by": n.get("generated_by") or "IA generadora",
            "version": n.get("version") or "actual",
            "modified_by_movement": n.get("modified_by_movement") or "pendiente",
        })
    for c in s.get("connections", [])[:18]:
        a, b = by.get(c.get("source_node_id"), "?"), by.get(c.get("target_node_id"), "?")
        desc = (c.get("description") or "").strip()
        trace = relation_trace(c)
        out.append({
            "element": f"{a} -> {b}",
            "claim": desc or f"{a} {c.get('relation_type', 'se vincula con')} {b}.",
            "category": trace["category"],
            "why": f"{trace['family']}: {trace['why']}",
            "source": trace["origin"],
            "date": c.get("updated_at") or c.get("created_at") or "sin fecha",
            "generated_by": c.get("generated_by") or "IA de conexiones",
            "version": c.get("version") or "actual",
            "modified_by_movement": c.get("modified_by_movement") or "pendiente",
        })
    for view in s.get("layer_views", [])[:8]:
        for q in (view.get("research_questions") or [])[:3]:
            out.append({
                "element": view.get("label") or view.get("layer") or "fuerza",
                "claim": q if isinstance(q, str) else (q.get("label") or q.get("why") or ""),
                "category": "desconocido o pregunta abierta",
                "why": view.get("research_focus", ""),
                "source": view.get("layer") or "fuerza",
                "date": view.get("updated_at") or "sin fecha",
                "generated_by": view.get("generated_by") or "IA exploradora",
                "version": view.get("version") or "actual",
                "modified_by_movement": view.get("modified_by_movement") or "pendiente",
            })
    return out[:45]


def latest_integration(s):
    if s.get("lens_cycles"):
        return proposed_movements((s.get("lens_cycles")[-1] or {}).get("integration") or {})
    if s.get("layer_integrations"):
        return proposed_movements((s.get("layer_integrations")[-1] or {}).get("result") or {})
    return {}


def context_maturity(s):
    """Indice de madurez del contexto: 9 dimensiones, 0-100 cada una, promedio
    uniforme (asi lo describe el preprint, seccion 13). No es una metrica
    validada empiricamente: es un indicador operativo y orientativo."""
    nodes_list = s.get("nodes", [])
    conns = s.get("connections", [])
    claims = context_claims(s)
    entries = len(s.get("entries", []))
    integration = latest_integration(s)
    movements = len((integration.get("leverage_moves") or []))
    details = integration.get("maturity_details") or {}
    evidence_generated = details.get("evidencia_generada") or []
    if not isinstance(evidence_generated, list):
        evidence_generated = [evidence_generated] if evidence_generated else []
    initiated = safe_float(details.get("movimientos_iniciados"), 0)
    completed = safe_float(details.get("movimientos_completados"), 0)
    conditions_verified = details.get("condiciones_verificadas") or []
    if not isinstance(conditions_verified, list):
        conditions_verified = [conditions_verified] if conditions_verified else []
    evidence_claims = len([c for c in claims if (c.get("category") or "").lower() in {"evidencia_externa", "evidence", "dato_documentado"}])
    provenance_fields = ["source", "date", "generated_by", "version", "modified_by_movement"]
    provenance_items = sum(1 for c in claims if all(c.get(field) for field in provenance_fields))
    provenance_score = round((provenance_items / max(1, len(claims))) * 100)

    actor_types = {"persona", "institucion", "organizacion"}
    actor_nodes = len([n for n in nodes_list if (n.get("node_type") or "") in actor_types])
    justified_conns = len([c for c in conns if len((c.get("description") or "").strip()) >= 18])
    distinct_categories = len([c for c in claims if (c.get("category") or "desconocido").lower() not in {"desconocido", "desconocido o pregunta abierta"}])
    distincion_score = round((distinct_categories / max(1, len(claims))) * 100)
    supuestos_trazados_count = len([c for c in claims if (c.get("category") or "").lower() in {"supuesto", "pregunta_abierta", "desconocido o pregunta abierta"} and (c.get("source") or c.get("why") or c.get("generated_by"))])
    conditions_dev_count = sum(len(v.get("conditions_to_develop") or []) for v in s.get("layer_views", []) if isinstance(v, dict))

    dimensions = {
        "riqueza_relato": min(100, 35 + entries * 12 + min(len(nodes_list), 8) * 4),
        "identificacion_actores": min(100, actor_nodes * 14 + min(len(nodes_list), 10) * 3),
        "calidad_relaciones": min(100, justified_conns * 11 + min(len(conns), 10) * 3),
        "distincion_afirmaciones_entidades": distincion_score,
        "trazabilidad_epistemica": min(100, round(len(claims) * 2.5 + provenance_score * 0.65)),
        "datos_documentados_evidencia_externa": min(100, evidence_claims * 8 + len(evidence_generated) * 10 + len(conditions_verified) * 6),
        "supuestos_trazados": min(100, supuestos_trazados_count * 12),
        "condiciones_intervencion": min(100, conditions_dev_count * 9 + len(conditions_verified) * 10),
        "movimientos_minimos_reversibles": min(100, movements * 10 + initiated * 16 + completed * 24),
    }
    context_texts = [e.get("raw_text", "") for e in s.get("entries", []) if e.get("entry_type") != "conversacion"]
    human_context_words = len(" ".join(context_texts).split())
    if human_context_words < 12:
        caps = {
            "riqueza_relato": 30,
            "identificacion_actores": 35,
            "calidad_relaciones": 25,
            "distincion_afirmaciones_entidades": 45,
            "trazabilidad_epistemica": 45,
            "datos_documentados_evidencia_externa": 0,
            "supuestos_trazados": 20,
            "condiciones_intervencion": 25,
            "movimientos_minimos_reversibles": 10,
        }
        dimensions = {k: min(v, caps.get(k, v)) for k, v in dimensions.items()}
    total = round(sum(dimensions.values()) / len(dimensions))
    label = "incipiente" if total < 40 else ("en desarrollo" if total < 72 else "bastante desarrollado")
    weights = {k: round(1 / len(dimensions), 4) for k in dimensions}
    return {"score": total, "label": label, "dimensions": dimensions, "weights": weights}


def confidence_reading(value):
    try:
        n = float(value)
    except Exception:
        return value or "sin dato"
    if n < 0.45:
        level = "baja"
    elif n < 0.7:
        level = "media"
    elif n < 0.85:
        level = "media-alta"
    else:
        level = "alta"
    return f"{level}. No es precision matematica: resume evidencia disponible, incertidumbre y cantidad de afirmaciones confirmadas."


def ai_process_steps(s):
    steps = []
    cycles = s.get("lens_cycles") or []
    for cycle_index, cycle in enumerate(cycles, 1):
        outputs = cycle.get("outputs") or []
        if outputs:
            steps.append({
                "agent": "IA generadora",
                "action": "arma el mapa base",
                "adds": "Extrae actores, instituciones, recursos, lugares y primeras relaciones sin decidir todavia.",
                "handoff": "Deja un grafo contextual para que otras IA lo recorran y corrijan.",
                "inputs_received": "relato inicial, entradas posteriores y entidades mencionadas por la persona",
                "main_finding": "La intervención aparece como evaluación posible, no como medida ya justificada.",
                "new_claim": "El mapa base debe separar actores, recursos, procesos, riesgos y condiciones antes de interpretar.",
                "priority_question": "Que relacion esta demasiado fuerte para la evidencia disponible?",
                "proposed_movement": "Revisar relaciones iniciales y bajar conclusion donde solo hay evaluacion.",
                "tension_or_conflict": "Puede sobredeterminar el resto del analisis si llama necesidad a lo que todavia es posibilidad.",
                "evidence_level": confidence_reading(0.66),
            })
        provider_order = {provider: i for i, provider in enumerate(PROVIDER_LABELS)}
        outputs = sorted(outputs, key=lambda out: provider_order.get(out.get("provider"), 99))
        for i, out in enumerate(outputs, 1):
            result = out.get("result") or {}
            layer_views = result.get("layer_views") or []
            view = layer_views[0] if layer_views else {}
            contribution = out.get("specific_contribution") or result.get("specific_contribution") or {}
            additions = []
            if result.get("nodes"):
                additions.append(f"{len(result.get('nodes'))} nodo(s)")
            if result.get("connections"):
                additions.append(f"{len(result.get('connections'))} relacion(es)")
            if view.get("research_questions"):
                additions.append("preguntas de investigacion")
            if view.get("ai_tools"):
                additions.append("usos posibles de IA")
            agent_label = out.get("role_label") or PROVIDER_LABELS.get(out.get("provider"), out.get("provider") or f"IA {i}")
            if result.get("_engine_ok") is False:
                steps.append({
                    "agent": agent_label,
                    "action": f"recorrido pendiente: {out.get('layer') or view.get('label') or 'una fuerza'}",
                    "adds": "La capa no produjo una lectura válida y no se toma como conclusión del caso.",
                    "handoff": "Reintentar cuando el motor esté disponible o elegir otro plano más pertinente.",
                    "evidence_level": "pendiente",
                })
                continue
            steps.append({
                "agent": agent_label,
                "action": f"recorre {out.get('layer') or view.get('label') or 'una fuerza'}",
                "adds": contribution.get("main_finding") or ", ".join(additions) or (result.get("observation") or "Profundiza el mapa desde otro camino."),
                "handoff": contribution.get("priority_question") or out.get("focus") or view.get("research_focus") or "Entrega una lectura para que la siguiente IA la contraste o amplie.",
                "inputs_received": contribution.get("inputs_received"),
                "main_finding": contribution.get("main_finding"),
                "new_claim": contribution.get("new_claim"),
                "priority_question": contribution.get("priority_question"),
                "proposed_movement": contribution.get("proposed_movement"),
                "tension_or_conflict": contribution.get("tension_or_conflict"),
                "evidence_level": confidence_reading(contribution.get("evidence_level")),
            })
        integration = cycle.get("integration") or {}
        if integration:
            steps.append({
                "agent": "IA integradora",
                "action": "busca sinergias entre recorridos",
                "adds": integration.get("observation") or "Integra tensiones, recursos y conexiones nuevas.",
                "handoff": integration.get("next_question") or "Devuelve una pregunta o movimiento minimo para seguir desplegando.",
            })
    if not steps:
        steps.append({"agent": "IA generadora", "action": "arma el grafo contextual", "adds": "Convierte el relato en actores, recursos, instituciones y relaciones.", "handoff": "Deja memoria recorrible."})
    if len(steps) <= 2:
        views = s.get("layer_views") or []
        force_names = ", ".join((v.get("label") or v.get("layer") or "fuerza") for v in views[:4]) or "fuerzas economicas, tecnicas, vinculares y operativas"
        conns = s.get("connections") or []
        integration = latest_integration(s)
        steps = [
            {"agent": "IA generadora", "action": "arma el grafo contextual", "adds": "Convierte el relato en actores, instituciones, recursos, lugares, herramientas y relaciones iniciales.", "handoff": "Deja una memoria estructurada para que otras IA no respondan desde cero."},
            {"agent": "IA exploradora", "action": "recorre fuerzas de la situacion", "adds": "Abre caminos por " + force_names + ".", "handoff": "Transforma cada fuerza en preguntas, fuentes y datos a verificar."},
            {"agent": "IA lateral", "action": "busca un camino distinto", "adds": "Mira lo que no estaba en el centro: recursos latentes, instituciones posibles, restricciones indirectas o actores ausentes.", "handoff": "Agrega alternativas de investigacion sin cerrar la decision."},
            {"agent": "IA de conexiones", "action": "detecta sinergias y cruces", "adds": f"Lee {len(conns)} relacion(es) para encontrar recursos aprovechables y tensiones entre nodos.", "handoff": "Senala que vinculo podria investigarse o activarse con bajo costo."},
            {"agent": "IA integradora", "action": "sintetiza el potencial", "adds": integration.get("observation") or "Integra recorridos, tensiones, recursos y condiciones de maduracion.", "handoff": integration.get("next_question") or "Devuelve el proximo dato o movimiento minimo para seguir desplegando."},
        ]
    return steps[:12]


def actor_plane_crossings(s):
    actors = [n for n in s.get("nodes", []) if n.get("node_type") in {"persona", "institucion", "organizacion"}]
    views = [v for v in s.get("layer_views", []) if isinstance(v, dict)]
    out = []
    for actor in actors:
        actor_label = actor.get("label") or ""
        actor_key = repair_text(actor_label).lower()
        if not actor_key:
            continue
        for view in views:
            layer = view.get("layer") or view.get("plane") or view.get("label") or "plano"
            plane = view.get("plane") or view.get("label") or layer
            reason = ""
            for r in view.get("node_reinterpretations") or []:
                if r.get("node_id") == actor.get("id") or repair_text(r.get("node_label") or "").lower() == actor_key:
                    reason = r.get("reinterpretation") or r.get("why") or "El plano reinterpreta el rol de este actor."
                    break
            if not reason:
                text = " ".join(str(view.get(k) or "") for k in ["force", "fuerza", "interest", "interes", "research_focus", "question", "leverage", "aprovechamiento"])
                text += " " + " ".join(str(x) for x in (view.get("manifestations") or [])[:8])
                if actor_key not in repair_text(text).lower():
                    continue
                reason = "El actor aparece en la lectura de este plano; no pertenece al plano, lo atraviesa."
            out.append({
                "actor": actor_label,
                "actor_type": actor.get("node_type"),
                "layer": layer,
                "plane": plane,
                "relation": "atraviesa_plano",
                "reason": reason,
                "category": "inferencia_ia",
            })
    return out[:80]


def _compact_text_item(item, *keys):
    if isinstance(item, dict):
        for key in keys:
            value = item.get(key)
            if value:
                return pretty_text(str(value))[:500]
        return pretty_text(json.dumps(item, ensure_ascii=False))[:500]
    return pretty_text(str(item))[:500]


def normalize_layer_name(value):
    raw = repair_text(str(value or "")).strip().lower().replace("-", "_")
    raw = re.sub(r"^(?:plano|capa)\s+", "", raw)
    raw = re.sub(r"\s*/\s*", "/", raw)
    raw = re.sub(r"\s+", "_", raw)
    return LAYER_ALIASES.get(raw, raw)


def compact_current_items(value, limit=5):
    if not isinstance(value, list):
        return []
    out = []
    for item in value[:limit]:
        if isinstance(item, dict):
            name = pretty_text(str(item.get("name") or item.get("label") or item.get("corriente") or "Corriente de lectura"))[:90]
            focus = _compact_text_item(item, "focus", "foco", "description", "descripcion", "why")
            finding = _compact_text_item(item, "finding", "hallazgo", "reading", "lectura", "adds")
            tension = _compact_text_item(item, "tension", "tension_with", "tension_con", "conflict")
        else:
            name = "Corriente de lectura"
            focus = pretty_text(str(item))[:500]
            finding = ""
            tension = ""
        if name or focus or finding or tension:
            out.append({"name": name, "focus": focus, "finding": finding, "tension": tension})
    return out


def compact_cross_links(value, limit=6):
    if not isinstance(value, list):
        return []
    out = []
    for item in value[:limit]:
        if isinstance(item, dict):
            label = pretty_text(str(item.get("label") or item.get("actor") or item.get("source_label") or item.get("source_layer") or "Cruce"))[:120]
            description = _compact_text_item(item, "description", "descripcion", "why", "reason", "reading")
            source_layer = normalize_layer_name(item.get("source_layer") or item.get("from") or "")[:80]
            target_layer = normalize_layer_name(item.get("target_layer") or item.get("to") or item.get("plane") or "")[:80]
        else:
            label = "Cruce"
            description = pretty_text(str(item))[:500]
            source_layer = ""
            target_layer = ""
        if label or description:
            out.append({"label": label, "description": description, "source_layer": source_layer, "target_layer": target_layer})
    return out


def contextual_currents(s):
    """Show each plane as terrain crossed by several readings, not as an isolated AI turn."""
    views = [v for v in s.get("layer_views", []) if isinstance(v, dict)]
    crossings = actor_plane_crossings(s)
    integration = latest_integration(s) or {}
    global_tensions = integration.get("tensions") or integration.get("unresolved_disagreements") or []
    out = []
    for view in views[:8]:
        layer = view.get("layer") or view.get("plane") or view.get("label") or "plano"
        plane = view.get("plane") or view.get("label") or str(layer).replace("_", " ")
        force = view.get("force") or view.get("label") or str(layer).replace("_", " ")
        currents = compact_current_items(view.get("reading_currents") or view.get("currents") or view.get("corrientes"), 5)
        if not currents:
            currents = [
                {"name": "Actores y vínculos", "focus": "Detecta quiénes sostienen, bloquean o padecen esta fuerza.", "finding": _compact_text_item(view, "interest", "research_focus"), "tension": ""},
                {"name": "Cruces entre planos", "focus": "Busca dónde este plano se conecta con otros planos de la situación.", "finding": _compact_text_item(view, "leverage", "question"), "tension": ""},
                {"name": "Evidencia y supuestos", "focus": "Separa dato relatado, inferencia y falta de información.", "finding": _compact_text_item(view, "question", "research_focus"), "tension": ""},
                {"name": "Potencial y movimiento", "focus": "Mira qué condición conviene preparar con bajo desgaste.", "finding": _compact_text_item(view, "leverage", "conditions_to_develop"), "tension": ""},
            ]
        cross_links = compact_cross_links(view.get("cross_layer_links") or view.get("cross_plane_links") or view.get("cruces_planos"), 6)
        seen = {((item.get("label") or "").lower(), (item.get("target_layer") or "").lower()) for item in cross_links}
        for crossing in crossings:
            if crossing.get("layer") != layer:
                continue
            key = ((crossing.get("actor") or "").lower(), (crossing.get("plane") or "").lower())
            if key in seen:
                continue
            cross_links.append({
                "label": crossing.get("actor") or "Actor",
                "description": crossing.get("reason") or "El mismo actor atraviesa este plano y no queda aislado en una sola lectura.",
                "source_layer": "actor",
                "target_layer": crossing.get("plane") or plane,
            })
            seen.add(key)
            if len(cross_links) >= 6:
                break
        tensions = compact_items(view.get("tensions_between_readings") or view.get("tensions") or view.get("tensiones"), 4)
        if not tensions:
            tensions = compact_items(global_tensions, 2)
        out.append({
            "layer": layer,
            "plane": plane,
            "force": force,
            "currents": currents[:5],
            "cross_links": cross_links[:6],
            "tensions": tensions[:4],
        })
    return out


def _brief_item_text(item):
    if isinstance(item, dict):
        return pretty_text(item.get("label") or item.get("description") or item.get("question") or item.get("threshold") or "")
    return pretty_text(item)


def item_text(item):
    if isinstance(item, dict):
        label = item.get("label") or item.get("description") or item.get("why") or json.dumps(item, ensure_ascii=False)
        metrics = []
        for key, name in [("cost_score", "costo"), ("time_score", "tiempo"), ("risk_score", "riesgo"), ("reversibility_score", "reversibilidad")]:
            if item.get(key) is not None:
                metrics.append(f"{name}: {item.get(key)}/5")
        return pretty_text(label + (" (" + "; ".join(metrics) + ")" if metrics else ""))
    return pretty_text(item)


def _tension_key(text):
    text = item_text(text).lower()
    replacements = {
        "deseo de crecer": "crecimiento", "mayor capacidad": "crecimiento", "capacidad nueva": "crecimiento",
        "riesgo de deuda": "deuda", "deuda": "deuda", "mayor consumo electrico": "consumo", "consumo electrico": "consumo",
        "dependencia de repuestos": "repuestos", "ausencia de contratos": "sin contratos",
    }
    for a, b in replacements.items():
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _trace_item(category, title, body):
    return {"category": category, "title": title, "body": body}


def context_insights(s):
    claims = context_claims(s)
    traceability = {"evidence": [], "assumptions": [], "hypotheses": [], "conditions": [], "missing": []}
    for claim in claims:
        cat = (claim.get("category") or "").lower()
        item = _trace_item(cat, claim.get("element", "Afirmacion"), claim.get("claim", ""))
        if "evid" in cat:
            traceability["evidence"].append(item)
        elif "sup" in cat:
            traceability["assumptions"].append(item)
        elif "hip" in cat:
            traceability["hypotheses"].append(item)
        elif "cond" in cat:
            traceability["conditions"].append(item)
        else:
            traceability["missing"].append(item)
    if not traceability["evidence"]:
        traceability["evidence"].append(_trace_item("declaracion_persona", "Relato registrado", "Existe una entrada concreta guardada en la bitacora; todavía no equivale a evidencia externa."))
    if not traceability["assumptions"]:
        traceability["assumptions"].append(_trace_item("assumption", "Efecto esperado", "Se supone que una alternativa o movimiento podría mejorar la situación, pero falta contrastarlo."))
    if not traceability["hypotheses"]:
        traceability["hypotheses"].append(_trace_item("hypothesis", "Nueva capacidad aprovechable", "La IA podría mejorar la evaluación si ayuda a ordenar datos, contrastar alternativas y detectar supuestos sin reemplazar el juicio humano."))
    if not traceability["conditions"]:
        traceability["conditions"].append(_trace_item("condition", "Implementacion posible", "El movimiento posible debe sostener criterios claros, trazabilidad, revisión humana cuando corresponda y límites explícitos de riesgo."))
    if not traceability["missing"]:
        traceability["missing"].append(_trace_item("missing", "Dato externo pendiente", "Falta verificar condiciones, disponibilidad, costos, tiempos y efectos reales."))
    tensions = [
        "Aprovechar una oportunidad vs asumir compromisos demasiado pronto",
        "Facilidad inmediata vs costo total no verificado",
        "Deseo inicial vs información insuficiente",
        "Movimiento reversible vs decisión difícil de deshacer",
        "Dato relatado vs evidencia externa pendiente",
    ]
    seen, deduped = set(), []
    for t in tensions:
        key = _tension_key(t)
        if key not in seen:
            seen.add(key); deduped.append(t)
    forces = [
        {"label": "Intención expresada", "direction": "Puede orientar un movimiento si se vuelve concreto, situado y verificable", "role": "señal relatada a investigar", "intensity": "media/alta", "weakens_if": "La intención responde a una impresión momentánea o no se sostiene al contrastarla con datos.", "strengthens_if": "Aparecen datos concretos, criterios comparables, costos reales y condiciones revisables."},
        {"label": "Condiciones disponibles", "direction": "Define si la oportunidad puede aprovecharse sin forzar", "role": "condición práctica", "intensity": "alta", "weakens_if": "Faltan información, plazos, costos, requisitos o margen de reversibilidad.", "strengthens_if": "Las condiciones se vuelven explícitas, comparables y verificables."},
        {"label": "Límite de riesgo", "direction": "Puede frenar la maduración si el costo o exposición supera el margen disponible", "role": "condición de prudencia", "intensity": "media/alta", "weakens_if": "No hay umbrales, presupuesto, responsables o forma de revisar el movimiento.", "strengthens_if": "Hay criterios claros, trazabilidad, alternativas y posibilidad de corrección."},
        {"label": "IA como recurso de investigación y contraste", "direction": "Puede acelerar la maduración", "role": "recurso auxiliar", "intensity": "baja/media", "weakens_if": "La IA solo produce texto genérico, no evidencia, preguntas mejores ni patrones verificables.", "strengthens_if": "Produce mapas, preguntas, síntesis contrastadas y señales verificables."},
        {"label": "Capacidad de sostener el movimiento", "direction": "Condiciona cualquier cambio", "role": "restricción práctica", "intensity": "media", "weakens_if": "Requiere cambios bruscos, aumenta costo o reduce margen de maniobra sin preparación.", "strengthens_if": "Hay información suficiente, tiempos razonables, seguimiento y criterios de revisión."},
    ]
    minimal_moves = [
        {"label": "Precisar qué se quiere lograr", "canonical": "precisar objetivo", "status": "propuesto", "purpose": "Separar deseo inicial, necesidad real, expectativa y condiciones concretas antes de cerrar una decisión.", "information_generated": "Objetivo, restricciones, criterios de comparación y señales de cambio.", "evidence_generated": "Registro de datos relatados y preguntas pendientes de verificación."},
        {"label": "Pedir condiciones completas por escrito", "canonical": "pedir condiciones completas", "status": "propuesto", "purpose": "Separar intención declarada de condiciones realmente disponibles y comparables.", "information_generated": "Costos, plazos, requisitos, responsables, límites y condiciones de revisión."},
        {"label": "Definir umbrales de riesgo", "canonical": "definir umbrales riesgo", "status": "propuesto", "purpose": "Determinar cuándo el movimiento conviene pausarse, corregirse o descartarse.", "information_generated": "Máximos aceptables de costo, tiempo, exposición, pérdida de margen o irreversibilidad."},
        {"label": "Comparar alternativas equivalentes", "canonical": "comparar alternativas equivalentes", "status": "propuesto", "purpose": "Determinar si la opción considerada sigue siendo conveniente frente a opciones similares.", "information_generated": "Criterios de comparación, ventajas, costos ocultos y datos faltantes."},
        {"label": "Probar un movimiento reversible", "canonical": "probar movimiento reversible", "status": "propuesto", "purpose": "Generar información nueva sin comprometer todavía una decisión mayor.", "information_generated": "Respuesta de actores relevantes, costos reales, fricciones y condiciones para avanzar."},
    ]
    maturity = context_maturity(s)
    maturity.update({
        "reading": "Indice con 9 dimensiones y promedio uniforme (ver preprint, seccion 13): ninguna pesa mas que otra: riqueza del relato, actores, relaciones, distincion afirmaciones/entidades, trazabilidad, evidencia externa, supuestos trazados, condiciones y movimientos minimos.",
        "dimension_notes": {"datos_documentados_evidencia_externa": "Incluye acuerdos, documentos, reclamos, indicadores, respuestas de actores y datos auditables.", "supuestos_trazados": "Identificar y trazar supuestos no es lo mismo que resolverlos; orienta investigacion, no reemplaza evidencia."}
    })
    return {"traceability": traceability, "forces": forces, "tensions": deduped, "minimal_moves": minimal_moves, "maturity": maturity}


def compact_items(value, limit=8, max_len=320):
    if not value:
        return []
    if not isinstance(value, list):
        value = [value]
    out = []
    for item in value[:limit]:
        if isinstance(item, dict):
            text = item.get("label") or item.get("description") or item.get("text") or item.get("why") or ""
        else:
            text = item
        text = str(text).strip()
        if text and text not in out:
            out.append(text[:max_len])
    return out
