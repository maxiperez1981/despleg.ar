"""Pasos del método para la pantalla de situación."""
from desplegar.utils import pretty_text


def situation_steps(s):
    nodes = [n for n in s.get("nodes", []) if n.get("visible", True)]
    conns = s.get("connections", [])
    views = s.get("layer_views", [])
    latest = (s.get("lens_cycles") or [{}])[-1]
    integration = latest.get("integration") or {}
    by_id = {n.get("id"): n for n in nodes}

    story_items = [
        {"title": e.get("change_summary") or "Relato", "body": pretty_text(e.get("raw_text", "")), "meta": e.get("created_at", "")[:10]}
        for e in (s.get("entries", [])[-4:])
    ]

    evaluation_items = [
        {"title": n.get("label", "Actor"), "body": n.get("description", ""), "meta": n.get("node_type", "elemento").replace("_", " ")}
        for n in nodes[:8]
    ]
    for c in conns[:6]:
        a = by_id.get(c.get("source_node_id"), {}).get("label")
        b = by_id.get(c.get("target_node_id"), {}).get("label")
        if a and b:
            evaluation_items.append({"title": f"{a} -> {b}", "body": c.get("description", ""), "meta": c.get("relation_type", "").replace("_", " ")})

    development_items = []
    for v in views:
        if v.get("interest"):
            development_items.append({"title": v.get("label") or v.get("layer", "Fuerza"), "body": v.get("interest"), "meta": "interes/beneficio"})
        if v.get("research_focus"):
            development_items.append({"title": v.get("label") or "Condicion", "body": v.get("research_focus"), "meta": "condicion a desarrollar"})
        for q in (v.get("research_questions") or [])[:2]:
            development_items.append({"title": "Dato a confirmar", "body": q if isinstance(q, str) else (q.get("label") or q.get("why") or ""), "meta": v.get("label") or "investigar"})
        for tool in (v.get("ai_tools") or [])[:1]:
            development_items.append({"title": "Usar IA para investigar", "body": tool if isinstance(tool, str) else (tool.get("label") or tool.get("why") or ""), "meta": v.get("label") or "herramienta"})

    leverage_items = []
    for item in (integration.get("available_resources") or []):
        text = item.get("label") if isinstance(item, dict) else str(item)
        if text:
            leverage_items.append({"title": "Recurso disponible", "body": text, "meta": "aprovechar"})
    for item in (integration.get("new_connections") or []):
        text = item.get("label") or item.get("description") if isinstance(item, dict) else str(item)
        if text:
            leverage_items.append({"title": "Conexion aprovechable", "body": text, "meta": "relacion"})
    for item in (integration.get("leverage_moves") or []):
        text = item.get("label") or item.get("description") if isinstance(item, dict) else str(item)
        if text:
            leverage_items.append({"title": "Movimiento minimo", "body": text, "meta": "sin forzar"})

    active_slug = s.get("method_step") or "evaluar"
    aliases = {
        "actores": "evaluar",
        "intereses": "evaluar",
        "disposicion": "evaluar",
        "analisis": "evaluar",
        "potencial": "desarrollar",
        "investigacion": "desarrollar",
        "desarrollo": "desarrollar",
        "aprovechamiento": "aprovechar",
    }
    active_slug = aliases.get(active_slug, active_slug)
    steps = [
        {"slug": "contar", "label": "Contar", "question": "La persona cuenta como puede. No hace falta ordenar antes de hablar.", "items": story_items, "empty": "Todavia no hay relato."},
        {"slug": "evaluar", "label": "Evaluar", "question": "Que actores, condiciones, indicios y relaciones aparecen en esta situacion viva?", "items": evaluation_items, "empty": "Todavia faltan elementos concretos para evaluar."},
        {"slug": "desarrollar", "label": "Desarrollar", "question": "Que condiciones conviene preparar, investigar o dejar madurar?", "items": development_items, "empty": "Todavia falta detectar condiciones o fuerzas que puedan desarrollarse."},
        {"slug": "aprovechar", "label": "Aprovechar", "question": "Que movimiento minimo permite aprovechar la propension sin forzar la situacion?", "items": leverage_items, "empty": "Todavia no hay un movimiento claro. Puede convenir seguir observando."},
    ]
    for step in steps:
        step["active"] = step["slug"] == active_slug
        step["status"] = "activo" if step["active"] else ("listo" if step["items"] else "pendiente")
    if not any(step["active"] for step in steps):
        steps[1]["active"] = True
        steps[1]["status"] = "activo"
    return steps
