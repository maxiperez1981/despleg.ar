"""Lecturas de una situación: armado, comparación y decantación."""
from .context_views import context_maturity, latest_integration
from copy import deepcopy
from desplegar.config import PROMPT_VERSION
from desplegar.frameworks import DEFAULT_FRAMEWORK_ID, get_framework
from desplegar.utils import nid, now


READING_RESULT_KEYS = [
    "ai_lens_runs",
    "reflection_resources",
    "suggested_questions",
    "lens_cycles",
    "layer_views",
    "layer_integrations",
    "plane_preferences",
    "current_maturity_state",
    "method_step",
]


def reading_title(framework):
    return f"{framework.get('name', 'Marco teórico')} — {framework.get('version', 'sin versión')}"


def make_analysis_reading(s, framework_id=None, migrate_from_root=False):
    framework = get_framework(framework_id or DEFAULT_FRAMEWORK_ID)
    reading = {
        "id": nid(10),
        "entity": "analysis_reading",
        "situation_id": s.get("id"),
        "framework_id": framework["id"],
        "framework_name": framework["name"],
        "framework_version": framework["version"],
        "prompt_version": framework.get("prompt_version") or PROMPT_VERSION,
        "title": reading_title(framework),
        "status": "en_desarrollo" if migrate_from_root else "no_iniciada",
        "created_at": now(),
        "updated_at": now(),
        "maturation_state": "sin_recorrer",
        "minimum_next_step": "",
        "decantation": {},
        "traceability": {
            "framework_id": framework["id"],
            "framework_version": framework["version"],
            "prompt_version": framework.get("prompt_version") or PROMPT_VERSION,
            "created_at": now(),
            "ai_roles": framework.get("ai_roles", []),
        },
    }
    for key in READING_RESULT_KEYS:
        if migrate_from_root:
            reading[key] = deepcopy(s.get(key, [] if key not in {"current_maturity_state", "method_step"} else ({} if key == "current_maturity_state" else "contar")))
        else:
            reading[key] = [] if key not in {"current_maturity_state", "method_step"} else ({} if key == "current_maturity_state" else "contar")
    return reading


def reading_has_content(reading):
    if not isinstance(reading, dict):
        return False
    content_keys = ["human_reviews", "entry_comparisons", "ai_lens_runs", "layer_views", "layer_integrations", "lens_cycles", "nodes", "connections", "reflection_resources", "snapshots", "suggested_questions"]
    return any(bool(reading.get(key)) for key in content_keys)


def ensure_analysis_readings(s):
    readings = s.get("analysis_readings")
    if not isinstance(readings, list) or not readings:
        has_legacy_results = any(s.get(k) for k in READING_RESULT_KEYS if k not in {"method_step"})
        reading = make_analysis_reading(s, DEFAULT_FRAMEWORK_ID, migrate_from_root=has_legacy_results)
        if not has_legacy_results:
            reading["status"] = "no_iniciada"
        s["analysis_readings"] = [reading]
        s["active_reading_id"] = reading["id"]
    for reading in s.get("analysis_readings", []):
        framework = get_framework(reading.get("framework_id"))
        reading.setdefault("entity", "analysis_reading")
        reading.setdefault("situation_id", s.get("id"))
        reading.setdefault("framework_id", framework["id"])
        reading.setdefault("framework_name", framework["name"])
        reading.setdefault("framework_version", framework["version"])
        reading.setdefault("prompt_version", framework.get("prompt_version") or PROMPT_VERSION)
        reading.setdefault("title", reading_title(framework))
        reading.setdefault("status", "no_iniciada")
        reading.setdefault("created_at", now())
        reading.setdefault("updated_at", now())
        reading.setdefault("maturation_state", "sin_recorrer")
        reading.setdefault("minimum_next_step", "")
        reading.setdefault("decantation", {})
        reading.setdefault("traceability", {
            "framework_id": framework["id"],
            "framework_version": framework["version"],
            "prompt_version": framework.get("prompt_version") or PROMPT_VERSION,
            "created_at": reading.get("created_at") or now(),
            "ai_roles": framework.get("ai_roles", []),
        })
        for key in READING_RESULT_KEYS:
            reading.setdefault(key, [] if key not in {"current_maturity_state", "method_step"} else ({} if key == "current_maturity_state" else "contar"))
    deduped = []
    empty_by_framework = {}
    active_id = s.get("active_reading_id")
    for reading in s.get("analysis_readings", []):
        framework_id = reading.get("framework_id") or DEFAULT_FRAMEWORK_ID
        if not reading_has_content(reading):
            if framework_id in empty_by_framework:
                if reading.get("id") == active_id:
                    active_id = empty_by_framework[framework_id].get("id")
                continue
            empty_by_framework[framework_id] = reading
        deduped.append(reading)
    s["analysis_readings"] = deduped
    ids = {r.get("id") for r in s.get("analysis_readings", [])}
    if active_id not in ids:
        active_id = s["analysis_readings"][0]["id"]
    s["active_reading_id"] = active_id
    return s["analysis_readings"]


def reading_latest_integration(reading):
    cycles = reading.get("lens_cycles") or []
    if cycles:
        latest = cycles[-1] if isinstance(cycles[-1], dict) else {}
        return latest.get("integration") or {}
    integrations = reading.get("layer_integrations") or []
    if integrations:
        latest = integrations[-1] if isinstance(integrations[-1], dict) else {}
        return latest.get("result") or {}
    return {}


def reading_comparison(s):
    ensure_analysis_readings(s)
    out = []
    for reading in s.get("analysis_readings", []):
        integration = reading_latest_integration(reading)
        layers = reading.get("layer_views") or []
        moves = integration.get("leverage_moves") or []
        questions = integration.get("research_questions") or reading.get("suggested_questions") or []
        runs = reading.get("ai_lens_runs") or []
        out.append({
            "id": reading.get("id"),
            "framework_name": reading.get("framework_name"),
            "framework_version": reading.get("framework_version"),
            "status": reading.get("status"),
            "prioritized_variables": [v.get("label") or v.get("plane") or v.get("layer") for v in layers if isinstance(v, dict)][:6],
            "visible_relations": len(reading.get("relation_reinterpretations") or []) + sum(len(v.get("relation_reinterpretations") or []) for v in layers if isinstance(v, dict)),
            "risks_or_tensions": (integration.get("tensions") or integration.get("unresolved_disagreements") or [])[:4],
            "proposed_moves": [m.get("label") if isinstance(m, dict) else str(m) for m in moves[:4]],
            "open_questions": [q.get("label") if isinstance(q, dict) else str(q) for q in questions[:4]],
            "assumptions": [run.get("lens_type") or run.get("role") for run in runs if run.get("fallback_used")][:4],
        })
    return out


def decantation_state(s):
    maturity = context_maturity(s)
    integration = latest_integration(s) or {}
    moves = integration.get("leverage_moves") or []
    questions = integration.get("research_questions") or s.get("suggested_questions") or []
    readiness = integration.get("readiness") or "seguir_observando"
    if not s.get("ai_lens_runs") and not s.get("layer_views"):
        status = "no_iniciada"
        label = "Modelo elegido, sin procesar"
        reason = "La situación tiene relato base y marco elegido; falta procesarla con IA para construir contexto."
    elif maturity.get("score", 0) >= 72 and moves:
        status = "suficiente_por_ahora"
        label = "Contexto suficiente por ahora"
        reason = "Ya hay relaciones, planos y movimientos mínimos; seguir preguntando puede agregar ruido si no aparece nueva evidencia."
    elif readiness in {"actuar_minimo", "preparar_condiciones"} and moves:
        status = "movimiento_minimo_disponible"
        label = "Movimiento mínimo disponible"
        reason = "El análisis todavía puede mejorar, pero ya permite un paso pequeño y trazable."
    elif questions:
        status = "falta_contexto_relevante"
        label = "Falta contexto relevante"
        reason = "Todavía hay preguntas cuya respuesta puede cambiar el peso de la lectura."
    else:
        status = "seguir_observando"
        label = "Seguir observando"
        reason = "La lectura abrió elementos, pero aún no muestra un próximo paso claro."
    first_move = moves[0] if moves else None
    if isinstance(first_move, dict):
        minimum = first_move.get("label") or first_move.get("description") or ""
    elif first_move:
        minimum = str(first_move)
    else:
        first_question = questions[0] if questions else ""
        minimum = first_question.get("label") if isinstance(first_question, dict) else str(first_question)
    return {
        "status": status,
        "label": label,
        "reason": reason,
        "readiness": readiness,
        "minimum_next_step": minimum,
        "maturity_score": maturity.get("score", 0),
        "created_at": now(),
    }
