import hashlib, json, os, re, secrets, threading, urllib.request
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from flask import Flask, Response, abort, flash, g, has_request_context, redirect, render_template, request, session, url_for
try:
    import psycopg2
    from psycopg2.extras import Json, RealDictCursor
except Exception:
    psycopg2 = None
    Json = None
    RealDictCursor = None

try:
    from openai import OpenAI
    import openai as openai_sdk
except Exception:
    OpenAI = None
    openai_sdk = None
try:
    import anthropic
except Exception:
    anthropic = None
try:
    from google import genai
    from google.genai import types as genai_types
except Exception:
    genai = None
    genai_types = None

from desplegar.entry_quality import (  # noqa: F401
    CONVERSATIONAL_ENTRY_PATTERNS,
    PLANE_SUGGESTION_RULES,
    QUALITY_DOMAIN_TERMS,
    QUALITY_STOPWORDS,
    _quality_tokens,
    _semantic_ground_text,
    _supported_quality_layers,
    _unsupported_domain_hits,
    fallback_graph,
    is_conversational_entry,
    is_sparse_context_entry,
    normalized_entry_text,
    semantic_quality_gate,
    sparse_context_object,
    sparse_context_reading,
)
from desplegar.reading_model import (  # noqa: F401
    READING_RESULT_KEYS,
    decantation_state,
    ensure_analysis_readings,
    make_analysis_reading,
    reading_comparison,
    reading_has_content,
    reading_latest_integration,
    reading_title,
)
from desplegar.graph_model import (  # noqa: F401
    RELATION_FAMILIES,
    add_connection,
    add_node,
    connection_by_id,
    contains_grounded_keyword,
    grounded_situation_text,
    inferred_relation_type,
    interface_summary,
    looks_like_junk_label,
    memory_summary,
    node_by_id,
    node_by_label,
    node_relevance,
    normalize_existing_connections,
    normalize_existing_nodes,
    normalize_layers,
    relation_epistemic_category,
    relation_family,
    relation_trace,
    situation_text_for_plane_suggestions,
    slugify_plane,
)
from desplegar.context_views import (  # noqa: F401
    LAYER_ALIASES,
    _brief_item_text,
    _compact_text_item,
    _tension_key,
    _trace_item,
    actor_plane_crossings,
    ai_process_steps,
    compact_cross_links,
    compact_current_items,
    compact_items,
    confidence_reading,
    context_claims,
    context_insights,
    context_maturity,
    contextual_currents,
    item_text,
    latest_integration,
    node_label_map,
    normalize_layer_name,
    summarize,
)
from desplegar.method_steps import (  # noqa: F401
    situation_steps,
)
from desplegar.export_privacy import (  # noqa: F401
    CUIT_CUIL_PATTERN,
    DNI_PATTERN,
    EMAIL_PATTERN,
    PHONE_PATTERN,
    anonymize_export_data,
    anonymize_export_text,
    ocultar_para_envio,
)
from desplegar import ai_limits
from desplegar import storage_postgres as pg_storage
from werkzeug.exceptions import NotFound
from desplegar import accounts
from desplegar.conexiones_routes import register_connection_routes
from desplegar.decision_routes import register_decision_routes
from desplegar.privacidad_routes import register_privacy_routes
from desplegar.equipo_ia_routes import register_team_ai_routes
from desplegar.marco_routes import register_framework_document_routes
from desplegar.team_routes import register_team_routes
from desplegar.context_export import context_power_pack
from desplegar.comparison import record_entry_comparison
from desplegar.plane_payload import normalize_plane_payload
from desplegar.equipo_caso import desacuerdos_para_integrar, sin_actores_alias, tensiones
from desplegar.cycle_digest import (fit_items, INTEGRATION_BUDGET, LAYERS_BUDGET, PREFERENCES_BUDGET, PREVIOUS_PLANES_BUDGET)
from desplegar.context_integrity import claim_category, revise_element, proposed_movements
from desplegar.reviews import (active_reviews, reviewed_prompt, save_review, visible_entries, reviews_need_processing, VERDICTS, QUALITY_POLICY)
from desplegar.focus_scope import (AMPLITUDES, BASE_CRITERIA, EXTRA_CRITERIA, KNOWN_CRITERIA, CUSTOM_PREFIX, CRITERIA_READING_NOTE, active_focus_scope, add_criteria_reading, clean_criteria, criteria_reading_state, criteria_reading_system, criteria_reading_user, focus_markdown_lines, focus_payload, focus_records, processed_entry_ids, save_focus_scope, standing_criteria, story_entries, story_entry_ids)
from desplegar.frameworks import DEFAULT_FRAMEWORK_ID, FRAMEWORKS, framework_options, get_framework
from desplegar.relations import context_graph_profile, derive_relation_walks
from desplegar.config import (
    ADMIN_PASSWORD,
    ADMIN_USERNAME,
    BASE,
    CONNECTION_TYPES,
    DATA,
    DATABASE_URL,
    DOCTRINE,
    FLASK_SECRET_KEY,
    FORCE_CATALOG,
    INTEGRATOR_PROVIDER,
    INTERPRETIVE_LAYERS,
    IS_PRODUCTION,
    LAYER_VIEW_TYPES,
    NODE_TYPES,
    POSTGRES_REQUIRED,
    PROMPT_VERSION,
    PROVIDER_LABELS,
    PROVIDERS,
    STATES,
)

from desplegar.storage_json import (
    list_situations as list_json_situations,
    load_situation as load_json_situation,
    path_for as json_path_for,
    prepare_situation_for_save,
    write_situation as write_json_situation,
)
from desplegar.utils import (
    choice,
    nid,
    now,
    parse_json,
    pretty_text,
    repair_encoding,
    repair_text,
    safe_float,
    title_of,
)

POSTGRES_ENABLED = bool(DATABASE_URL and psycopg2)

app = Flask(__name__)
app.secret_key = FLASK_SECRET_KEY
app.config.update(
    SESSION_COOKIE_SECURE=bool(IS_PRODUCTION),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)


def pg_enabled():
    return bool(POSTGRES_ENABLED)


def pg_conn():
    return pg_storage.connect(enabled=pg_enabled())


def pg_init_schema():
    return pg_storage.init_schema(enabled=pg_enabled())


parse_pg_time = pg_storage.parse_pg_time


def pg_list_situations():
    return pg_storage.list_situations(enabled=pg_enabled())


def pg_load_situation(sid):
    return pg_storage.load_situation(sid, enabled=pg_enabled())

def maturity_for_pg(s):
    try:
        m = context_maturity(s)
        return int(m.get("score") or 0), m.get("label")
    except Exception:
        return 0, None

def pg_insert_actor_nodes(cur, s):
    for n in s.get("nodes", []):
        if (n.get("node_type") or "") in {"persona", "institucion", "organizacion"}:
            actor_id = n.get("actor_id") or n.get("id")
            cur.execute(
                """
                insert into actores(id, caso_id, label, actor_type, description, anonymized_label, created_at, updated_at)
                values (%s,%s,%s,%s,%s,%s,coalesce(%s::timestamptz, now()),coalesce(%s::timestamptz, now()))
                on conflict (id) do update set label=excluded.label, actor_type=excluded.actor_type, description=excluded.description, updated_at=excluded.updated_at
                """,
                (actor_id, s["id"], n.get("label") or "", n.get("node_type") or "actor", n.get("description"), n.get("anonymized_label"), parse_pg_time(n.get("created_at")), parse_pg_time(n.get("updated_at"))),
            )
    for n in s.get("nodes", []):
        actor_id = n.get("actor_id") or (n.get("id") if (n.get("node_type") or "") in {"persona", "institucion", "organizacion"} else None)
        cur.execute(
            """
            insert into nodos_mapa(id, caso_id, actor_id, label, node_type, content, state, motor_ia_origen, source_entry_id, visible, confidence, raw_json, created_at, updated_at)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,coalesce(%s::timestamptz, now()),coalesce(%s::timestamptz, now()))
            on conflict (id) do update set label=excluded.label, node_type=excluded.node_type, content=excluded.content, state=excluded.state, motor_ia_origen=excluded.motor_ia_origen, visible=excluded.visible, confidence=excluded.confidence, raw_json=excluded.raw_json, updated_at=excluded.updated_at
            """,
            (n.get("id"), s["id"], actor_id, n.get("label") or "", n.get("node_type") or "ambiguo", n.get("content") or n.get("description"), n.get("state"), n.get("generated_by") or n.get("motor_ia_origen"), (n.get("source_entry_ids") or [None])[0] if isinstance(n.get("source_entry_ids"), list) else n.get("source_entry_id"), bool(n.get("visible", True)), n.get("confidence"), Json(n), parse_pg_time(n.get("created_at")), parse_pg_time(n.get("updated_at"))),
        )


def pg_upsert_frameworks(cur):
    for framework in FRAMEWORKS.values():
        cur.execute(
            """
            insert into frameworks(id, name, version, description, configuration, created_at, updated_at)
            values (%s,%s,%s,%s,%s,now(),now())
            on conflict (id) do update set name=excluded.name, version=excluded.version, description=excluded.description, configuration=excluded.configuration, updated_at=now()
            """,
            (framework.get("id"), framework.get("name"), framework.get("version"), framework.get("description"), Json(framework)),
        )


def pg_insert_analysis_readings(cur, s):
    for reading in s.get("analysis_readings", []) or []:
        cur.execute(
            """
            insert into analysis_readings(id, caso_id, framework_id, framework_version, title, status, prompt_version, maturation_state, minimum_next_step, decantation, traceability, raw_json, created_at, updated_at)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,coalesce(%s::timestamptz, now()),coalesce(%s::timestamptz, now()))
            on conflict (id) do update set framework_id=excluded.framework_id, framework_version=excluded.framework_version, title=excluded.title, status=excluded.status, prompt_version=excluded.prompt_version, maturation_state=excluded.maturation_state, minimum_next_step=excluded.minimum_next_step, decantation=excluded.decantation, traceability=excluded.traceability, raw_json=excluded.raw_json, updated_at=excluded.updated_at
            """,
            (
                reading.get("id"),
                s["id"],
                reading.get("framework_id") or DEFAULT_FRAMEWORK_ID,
                reading.get("framework_version"),
                reading.get("title") or reading.get("framework_name"),
                reading.get("status") or "no_iniciada",
                reading.get("prompt_version"),
                reading.get("maturation_state"),
                reading.get("minimum_next_step"),
                Json(reading.get("decantation") or {}),
                Json(reading.get("traceability") or {}),
                Json(reading),
                parse_pg_time(reading.get("created_at")),
                parse_pg_time(reading.get("updated_at")),
            ),
        )


def pg_refresh_derived_relations(cur, s):
    derived = derive_relation_walks(s)
    cur.execute("delete from caminos_relacionales where caso_id=%s", (s["id"],))
    cur.execute("delete from confluencias_relacionales where caso_id=%s", (s["id"],))
    for i, path in enumerate(derived.get("paths", []), 1):
        cur.execute(
            """
            insert into caminos_relacionales(id, caso_id, sequence, source_node_id, target_node_id, via_node_ids, relation_chain, path_text, score, generated_by, raw_json, created_at)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
            on conflict (caso_id, sequence) do update set source_node_id=excluded.source_node_id, target_node_id=excluded.target_node_id, via_node_ids=excluded.via_node_ids, relation_chain=excluded.relation_chain, path_text=excluded.path_text, score=excluded.score, generated_by=excluded.generated_by, raw_json=excluded.raw_json
            """,
            (f"{s['id']}-path-{i}", s["id"], i, path.get("source_node_id"), path.get("target_node_id"), Json(path.get("via_node_ids") or []), path.get("relation_chain"), path.get("path_text"), path.get("score"), path.get("generated_by"), Json(path)),
        )
    for i, conf in enumerate(derived.get("confluences", []), 1):
        cur.execute(
            """
            insert into confluencias_relacionales(id, caso_id, sequence, node_a_id, node_b_id, meeting_node_id, description, score, generated_by, raw_json, created_at)
            values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
            on conflict (caso_id, sequence) do update set node_a_id=excluded.node_a_id, node_b_id=excluded.node_b_id, meeting_node_id=excluded.meeting_node_id, description=excluded.description, score=excluded.score, generated_by=excluded.generated_by, raw_json=excluded.raw_json
            """,
            (f"{s['id']}-confluence-{i}", s["id"], i, conf.get("node_a_id"), conf.get("node_b_id"), conf.get("meeting_node_id"), conf.get("description"), conf.get("score"), conf.get("generated_by"), Json(conf)),
        )
    return derived

def pg_get_derived_relations(sid):
    if not pg_enabled():
        return None
    pg_init_schema()
    with pg_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("select path_text, relation_chain, score, generated_by, raw_json from caminos_relacionales where caso_id=%s order by score desc, sequence asc limit 30", (sid,))
        paths = [dict(row) for row in cur.fetchall()]
        for path in paths:
            if path.get("score") is not None:
                path["score"] = float(path["score"])
        cur.execute("select description, score, generated_by, raw_json from confluencias_relacionales where caso_id=%s order by score desc, sequence asc limit 24", (sid,))
        confluences = [dict(row) for row in cur.fetchall()]
        for conf in confluences:
            if conf.get("score") is not None:
                conf["score"] = float(conf["score"])
    return {"paths": repair_encoding(paths), "confluences": repair_encoding(confluences)}

def db_derived_relations(s):
    sid = s.get("id") if isinstance(s, dict) else s
    if pg_enabled() and sid:
        try:
            derived = pg_get_derived_relations(sid)
            if derived and (derived.get("paths") or derived.get("confluences")):
                return derived
        except Exception:
            if POSTGRES_REQUIRED:
                raise
    if isinstance(s, dict):
        return derive_relation_walks(s)
    return {"paths": [], "confluences": []}

def pg_save_situation(s):
    pg_init_schema()
    original_situation = s
    s = repair_encoding(s)
    score, label = maturity_for_pg(s)
    first_entry = (s.get("entries") or [{}])[0]
    expected_revision = int(s.get("_revision") or 0)
    with pg_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("select revision from casos where id=%s for update", (s["id"],))
            current = cur.fetchone()
            if current and current[0] != expected_revision:
                raise pg_storage.ConcurrentUpdateError("La situación cambió durante esta operación")
            if not current and expected_revision:
                raise pg_storage.ConcurrentUpdateError("La situación ya no existe")
            new_revision = expected_revision + 1
            payload = {**s, "_revision": new_revision}
            values = (
                s["id"], s.get("title") or "Situación", first_entry.get("raw_text") or "",
                first_entry.get("anonymized_text"), s.get("status") or "viva", score,
                label, Json(s.get("metadata") or {}), Json(payload),
                parse_pg_time(s.get("created_at")), parse_pg_time(s.get("updated_at")),
            )
            if current:
                cur.execute(
                    """
                    update casos set title=%s, relato_original=%s, relato_anonimizado=%s,
                        estado=%s, indice_madurez=%s, maturity_label=%s, metadata=%s,
                        raw_json=%s, updated_at=coalesce(%s::timestamptz, now()), revision=%s
                    where id=%s
                    """,
                    (*values[1:9], values[10], new_revision, s["id"]),
                )
            else:
                cur.execute(
                    """
                    insert into casos(id, user_id, title, relato_original, relato_anonimizado,
                        estado, indice_madurez, maturity_label, metadata, raw_json, created_at,
                        updated_at, revision)
                    values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                        coalesce(%s::timestamptz, now()),coalesce(%s::timestamptz, now()),%s)
                    on conflict (id) do nothing
                    """,
                    (values[0], s.get("owner_id") or accounts.ADMIN_ID, *values[1:], new_revision),
                )
                if cur.rowcount != 1:
                    raise pg_storage.ConcurrentUpdateError("La situación se creó en paralelo")
            for table in ["caminos_relacionales", "confluencias_relacionales", "posturas", "ai_process_steps", "exportaciones", "movimientos_minimos", "fuerzas", "afirmaciones", "ai_runs", "analysis_readings", "conexiones_mapa", "nodos_mapa", "actores", "entradas", "evolucion_temporal"]:
                cur.execute(f"delete from {table} where caso_id=%s", (s["id"],))
            pg_upsert_frameworks(cur)
            pg_insert_analysis_readings(cur, s)
            for e in s.get("entries", []):
                cur.execute(
                    """
                    insert into entradas(id, caso_id, raw_text, anonymized_text, assistant_text, change_summary, entry_type, extracted_changes, created_at)
                    values (%s,%s,%s,%s,%s,%s,%s,%s,coalesce(%s::timestamptz, now()))
                    """,
                    (e.get("id"), s["id"], e.get("raw_text") or "", e.get("anonymized_text"), e.get("assistant_text"), e.get("change_summary"), e.get("entry_type") or "cambio", Json(e.get("extracted_changes") or {}), parse_pg_time(e.get("created_at"))),
                )
            pg_insert_actor_nodes(cur, s)
            node_ids = {n.get("id") for n in s.get("nodes", [])}
            for c in s.get("connections", []):
                if c.get("source_node_id") in node_ids and c.get("target_node_id") in node_ids and c.get("source_node_id") != c.get("target_node_id"):
                    cur.execute(
                        """
                        insert into conexiones_mapa(id, caso_id, source_node_id, target_node_id, relation_type, description, state, confidence, motor_ia_origen, raw_json, created_at)
                        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,coalesce(%s::timestamptz, now()))
                        """,
                        (c.get("id"), s["id"], c.get("source_node_id"), c.get("target_node_id"), c.get("relation_type") or "podria_vincularse_con", c.get("description"), c.get("state"), c.get("confidence"), c.get("generated_by") or c.get("motor_ia_origen"), Json(c), parse_pg_time(c.get("created_at"))),
                    )
            for run in s.get("ai_lens_runs", []):
                cur.execute(
                    """
                    insert into ai_runs(id, caso_id, reading_id, framework_id, framework_version, entry_id, provider, model, role, lens_type, prompt_version, input_anonymized, output, raw_response, fallback_used, error, raw_json, created_at)
                    values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,coalesce(%s::timestamptz, now()))
                    """,
                    (run.get("id") or nid(10), s["id"], run.get("reading_id"), run.get("framework_id"), run.get("framework_version"), run.get("entry_id"), run.get("provider") or "unknown", run.get("model") or "", run.get("role") or run.get("lens_type") or "unknown", run.get("lens_type") or run.get("role") or "unknown", run.get("prompt_version") or PROMPT_VERSION, Json(run.get("input_anonymized") or {}), Json(run.get("output") or {}), run.get("raw_response"), bool(run.get("fallback_used", False)), run.get("error"), Json(run), parse_pg_time(run.get("created_at"))),
                )
            for i, step in enumerate(ai_process_steps(s), 1):
                cur.execute(
                    """
                    insert into ai_process_steps(id, caso_id, sequence, agent_label, action, adds, handoff, raw_json, created_at)
                    values (%s,%s,%s,%s,%s,%s,%s,%s,now())
                    on conflict (caso_id, sequence) do update set agent_label=excluded.agent_label, action=excluded.action, adds=excluded.adds, handoff=excluded.handoff, raw_json=excluded.raw_json
                    """,
                    (nid(10), s["id"], i, step.get("agent") or "IA", step.get("action") or "recorre", step.get("main_finding") or step.get("adds"), step.get("priority_question") or step.get("handoff"), Json(step)),
                )
            for i, claim in enumerate(context_claims(s), 1):
                cat = (claim.get("category") or "missing").lower()
                if cat == "unknown":
                    cat = "missing"
                if cat not in {"evidence", "assumption", "hypothesis", "condition", "missing"}:
                    cat = "missing"
                cur.execute(
                    """
                    insert into afirmaciones(id, caso_id, element, statement, epistemic_category, evidence_source, confidence, raw_json, created_at, updated_at)
                    values (%s,%s,%s,%s,%s,%s,%s,%s,now(),now())
                    """,
                    (claim.get("id") or f"{s['id']}-claim-{i}", s["id"], claim.get("element"), claim.get("claim") or claim.get("statement") or "", cat, claim.get("source") or claim.get("evidence_source"), claim.get("confidence"), Json(claim)),
                )
            for i, force in enumerate(s.get("layer_views", []), 1):
                cur.execute(
                    """
                    insert into fuerzas(id, caso_id, reading_id, label, layer, role, direction, intensity, strengthens_if, weakens_if, evidence, raw_json, created_at)
                    values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())
                    """,
                    (force.get("id") or f"{s['id']}-force-{i}", s["id"], s.get("active_reading_id"), force.get("label") or force.get("layer") or "Fuerza", force.get("layer"), force.get("role"), force.get("direction"), safe_float(force.get("intensity"), None), force.get("strengthens_if"), force.get("weakens_if"), force.get("evidence"), Json(force)),
                )
            for i, move in enumerate((latest_integration(s).get("leverage_moves") or []), 1):
                if isinstance(move, dict):
                    cur.execute(
                        """
                        insert into movimientos_minimos(id, caso_id, reading_id, label, purpose, information_generated, cost_score, time_score, risk_score, reversibility_score, status, evidence_generated, raw_json, created_at, updated_at)
                        values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now(),now())
                        """,
                        (move.get("id") or f"{s['id']}-move-{i}", s["id"], s.get("active_reading_id"), move.get("label") or "Movimiento", move.get("purpose"), move.get("information_generated"), move.get("cost_score"), move.get("time_score"), move.get("risk_score"), move.get("reversibility_score"), move.get("status") or "disponible", move.get("evidence_generated"), Json(move)),
                    )
                else:
                    cur.execute("insert into movimientos_minimos(id, caso_id, label, status, raw_json, created_at, updated_at) values (%s,%s,%s,'disponible',%s,now(),now())", (f"{s['id']}-move-{i}", s["id"], str(move), Json({"label": str(move)})))
            for i, snap in enumerate(s.get("snapshots", []), 1):
                cur.execute("insert into evolucion_temporal(id, caso_id, entry_id, stage_label, raw_json, created_at) values (%s,%s,%s,%s,%s,now())", (snap.get("id") or f"{s['id']}-snapshot-{i}", s["id"], snap.get("entry_id"), snap.get("stage_label") or f"snapshot {i}", Json(snap)))
            pg_refresh_derived_relations(cur, s)
    s["_revision"] = new_revision
    original_situation["_revision"] = new_revision
    return True

def require_postgres_available():
    if POSTGRES_REQUIRED and not pg_enabled():
        raise RuntimeError("POSTGRES_REQUIRED=1 but Postgres is not configured or psycopg2 is unavailable")


def db_list_situations():
    require_postgres_available()
    if pg_enabled():
        try:
            return pg_list_situations()
        except Exception:
            if POSTGRES_REQUIRED:
                raise
    return None

def db_load_situation(sid):
    require_postgres_available()
    if pg_enabled():
        try:
            return pg_load_situation(sid)
        except Exception:
            if POSTGRES_REQUIRED:
                raise
    return None

def db_save_situation(s):
    require_postgres_available()
    if pg_enabled():
        try:
            return pg_save_situation(s)
        except Exception as exc:
            if POSTGRES_REQUIRED or isinstance(exc, pg_storage.ConcurrentUpdateError):
                raise
    return False


def quality_monitor_report(runs, days=30):
    providers = {}
    reason_totals = {}
    recent_rejections = []
    totals = {"runs": 0, "evaluated": 0, "accepted": 0, "rejected": 0, "partial_discards": 0, "fallbacks": 0, "discarded_nodes": 0, "discarded_connections": 0, "discarded_planes": 0}
    for raw_run in runs or []:
        run = dict(raw_run) if isinstance(raw_run, dict) else {}
        provider = str(run.get("provider") or "unknown").lower()
        stats = providers.setdefault(provider, {"provider": provider, "runs": 0, "evaluated": 0, "accepted": 0, "rejected": 0, "partial_discards": 0, "fallbacks": 0, "discarded": {"nodes": 0, "connections": 0, "planes": 0}, "reasons": {}})
        totals["runs"] += 1
        stats["runs"] += 1
        if run.get("fallback_used"):
            totals["fallbacks"] += 1
            stats["fallbacks"] += 1
        output = run.get("output") or {}
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except Exception:
                output = {}
        quality = output.get("_quality_gate") if isinstance(output, dict) else None
        if not isinstance(quality, dict):
            continue
        totals["evaluated"] += 1
        stats["evaluated"] += 1
        rejected = bool(quality.get("rejected"))
        status_key = "rejected" if rejected else "accepted"
        totals[status_key] += 1
        stats[status_key] += 1
        discarded = quality.get("discarded") or {}
        discarded_count = 0
        for key in ("nodes", "connections", "planes"):
            try:
                count = max(0, int(discarded.get(key) or 0))
            except (TypeError, ValueError):
                count = 0
            stats["discarded"][key] += count
            totals[f"discarded_{key}"] += count
            discarded_count += count
        if discarded_count and not rejected:
            totals["partial_discards"] += 1
            stats["partial_discards"] += 1
        reasons = quality.get("reasons") or []
        if not isinstance(reasons, list):
            reasons = [reasons]
        for reason in reasons:
            reason = str(reason or "sin_motivo").strip()[:80]
            if reason:
                reason_totals[reason] = reason_totals.get(reason, 0) + 1
                stats["reasons"][reason] = stats["reasons"].get(reason, 0) + 1
        if rejected and len(recent_rejections) < 30:
            created_at = run.get("created_at")
            if hasattr(created_at, "isoformat"):
                created_at = created_at.isoformat()
            recent_rejections.append({"created_at": created_at or "", "provider": provider, "lens_type": run.get("lens_type") or run.get("role") or "lectura", "reasons": reasons})
    for stats in providers.values():
        stats["rejection_rate"] = round(stats["rejected"] * 100 / stats["evaluated"], 1) if stats["evaluated"] else 0.0
    totals["rejection_rate"] = round(totals["rejected"] * 100 / totals["evaluated"], 1) if totals["evaluated"] else 0.0
    return {
        "period_days": days,
        "generated_at": now(),
        "totals": totals,
        "providers": sorted(providers.values(), key=lambda item: (-item["rejected"], -item["evaluated"], item["provider"])),
        "reasons": [{"reason": reason, "count": count} for reason, count in sorted(reason_totals.items(), key=lambda item: (-item[1], item[0]))],
        "recent_rejections": recent_rejections,
    }


def quality_monitor_data(days=30, limit=5000):
    days = max(1, min(365, int(days or 30)))
    limit = max(1, min(10000, int(limit or 5000)))
    runs = []
    if pg_enabled():
        pg_init_schema()
        with pg_conn() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "select provider, lens_type, role, output, fallback_used, error, created_at from ai_runs where created_at >= now() - (%s * interval '1 day') order by created_at desc limit %s",
                (days, limit),
            )
            runs = [dict(row) for row in cur.fetchall()]
    elif not POSTGRES_REQUIRED:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        for summary in list_json_situations(DATA):
            situation = load_json_situation(DATA, summary.get("id")) or {}
            for run in situation.get("ai_lens_runs", []):
                created = parse_pg_time(run.get("created_at"))
                if created is None or created >= cutoff:
                    runs.append(run)
        runs = runs[:limit]
    return quality_monitor_report(runs, days=days)

def db_authenticate(username, password):
    require_postgres_available()
    if pg_enabled():
        return accounts.authenticate(username, password)
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        return {"id": accounts.ADMIN_ID, "username": username, "role": "admin", "is_active": True}
    return None

def prepare_situation_readings_for_persistence(s):
    ensure_analysis_readings(s)
    sync_situation_from_active_reading(s)
    sync_active_reading_from_situation(s)
    return s


def migrate_json_files_to_postgres():
    if not pg_enabled():
        return {"enabled": False, "migrated": 0, "errors": []}
    pg_init_schema()
    migrated, errors = 0, []
    for p in DATA.glob("*.json"):
        try:
            obj = repair_encoding(json.loads(p.read_text(encoding="utf-8")))
            if obj.get("entity") == "situation":
                pg_save_situation(prepare_situation_readings_for_persistence(obj))
                migrated += 1
        except Exception as exc:
            errors.append({"file": str(p), "error": str(exc)})
    return {"enabled": True, "migrated": migrated, "errors": errors}


def backfill_postgres_analysis_readings():
    if not pg_enabled():
        return {"enabled": False, "processed": 0, "errors": []}
    pg_init_schema()
    processed, errors = 0, []
    for item in pg_list_situations():
        try:
            if item.get("entity") != "situation":
                continue
            pg_save_situation(prepare_situation_readings_for_persistence(item))
            processed += 1
        except Exception as exc:
            errors.append({"id": item.get("id"), "title": item.get("title"), "error": str(exc)})
    return {"enabled": True, "processed": processed, "errors": errors}


def active_reading(s):
    ensure_analysis_readings(s)
    rid = s.get("active_reading_id")
    return next((r for r in s.get("analysis_readings", []) if r.get("id") == rid), s["analysis_readings"][0])


def active_framework(s):
    return get_framework(active_reading(s).get("framework_id"))


def framework_doctrine(s):
    return active_framework(s).get("doctrine") or DOCTRINE


def framework_force_catalog(s):
    return active_framework(s).get("force_catalog") or FORCE_CATALOG


def sync_situation_from_active_reading(s):
    reading = active_reading(s)
    for key in READING_RESULT_KEYS:
        s[key] = deepcopy(reading.get(key, [] if key not in {"current_maturity_state", "method_step"} else ({} if key == "current_maturity_state" else "contar")))
    return reading


def sync_active_reading_from_situation(s):
    reading = active_reading(s)
    for key in READING_RESULT_KEYS:
        reading[key] = deepcopy(s.get(key, [] if key not in {"current_maturity_state", "method_step"} else ({} if key == "current_maturity_state" else "contar")))
    dec = decantation_state(s)
    reading["decantation"] = dec
    reading["maturation_state"] = dec.get("status") or reading.get("maturation_state")
    reading["minimum_next_step"] = dec.get("minimum_next_step") or reading.get("minimum_next_step", "")
    if reading.get("ai_lens_runs") or reading.get("layer_views") or reading.get("lens_cycles"):
        reading["status"] = "en_desarrollo"
    reading["updated_at"] = now()
    return reading


def path_for(sid):
    return json_path_for(DATA, sid)


def viewer():
    """La cuenta que está haciendo el pedido, o None fuera de un pedido autenticado."""
    if not has_request_context() or not session.get("logged_in"):
        return None
    if "viewer" not in g:
        # Las sesiones abiertas antes de que hubiera cuentas son de administración.
        user_id = session.get("user_id", accounts.ADMIN_ID)
        if pg_enabled():
            g.viewer = accounts.get_user(user_id)
        else:
            g.viewer = {"id": user_id, "username": ADMIN_USERNAME, "is_active": True,
                        "role": "admin" if user_id == accounts.ADMIN_ID else "user"}
    return g.viewer


def list_situations():
    user = viewer()
    if user and pg_enabled():
        return accounts.list_owned_situations(user["id"])
    db_items = db_list_situations()
    items = db_items if db_items is not None else list_json_situations(DATA)
    if user:
        items = [item for item in items if (item.get("owner_id") or accounts.ADMIN_ID) == user["id"]]
    return items


def situation_owner(sid):
    if pg_enabled():
        return accounts.case_owner(sid)
    try:
        stored = db_load_situation(sid) or load_json_situation(DATA, sid)
    except NotFound:
        return None
    return (stored.get("owner_id") or accounts.ADMIN_ID) if stored else None


def normalize_stored_layers(s):
    """Las claves de plano son identificadores: vuelven a su forma canónica (p. ej. «maduracion»).

    Antes, la reparación de tildes al guardar convertía «maduracion» en «maduración» y el plano
    aparecía dos veces en la lista. Esto corrige los casos ya guardados al cargarlos.
    """
    containers = [s] + [r for r in s.get("analysis_readings", []) or [] if isinstance(r, dict)]
    for container in containers:
        for key in ("layer_views", "plane_preferences"):
            for item in container.get(key, []) or []:
                if isinstance(item, dict) and isinstance(item.get("layer"), str):
                    item["layer"] = normalize_layer_name(item["layer"])
    for entry in s.get("entries", []) or []:
        for force in (entry.get("active_forces") or []) if isinstance(entry, dict) else []:
            if isinstance(force, dict) and isinstance(force.get("layer"), str):
                force["layer"] = normalize_layer_name(force["layer"])
    return s


def load_situation(sid):
    db_item = db_load_situation(sid)
    s = db_item if db_item is not None else load_json_situation(DATA, sid)
    if s is not None:
        normalize_stored_layers(s)
        ensure_analysis_readings(s)
        sync_situation_from_active_reading(s)
    return s


def save_situation(s):
    original_situation = s
    ensure_analysis_readings(s)
    sync_active_reading_from_situation(s)
    s = prepare_situation_for_save(s)
    if db_save_situation(s):
        if "_revision" in s:
            original_situation["_revision"] = s["_revision"]
        return
    if POSTGRES_REQUIRED:
        raise RuntimeError("Postgres is required; refusing to write JSON fallback")
    write_json_situation(DATA, s)

def node_id_by_label_contains(s, text):
    text = (text or "").lower()
    for n in s.get("nodes", []):
        if text in (n.get("label") or "").lower():
            return n.get("id")
    return None

def add_disposition_connection(s, source_contains, target_contains, relation_type, description):
    src = node_id_by_label_contains(s, source_contains)
    tgt = node_id_by_label_contains(s, target_contains)
    if not src or not tgt or src == tgt:
        return False
    for c in s.get("connections", []):
        if c.get("source_node_id") == src and c.get("target_node_id") == tgt and c.get("relation_type") == relation_type:
            return False
    relation_type = inferred_relation_type(relation_type, description) or relation_type
    s.setdefault("connections", []).append({
        "id": nid(10),
        "situation_id": s["id"],
        "source_node_id": src,
        "target_node_id": tgt,
        "relation_type": relation_type,
        "description": description,
        "state": "emergente",
        "confidence": 0.72,
        "created_at": now(),
        "updated_at": now(),
        "source_entry_ids": [],
    })
    return True

def build_initial_disposition(s):
    if len(s.get("nodes", [])) < 2:
        return 0
    for c in s.get("connections", []):
        if c.get("relation_type") == "podria_vincularse_con":
            c["state"] = c.get("state") or "incierto"
    question = "Que vinculos ya estan afirmados por el relato y cuales necesitan verificarse antes de agregarlos al mapa?"
    add_suggested_question(s, question)
    # El paso de disposicion no inventa relaciones: solo prepara el mapa para revisar vinculos.
    return 0

def graph_payload(s):
    normalize_existing_nodes(s)
    normalize_existing_connections(s)
    derived = db_derived_relations(s)
    return {
        "nodes": s.get("nodes", []),
        "connections": s.get("connections", []),
        "entries": s.get("entries", []),
        "snapshots": s.get("snapshots", []),
        "layer_views": s.get("layer_views", []),
        "layer_integrations": s.get("layer_integrations", []),
        "derived_paths": derived.get("paths", []),
        "relational_confluences": derived.get("confluences", []),
    }


def csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


@app.context_processor
def inject_csrf_token():
    return {"csrf_token": csrf_token}


@app.before_request
def csrf_protect():
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        expected = session.get("_csrf_token")
        submitted = request.form.get("_csrf_token") or request.headers.get("X-CSRF-Token")
        if not expected or not submitted or not secrets.compare_digest(expected, submitted):
            abort(400)


def case_lock_key(sid):
    digest = hashlib.sha256(("despleg.ar:caso:" + sid).encode("utf-8")).digest()[:8]
    return int.from_bytes(digest, "big", signed=True)


def open_case_lock(sid):
    connection = pg_conn()
    try:
        connection.autocommit = True
        with connection.cursor() as cur:
            cur.execute("set lock_timeout to '30s'")
            cur.execute("select pg_advisory_lock(%s)", (case_lock_key(sid),))
        return connection
    except Exception as exc:
        connection.close()
        if getattr(exc, "pgcode", None) == "55P03":
            raise pg_storage.ConcurrentUpdateError("La situación está ocupada") from exc
        raise


@app.before_request
def guard_access():
    """Cuenta activa y, en las rutas de una situación, solo quien es su dueño."""
    if request.endpoint == "static" or not session.get("logged_in"):
        return None
    user = viewer()
    stale = pg_enabled() and ("user_id" not in session
                              or (user or {}).get("session_version") != session.get("session_version"))
    if not user or not user.get("is_active") or stale:
        session.clear()
        return redirect(url_for("login"))
    sid = (request.view_args or {}).get("sid")
    if sid:
        owner = situation_owner(sid)
        if owner != user["id"] and (owner is not None or pg_enabled()):
            abort(404)
    return None


@app.context_processor
def inject_current_user():
    return {"current_user": viewer()}


app.jinja_env.globals["tensiones_de"] = tensiones


@app.before_request
def limit_ai_use():
    if not session.get("logged_in") or not pg_enabled():
        return None
    endpoint = request.endpoint
    if endpoint == "transcribe_audio":
        user = viewer()
        if user["role"] != "admin" and not ai_limits.take_transcription(user["id"]):
            return {"error": "limite_diario"}, 429
        return None
    if endpoint not in ai_limits.AI_ENDPOINTS:
        return None
    if endpoint == "update_planes_route" and not request.form.get("run_ai"):
        return None
    user = viewer()
    if user["role"] != "admin" and ai_limits.calls_exhausted(user["id"]):
        return "Llegaste al límite diario de análisis con IA. Lo que escribiste queda guardado; probá de nuevo mañana.", 429
    return None


@app.before_request
def lock_situation_mutations():
    if request.method != "POST" or not session.get("logged_in") or not pg_enabled():
        return
    sid = (request.view_args or {}).get("sid")
    if not sid:
        return
    g.case_lock_connection = open_case_lock(sid)


@app.teardown_request
def release_situation_lock(error=None):
    connection = getattr(g, "case_lock_connection", None)
    if connection is not None:
        connection.close()


@app.errorhandler(pg_storage.ConcurrentUpdateError)
def stale_situation_response(error):
    return "La situación cambió mientras se guardaba. Recargá la página e intentá de nuevo.", 409


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)")
    return response

def login_required(fn):
    def wrapper(*a, **kw):
        if not session.get("logged_in"):
            return redirect(url_for("login", next=request.path))
        return fn(*a, **kw)
    wrapper.__name__ = fn.__name__
    return wrapper


def model_name(provider):
    """Nombre del modelo que responde por cada proveedor, para dejarlo registrado."""
    variable, por_defecto = {"openai": ("OPENAI_MODEL", "gpt-4.1-mini"), "claude": ("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
                             "gemini": ("GEMINI_MODEL", "gemini-2.0-flash"), "local": ("OLLAMA_MODEL", "")}.get(provider, ("", ""))
    return os.getenv(variable, por_defecto) if variable else ""

def call_ai(system, user, fallback, provider="openai", lens_type="lectura", situation=None, entry_id=None, temperature=0.25):
    if lens_type.startswith(('capa_', 'expansion_capa_')):
        requested_layer = lens_type.split('capa_', 1)[1]
        system += '\nRespuesta breve y completa: devolvé un objeto JSON, nunca una lista ni Markdown. Incluí layer_views con una sola vista y el campo layer exactamente igual a ' + requested_layer + '. Usá hasta dos elementos por lista y frases breves. nodes y connections pueden estar vacíos. No omitas force, manifestations, interest ni leverage.'
    system, user, review_ids = reviewed_prompt(system + '\n\n' + QUALITY_POLICY, user, situation)
    provider = choice(provider, PROVIDERS, "openai")
    system, user, reponer = ocultar_para_envio(system, user)
    raw, err, ok = "", "", False
    try:
        if provider == "openai" and OpenAI and os.getenv("OPENAI_API_KEY"):
            c = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=45)
            r = c.responses.create(model=os.getenv("OPENAI_MODEL","gpt-4.1-mini"), input=[{"role":"system","content":system},{"role":"user","content":user}], temperature=temperature, store=False)
            raw = r.output_text
        elif provider == "claude" and anthropic and os.getenv("ANTHROPIC_API_KEY"):
            c = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"), timeout=60)
            r = c.messages.create(model=os.getenv("ANTHROPIC_MODEL","claude-3-5-haiku-latest"), system=system, messages=[{"role":"user","content":user}], max_tokens=6000, temperature=temperature)
            raw = "\n".join(getattr(b, "text", "") for b in r.content)
            if getattr(r, "stop_reason", None) == "max_tokens":
                raise ValueError("Respuesta truncada por límite de salida.")
        elif provider == "gemini" and genai and os.getenv("GEMINI_API_KEY"):
            c = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
            cfg = genai_types.GenerateContentConfig(temperature=temperature) if genai_types else None
            r = c.models.generate_content(model=os.getenv("GEMINI_MODEL","gemini-2.0-flash"), contents=f"{system}\n\n{user}", config=cfg)
            raw = getattr(r, "text", "") or ""
        elif provider == "local" and os.getenv("OLLAMA_BASE_URL"):
            payload = {"prompt": f"{system}\n\n{user}\n\nDevolve solo JSON valido.", "stream": False, "format": "json", "options": {"temperature": temperature}}
            req = urllib.request.Request(os.getenv("OLLAMA_BASE_URL").rstrip("/") + "/api/generate", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=float(os.getenv("OLLAMA_TIMEOUT", "90"))) as resp:
                raw = json.loads(resp.read().decode("utf-8")).get("response", "")
        else:
            raise RuntimeError(f"{provider} no configurado")
        raw = reponer(raw or "")
        parsed = parse_json(raw)
        ok = isinstance(parsed, dict) and bool(parsed)
        result = normalize_plane_payload(parsed, normalize_layer_name) if ok else deepcopy(fallback)
        if not ok:
            err = "Respuesta malformada; se uso fallback."
    except Exception as exc:
        result, err = deepcopy(fallback), str(exc)[:240]
    if ok and isinstance(result, dict) and situation is not None:
        current_entry = next((e for e in situation.get("entries", []) if e.get("id") == entry_id), None)
        expected_layer = ""
        if lens_type.startswith("expansion_capa_"):
            expected_layer = lens_type[len("expansion_capa_"):]
        elif lens_type.startswith("capa_"):
            expected_layer = lens_type[len("capa_"):]
        result, quality = semantic_quality_gate(
            situation,
            result,
            current_entry=current_entry,
            expected_layer=expected_layer,
            lens_type=lens_type,
        )
        if quality.get("rejected"):
            result = deepcopy(fallback)
            result["_quality_gate"] = quality
            ok = False
            err = "Salida rechazada por control semantico: " + ", ".join(quality.get("reasons") or ["sin anclaje suficiente"])
    result = proposed_movements(result)
    if isinstance(result, dict):
        result["_engine_ok"], result["_engine_used"] = ok, provider
        if err:
            result["_engine_error"] = err
    if situation is not None:
        reading = active_reading(situation)
        framework = get_framework(reading.get("framework_id"))
        situation.setdefault("ai_lens_runs", []).append({"id": nid(10), "situation_id": situation["id"], "reading_id": reading.get("id"), "framework_id": framework.get("id"), "framework_version": framework.get("version"), "entry_id": entry_id, "provider": provider, "model": model_name(provider), "role": lens_type, "lens_type": lens_type, "prompt_version": framework.get("prompt_version") or PROMPT_VERSION, "human_review_ids": review_ids, "prompt": {"system": system[:1200], "user": user[:2000]}, "output": result, "raw_response": raw[:4000], "error": err, "fallback_used": not ok, "created_at": now()})
    return result

def provider_for(s, offset=0):
    providers = configured_providers()
    return providers[(len(s.get("ai_lens_runs", [])) + offset) % len(providers)]


def configured_providers():
    disabled = {
        item.strip().lower()
        for item in os.getenv("DISABLED_AI_PROVIDERS", "").split(",")
        if item.strip()
    }
    configured = {
        "openai": bool(OpenAI and os.getenv("OPENAI_API_KEY")),
        "claude": bool(anthropic and os.getenv("ANTHROPIC_API_KEY")),
        "gemini": bool(genai and os.getenv("GEMINI_API_KEY")),
        "local": bool(os.getenv("OLLAMA_BASE_URL")),
    }
    available = [provider for provider in PROVIDERS if configured.get(provider) and provider not in disabled]
    if available:
        return available
    fallback = [provider for provider in PROVIDERS if provider not in disabled]
    return fallback or ["openai"]


def provider_at(index=0):
    providers = configured_providers()
    return providers[index % len(providers)]


def applied_orientation_contrast(s):
    """Translate the framework contrast into the current situation."""
    framework = active_framework(s)
    if not framework.get("orientation_contrast"):
        return {}
    integration = latest_integration(s) or {}
    moves = integration.get("leverage_moves") or []
    questions = integration.get("research_questions") or s.get("suggested_questions") or []
    forces = [v for v in s.get("layer_views", []) if isinstance(v, dict)]
    first_move = _brief_item_text(moves[0]) if moves else ""
    first_question = _brief_item_text(questions[0]) if questions else ""
    active_forces = [
        pretty_text(v.get("force") or v.get("label") or v.get("layer") or "")
        for v in forces[:4]
        if v.get("force") or v.get("label") or v.get("layer")
    ]
    condition_candidates = []
    for view in forces:
        for item in view.get("conditions_to_develop") or []:
            text = _brief_item_text(item)
            if text:
                condition_candidates.append(text)
        if view.get("research_focus"):
            condition_candidates.append(pretty_text(view.get("research_focus")))
    conditions = condition_candidates[:4]
    missing = [_brief_item_text(q) for q in questions[:4] if _brief_item_text(q)]
    if not missing:
        missing = [
            "Voces o datos que todavia pueden cambiar la lectura.",
            "Condiciones concretas antes de pasar de analisis a intervencion.",
        ]
    return {
        "western": {
            "label": "Lectura de plan",
            "focus": "Ordena la escena como decision, objetivo, alternativa y ejecucion.",
            "question": first_question or "Que decision conviene tomar y con que criterio?",
            "risk": "Puede cerrar demasiado pronto la situacion si faltan voces, datos o condiciones.",
        },
        "potential": {
            "label": "Lectura de potencial",
            "focus": "Lee fuerzas, indicios y condiciones de maduracion antes de forzar una decision.",
            "question": "Que esta madurando en la situacion y que conviene secundar?",
            "move": first_move or "Registrar un dato nuevo, una conversacion o un cambio observable.",
        },
        "forces": active_forces,
        "conditions": conditions,
        "missing": missing,
    }


def movement_dual_readings(ctx):
    out = []
    for move in (ctx.get("movements") or [])[:6]:
        label = _brief_item_text(move) or "Movimiento minimo"
        purpose = pretty_text(move.get("purpose") or move.get("description") or "") if isinstance(move, dict) else ""
        information = pretty_text(move.get("information_generated") or "") if isinstance(move, dict) else ""
        out.append({
            "label": label,
            "purpose": purpose,
            "information": information,
            "western": purpose or "Resolver una parte operativa de la decision y reducir incertidumbre practica.",
            "potential": information or "Crear condiciones, producir indicios y aprender sin cerrar prematuramente la escena.",
        })
    return out


def memory_evolution(ctx):
    entries = ctx.get("entries") or []
    established = len((ctx.get("memory_summary") or {}).get("established") or [])
    to_verify = len((ctx.get("memory_summary") or {}).get("to_verify") or [])
    crossings = len(ctx.get("actor_plane_crossings") or [])
    next_move = (ctx.get("interface_summary") or {}).get("next_move") or "Registrar un cambio concreto."
    return [
        {
            "label": "Del relato a la memoria",
            "value": str(len(entries)),
            "text": "entradas acumuladas; la situacion ya no depende de una sola formulacion inicial.",
        },
        {
            "label": "Vinculos asentados",
            "value": str(established),
            "text": "relaciones que conviene retomar como base provisional, no como verdad cerrada.",
        },
        {
            "label": "Pendientes vivos",
            "value": str(to_verify),
            "text": "relaciones o afirmaciones que todavia piden fuente, conversacion o dato.",
        },
        {
            "label": "Cruces actor-plano",
            "value": str(crossings),
            "text": "puntos donde una persona, institucion u organizacion atraviesa mas de una dimension.",
        },
        {
            "label": "Hilo siguiente",
            "value": "1",
            "text": next_move,
        },
    ]

def context_package(s):
    normalize_existing_nodes(s)
    normalize_existing_connections(s)
    by = node_label_map(s)
    conns = []
    for c in s.get("connections", []):
        trace = relation_trace(c)
        conns.append({
            "source": by.get(c.get("source_node_id"), "?"),
            "target": by.get(c.get("target_node_id"), "?"),
            "relation": (c.get("relation_type") or "").replace("_", " "),
            "relation_type": c.get("relation_type"),
            "family": trace["family"],
            "description": c.get("description", ""),
            "trace": trace,
        })
    ai_roles, seen = [], set()
    for run in s.get("ai_lens_runs", [])[-20:]:
        key = (run.get("provider"), run.get("lens_type"))
        if key in seen:
            continue
        seen.add(key)
        ai_roles.append({"provider": PROVIDER_LABELS.get(run.get("provider"), run.get("provider")), "lens": (run.get("lens_type") or "").replace("_", " "), "fallback": run.get("fallback_used", False)})
    integration = latest_integration(s)
    derived = db_derived_relations(s)
    reading = active_reading(s)
    framework = get_framework(reading.get("framework_id"))
    ctx = {"title": s.get("title", "Situacion"), "entries": visible_entries(s), "nodes": s.get("nodes", []), "connections": conns, "claims": context_claims(s), "forces": s.get("layer_views", []), "plane_preferences": s.get("plane_preferences", []), "integration": integration, "movements": integration.get("leverage_moves") or [], "resources": integration.get("available_resources") or [], "research_questions": integration.get("research_questions") or s.get("suggested_questions", [])[:8], "ai_roles": ai_roles, "ai_process": ai_process_steps(s), "synergies": integration.get("synergies") or [], "maturity_details": integration.get("maturity_details") or {}, "unresolved_disagreements": integration.get("unresolved_disagreements") or [], "thresholds": integration.get("thresholds_for_prepared_purchase") or [], "traceability_explanation": integration.get("traceability_explanation") or "", "maturity": context_maturity(s), "derived_paths": derived.get("paths", []), "relational_confluences": derived.get("confluences", []), "graph_profile": context_graph_profile(s, derived), "actor_plane_crossings": actor_plane_crossings(s), "contextual_currents": contextual_currents(s), "applied_contrast": applied_orientation_contrast(s), "reading": reading, "readings": s.get("analysis_readings", []), "framework": framework, "frameworks": framework_options(), "decantation": decantation_state(s), "reading_comparison": reading_comparison(s)}
    ctx["focus_scope"] = focus_payload(s)
    ctx["human_reviews"] = active_reviews(s)
    ctx["review_labels"] = VERDICTS
    ctx["reviews_pending"] = reviews_need_processing(s)
    ctx["power_pack"] = context_power_pack(ctx)
    ctx["interface_summary"] = interface_summary(ctx)
    ctx["memory_summary"] = memory_summary(ctx)
    ctx["movement_readings"] = movement_dual_readings(ctx)
    ctx["memory_evolution"] = memory_evolution(ctx)
    return ctx


ENTRY_LABELS = {
    "relato_inicial": "Tu relato",
    "revision_humana": "Revisiones aplicadas",
    "generacion_capas": "Recorrido de planos",
    "paso_aprovechamiento": "Paso de aprovechamiento",
    "conversacion": "Mensaje",
}
SYSTEM_ENTRY_TEXTS = {
    "revision_humana": "Se aplicaron a la lectura las revisiones que guardaste.",
    "generacion_capas": "Se recorrieron con IA los planos elegidos.",
    "paso_aprovechamiento": "Se preparó el paso de aprovechamiento.",
}


@app.template_filter("entry_label")
def entry_label(e):
    """Quién aporta la entrada: la persona o un paso que dispara el sistema."""
    return ENTRY_LABELS.get((e or {}).get("entry_type"), "Tu aporte")


@app.template_filter("entry_text")
def entry_text(e):
    """Los pasos del sistema se muestran con una frase propia, no con su instrucción interna."""
    e = e or {}
    return SYSTEM_ENTRY_TEXTS.get(e.get("entry_type")) or e.get("raw_text", "")


SYSTEM_RAW_TEXTS = {
    "Revisar la interpretación actual del contexto tomando en cuenta las revisiones humanas guardadas en esta lectura.": SYSTEM_ENTRY_TEXTS["revision_humana"],
    "Recorrer los planos seleccionados del contexto.": SYSTEM_ENTRY_TEXTS["generacion_capas"],
    "Seguir desplegando planos estrategicos desde el mapa actual.": SYSTEM_ENTRY_TEXTS["generacion_capas"],
}


@app.template_filter("source_text_label")
def source_text_label(text):
    """En las comparaciones, la entrada de origen de un paso del sistema se nombra con su frase propia."""
    return SYSTEM_RAW_TEXTS.get((text or "").strip(), text or "")


def review_markdown_lines(ctx):
    reviews = ctx.get("human_reviews") or []
    if not reviews:
        return []
    lines = ["## Revisiones humanas",
             "Lo que la persona corrigió, confirmó o dejó abierto en esta lectura. Es su declaración, no una verificación externa. "
             "Ante una contradicción con el resto del documento, vale la revisión: las secciones de historial pueden conservar afirmaciones anteriores."]
    for r in reviews:
        verdict = VERDICTS.get(r.get("verdict"), r.get("verdict") or "")
        line = f"- {verdict}: «{pretty_text(r.get('statement', ''))}»"
        if r.get("note"):
            line += f". Aclaración: {pretty_text(r.get('note'))}"
        lines.append(line)
    lines.append("")
    return lines


def context_markdown(s, mode="complete"):
    ctx = context_package(s)
    maturity = ctx.get("maturity", {})
    dimensions = maturity.get("dimensions", {})
    md = ctx.get("maturity_details") or {}
    integration = ctx.get("integration") or {}

    def add_list(lines, items):
        for item in items or []:
            lines.append(f"- {item_text(item)}")

    def add_detail_list(lines, label, items):
        if not items:
            return
        lines.append(f"- {label}: {len(items)}")
        for item in items:
            lines.append(f"  - {item_text(item)}")

    def relation_line(c):
        return f"{pretty_text(c['source'])} -> {pretty_text(c['relation'])} -> {pretty_text(c['target'])}: {pretty_text(c['description'])}"

    def category_label(category):
        labels = {
            "evidence": "evidencia externa",
            "evidencia": "evidencia externa",
            "evidencia_externa": "evidencia externa",
            "dato_documentado": "dato documentado",
            "declaracion_persona": "declaración de la persona",
            "relato": "declaración de la persona",
            "inferencia_ia": "inferencia de la IA",
            "assumption": "supuesto",
            "supuesto": "supuesto",
            "hypothesis": "hipótesis a validar",
            "hipótesis": "hipótesis a validar",
            "hipotesis": "hipótesis a validar",
            "hipótesis a validar": "hipótesis a validar",
            "condition": "condición",
            "condición": "condición",
            "condicion": "condición",
            "missing": "pregunta abierta",
            "unknown": "pregunta abierta",
            "desconocido": "pregunta abierta",
            "pregunta abierta": "pregunta abierta",
        }
        return labels.get(str(category or "").lower(), pretty_text(category or "pregunta abierta"))
    def movement_detail(m):
        if not isinstance(m, dict):
            return item_text(m)
        parts = [item_text(m)]
        if m.get("purpose"):
            parts.append("Propósito: " + pretty_text(m.get("purpose")))
        if m.get("information_generated"):
            parts.append("Información que genera: " + pretty_text(m.get("information_generated")))
        if m.get("status"):
            parts.append("Estado: " + pretty_text(m.get("status")))
        return " | ".join(parts)

    lines = [
        f"# {pretty_text(ctx['title'])}", "",
        "## Resumen ejecutivo",
        "despleg.ar no entrega una respuesta final: construye un contexto recorrible para que la situación pueda desplegarse sin cerrarse antes de tiempo.",
        f"Índice orientativo de desarrollo del contexto: {maturity.get('score', 's/d')}/100 ({pretty_text(maturity.get('label', 'sin calcular'))}). No indica qué decidir ni mide verdad objetiva; indica cuán confiable, verificable y reutilizable está el contexto.",
        "Lectura provisoria: preparar condiciones antes de cerrar una decisión o movimiento. La situación mejora si aparecen datos verificables, criterios claros, costos reales, alternativas comparables y límites de riesgo.", "",
        *focus_markdown_lines(s),
        *review_markdown_lines(ctx),
        "## Lectura desde Potencial de Situación",
        "Esta lectura retoma el esquema del sitio Potencial de Situación: evaluar la situación, desarrollar el potencial y leer beneficios/intereses. Una capa se entiende como plano estratégico de lectura: allí se reconoce una fuerza en movimiento, sus manifestaciones, el interés propio frente a esa fuerza, las condiciones para aprovecharla y los movimientos mínimos posibles. No busca imponer una decisión, sino disponer mejor el contexto para que el efecto favorable pueda surgir sin forzar.",
        "### Marco conceptual aplicado",
        "El marco no es una teoría decorativa agregada al final: ordena el modo en que el contexto se construye. Del sitio Potencial de Situación toma el método práctico de evaluar, desarrollar potencial y leer intereses antes de decidir. De François Jullien toma la idea de eficacia situada: observar configuración, propensión, transformación silenciosa y ocasión, en vez de imponer un plan abstracto sobre una situación viva.",
        "En este sentido, despleg.ar no promete una decisión correcta automática. Promete una búsqueda más potente y trazable: recorrer planos, fuerzas, actores, recursos, declaraciones, inferencias, datos documentados, evidencias externas, supuestos y relaciones para saber si conviene actuar, esperar, investigar o preparar condiciones.",
        "### 1. Evaluar la situación",
        "Comprender la lógica interna, los tiempos, las propensiones y los indicios mínimos. En este caso, el movimiento posible no aparece como decisión cerrada: debe leerse a partir de actores concretos, recursos disponibles, datos faltantes, costos, riesgos y condiciones todavía no verificadas.",
        "### 2. Desarrollar el potencial",
        "La pregunta no es solo qué medida tomar, sino qué condiciones conviene crear para que la situación evolucione con menor desgaste: información verificable, comparación de alternativas, criterios explícitos, límites de riesgo y seguimiento.",
        "### 3. Beneficios e intereses",
        "El interés no se reduce a resolver rápido. Los beneficios posibles son reducir incertidumbre, hacer visibles costos y condiciones, comparar alternativas, sostener margen de maniobra y usar IA como recurso auxiliar de investigación, contraste y trazabilidad.",
        "### Renovación de la situación",
        "La situación cambia con cada dato verificado o evidencia externa: un documento, una conversación, una simulación, una objeción o una condición nueva pueden modificar la lectura. Por eso conviene volver a evaluar y no tratar el primer diagnóstico como una foto fija.",
        "### Wu wei e intervención mínima",
        "No actuar de frente no significa pasividad. Significa activar movimientos pequeños, reversibles y de bajo costo que generen información nueva sin producir desgaste innecesario.",
        "### Ocasión y facilidad",
        "La facilidad surge cuando las condiciones empiezan a alinearse. Si el movimiento exige demasiada exposición, costo o riesgo, probablemente la situación todavía no maduró o pide un abordaje indirecto.", "",
        "## Desarrollo del contexto",
        f"Índice orientativo: {maturity.get('score', 's/d')}/100 ({pretty_text(maturity.get('label', 'sin calcular'))}).",
    ]
    for k, v in dimensions.items():
        lines.append(f"- {pretty_text(k.replace('_', ' '))}: {v}/100")
    if md:
        add_detail_list(lines, "Datos documentados o evidencia externa generada", md.get("evidencia_generada"))
        add_detail_list(lines, "Hipótesis contrastadas", md.get("hipotesis_contrastadas"))
        add_detail_list(lines, "Condiciones verificadas", md.get("condiciones_verificadas"))
        add_detail_list(lines, "Condiciones pendientes", md.get("condiciones_pendientes"))
        for key, label in [("movimientos_iniciados", "Movimientos iniciados"), ("movimientos_completados", "Movimientos completados")]:
            if md.get(key) is not None:
                lines.append(f"- {label}: {md.get(key)}")
        for key, label in [("formula_lectura", "Cómo se lee el índice"), ("como_alimenta_el_puntaje", "Cómo alimenta el puntaje")]:
            if md.get(key):
                lines.append(f"- {label}: {item_text(md.get(key))}")

    lines += ["", "## Relato y bitácora"]
    for e in ctx["entries"]:
        lines += [f"### {e.get('created_at','')} · {entry_label(e)}", pretty_text(entry_text(e)), ""]

    lines += ["## Mapa contextual", "El mapa no reemplaza la conversación. Funciona como memoria de trabajo: actores, instituciones, herramientas, procesos, condiciones y riesgos que otras IA pueden recorrer."]
    for n in ctx["nodes"]:
        lines.append(f"- {pretty_text(n.get('label'))} ({pretty_text(n.get('node_type'))}): {pretty_text(n.get('description',''))}")

    lines += ["", "## Relaciones del mapa"]
    for c in ctx["connections"]:
        lines.append("- " + relation_line(c))

    lines += ["", "## Caminos ya recorridos"]
    lines.append("Estos caminos son conexiones que la situación ya dejó ver. No son conclusiones: son recorridos disponibles para volver a mirar.")
    path_connections = ctx["connections"][:10]
    for i, c in enumerate(path_connections, 1):
        lines.append(f"{i}. {relation_line(c)}")

    lines += ["", "## Caminos de relación detectados por PostgreSQL"]
    lines.append("El sistema consulta PostgreSQL como memoria relacional: no solo guarda nodos, también detecta cadenas donde una relación abre otra. Esto sirve para que las IA no analicen desde cero, sino desde caminos ya visibles.")
    for i, path in enumerate(ctx.get("derived_paths", [])[:12], 1):
        lines.append(f"{i}. {pretty_text(path.get('path_text') or (path.get('raw_json') or {}).get('path_text'))} (confianza relacional: {path.get('score', 's/d')})")
    if not ctx.get("derived_paths"):
        lines.append("- Todavía no hay caminos de dos pasos suficientes. Agregar más relaciones va a enriquecer esta memoria.")

    lines += ["", "## Confluencias de relación"]
    lines.append("Una confluencia aparece cuando dos elementos distintos llegan al mismo punto. Ahí suele haber tension, recurso o dato clave para investigar.")
    for i, conf in enumerate(ctx.get("relational_confluences", [])[:10], 1):
        lines.append(f"{i}. {pretty_text(conf.get('description') or (conf.get('raw_json') or {}).get('description'))} (confianza relacional: {conf.get('score', 's/d')})")
    if not ctx.get("relational_confluences"):
        lines.append("- Todavía no hay confluencias suficientes. El mapa necesita más relaciones evaluables.")

    lines += ["", "## Recorridos de las 5 IA"]
    lines.append("Las IA no funcionan como comité que vota. Cada una toma un punto del mapa, recorre relaciones, abre una pregunta nueva y deja material para que otra IA continúe.")
    if ctx.get("human_reviews"):
        lines.append("Es historial: puede conservar afirmaciones anteriores que la persona después corrigió o rechazó. Ante una contradicción, vale la sección «Revisiones humanas».")
    for step in ctx.get("ai_process", []):
        lines.append(f"### {pretty_text(step.get('agent'))}: {pretty_text(step.get('action'))}")
        if step.get("inputs_received"):
            lines.append(f"- Punto de partida: {pretty_text(step.get('inputs_received'))}")
        if step.get("main_finding") or step.get("adds"):
            lines.append(f"- Lo que encontró: {pretty_text(step.get('main_finding') or step.get('adds'))}")
        if step.get("new_claim"):
            lines.append(f"- Afirmación nueva: {pretty_text(step.get('new_claim'))}")
        if step.get("priority_question") or step.get("handoff"):
            lines.append(f"- Le deja al siguiente recorrido: {pretty_text(step.get('priority_question') or step.get('handoff'))}")
        if step.get("proposed_movement"):
            lines.append(f"- Movimiento mínimo propuesto: {pretty_text(step.get('proposed_movement'))}")
        if step.get("tension_or_conflict"):
            lines.append(f"- Tensión que conserva: {pretty_text(step.get('tension_or_conflict'))}")
        if step.get("evidence_level") is not None:
            lines.append(f"- Confianza: {pretty_text(step.get('evidence_level'))}")

    lines += ["", "## Planos estratégicos, fuerzas e intereses"]
    lines.append("Una capa se lee como plano estratégico: no es una persona ni un nodo. Dentro de ese plano aparece una fuerza en movimiento, señales concretas, un interés propio y condiciones para aprovecharla sin intentar controlarla por completo.")
    if ctx.get("plane_preferences"):
        lines += ["", "### Planos elegidos o propuestos por la persona"]
        for pref in ctx.get("plane_preferences", []):
            mark = "seleccionado" if pref.get("selected") else "registrado"
            lines.append(f"- {pretty_text(pref.get('label') or pref.get('layer'))} ({mark})")
            if pref.get("force"):
                lines.append(f"  - Fuerza sugerida: {pretty_text(pref.get('force'))}")
            if pref.get("interest"):
                lines.append(f"  - Interés declarado: {pretty_text(pref.get('interest'))}")
            if pref.get("alternatives"):
                lines.append(f"  - Alternativas/intereses a explorar: {pretty_text(pref.get('alternatives'))}")
            if pref.get("notes"):
                lines.append(f"  - Nota de partida: {pretty_text(pref.get('notes'))}")
    if ctx.get("forces"):
        for force in ctx.get("forces", []):
            plane = force.get("plane") or force.get("layer") or force.get("label") or "plano"
            force_name = force.get("force") or force.get("label") or force.get("layer") or "fuerza en movimiento"
            lines.append(f"### {pretty_text(plane)}")
            lines.append(f"- Fuerza en movimiento: {pretty_text(force_name)}")
            if force.get("manifestations"):
                lines.append("- Manifestaciones concretas: " + "; ".join(pretty_text(x) for x in compact_items(force.get("manifestations"), 6)))
            if force.get("interest"):
                lines.append(f"- Interés propio: {pretty_text(force.get('interest'))}")
            if force.get("conditions_to_develop"):
                lines.append("- Condiciones para aprovecharla: " + "; ".join(pretty_text(x) for x in compact_items(force.get("conditions_to_develop"), 6)))
            if force.get("leverage"):
                lines.append(f"- Aprovechamiento posible: {pretty_text(force.get('leverage'))}")
            if force.get("research_focus"):
                lines.append(f"- Investigación que ordena el plano: {pretty_text(force.get('research_focus'))}")
            if force.get("question"):
                lines.append(f"- Pregunta abierta: {pretty_text(force.get('question'))}")
    else:
        lines.append("- Todavía no hay planos estratégicos explicitados. La próxima ronda debería separar plano, fuerza, manifestaciones, interés y condiciones.")
    lines += ["", "## Caminos nuevos abiertos"]
    new_connections = integration.get("new_connections") or []
    if new_connections:
        add_list(lines, new_connections)
    elif ctx.get("synergies"):
        add_list(lines, ctx.get("synergies"))
    else:
        lines.append("- Relato de la persona + entrevista o conversación situada: convierte malestar general en señales concretas verificables.")
        lines.append("- Alternativas disponibles + criterios explícitos: transforma una decisión binaria en comparación investigable.")
        lines.append("- Documentos, visitas o reuniones + registro de preguntas: convierte impresiones sueltas en contexto compartible.")
    if ctx.get("synergies"):
        lines += ["", "## Sinergias detectadas por la IA integradora"]
        add_list(lines, ctx.get("synergies"))

    lines += ["", "## Bifurcaciones y tensiones conservadas"]
    if ctx.get("unresolved_disagreements"):
        add_list(lines, ctx.get("unresolved_disagreements"))
    else:
        lines.append("- Una intención inicial puede expresar una necesidad real, una oportunidad atractiva o una reacción momentánea: todavía hay que distinguirlo con datos.")
        lines.append("- Una alternativa puede parecer conveniente por expectativa, facilidad o promesa inicial, pero requiere información verificada antes de decidir.")
        lines.append("- Actuar rápido puede aliviar incertidumbre, aunque también puede ocultar costos, riesgos o condiciones que conviene preparar.")

    lines += ["", "## Oportunidades de aprovechamiento"]
    lines.append("La clave no es imponer una solución, sino reconocer recursos ya presentes y conectarlos con movimientos mínimos.")
    if ctx["resources"]:
        lines.append("### Recursos disponibles")
        add_list(lines, ctx["resources"])
    if ctx["movements"]:
        lines.append("### Movimientos mínimos")
        for m in ctx["movements"]:
            lines.append("- " + movement_detail(m))

    if ctx.get("thresholds"):
        lines += ["", "## Umbrales de maduración"]
        lines.append("No deciden automáticamente. Indican qué condiciones cambiarían el estado de la situación y permitirían pasar de exploración a intervención preparada.")
        for item in ctx.get("thresholds", []):
            if isinstance(item, dict):
                lines.append(f"- {pretty_text(item.get('label'))}: {pretty_text(item.get('threshold') or item.get('description'))}")
            else:
                lines.append(f"- {item_text(item)}")

    lines += ["", "## Trazabilidad epistemológica por afirmaciones"]
    lines.append("La clasificación epistemológica se aplica a afirmaciones, no a actores sueltos. Una persona, una institución, una herramienta o una IA no son evidencia o supuesto por sí mismos: lo clasificable es lo que se afirma sobre ellos.")
    for c in ctx["claims"]:
        lines.append(f"- [{category_label(c.get('category'))}] {pretty_text(c.get('element'))}: {pretty_text(c.get('claim'))} {pretty_text(c.get('why',''))}")
        meta = []
        for key, label in [("source", "fuente"), ("date", "fecha"), ("generated_by", "generada por"), ("version", "versión"), ("modified_by_movement", "movimiento")]:
            if pretty_text(c.get(key)):
                meta.append(f"{label}: {pretty_text(c.get(key))}")
        if meta:
            lines.append("  - Procedencia: " + "; ".join(meta))
    if pretty_text(ctx.get("traceability_explanation")):
        lines += ["", "## Qué falta para subir trazabilidad", pretty_text(ctx.get("traceability_explanation"))]

    profile = ctx.get("graph_profile") or {}
    lines += ["", "## Potencia del mapa"]
    lines.append("Esta seccion muestra si el contexto ya sirve para ser recorrido por otras IA. No mide verdad: mide navegabilidad, conexiones disponibles y puntos donde conviene profundizar.")
    lines.append(f"- Nodos: {profile.get('node_count', 0)}")
    lines.append(f"- Relaciones directas: {profile.get('connection_count', 0)}")
    lines.append(f"- Caminos de dos pasos detectados: {profile.get('path_count', 0)}")
    lines.append(f"- Confluencias detectadas: {profile.get('confluence_count', 0)}")
    lines.append(f"- Densidad relacional aproximada: {profile.get('density', 0)} relaciones por nodo")
    if profile.get("hubs"):
        lines.append("### Nodos que ordenan el mapa")
        for hub in profile.get("hubs", [])[:6]:
            lines.append(f"- {pretty_text(hub.get('node'))}: {hub.get('degree')} vinculo(s), {hub.get('incoming')} entrante(s), {hub.get('outgoing')} saliente(s)")

    pack = ctx.get("power_pack") or {}
    lines += ["", "## Tablero de investigacion"]
    lines.append("Lo que sigue no son tareas administrativas: son movimientos para transformar supuestos en datos verificables o evidencia externa y ver si la situacion madura.")
    if pack.get("priority_questions"):
        lines.append("### Preguntas que conviene poner a trabajar")
        for q in pack.get("priority_questions", [])[:8]:
            lines.append(f"- {pretty_text(q)}")
    if ctx.get("derived_paths"):
        lines.append("### Caminos que conviene investigar primero")
        for path in ctx.get("derived_paths", [])[:5]:
            lines.append(f"- {pretty_text(path.get('path_text') or (path.get('raw_json') or {}).get('path_text'))}")
    if ctx.get("relational_confluences"):
        lines.append("### Confluencias que pueden esconder una oportunidad o un bloqueo")
        for conf in ctx.get("relational_confluences", [])[:5]:
            lines.append(f"- {pretty_text(conf.get('description') or (conf.get('raw_json') or {}).get('description'))}")

    lines += ["", "## Instrucciones power para otra IA"]
    lines.append("Usa este contexto como memoria de trabajo. No respondas de inmediato qué medida conviene tomar.")
    if pack.get("conceptual_frame"):
        lines.append("### Marco conceptual aplicado")
        for item in pack.get("conceptual_frame", []):
            lines.append(f"- {pretty_text(item)}")
    if pack.get("site_method"):
        lines.append("### Método Potencial de Situación")
        for item in pack.get("site_method", []):
            lines.append(f"- {pretty_text(item)}")
    lines.append("### Tareas de lectura")
    for task in pack.get("ai_workflow", []):
        lines.append(f"- {pretty_text(task)}")
    lines.append("### Formato de respuesta esperado")
    lines.append("1. Evaluación de la situación: condiciones, indicios, tiempos y propensiones.")
    lines.append("2. Planos estratégicos: para cada capa, distinguir plano, fuerza, manifestaciones, interés, condiciones y aprovechamiento.")
    lines.append("3. Desarrollo del potencial: qué fuerzas conviene avivar, atenuar o dejar madurar.")
    lines.append("4. Beneficios e intereses: qué interés se satisface y qué beneficio nuevo aparece.")
    lines.append("5. Afirmaciones clasificadas por declaración de la persona, inferencia de la IA, dato documentado, evidencia externa, supuesto, condición o pregunta abierta.")
    lines.append("6. Caminos nuevos encontrados en el mapa.")
    lines.append("7. Desacuerdos que no conviene resolver todavía.")
    lines.append("8. Movimientos mínimos para generar información verificable sin forzar.")
    lines.append("9. Umbrales que indicarían que la situación cambió de estado.")

    lines += ["", "## Contexto exportable para otra IA"]
    lines.append("### Cómo usar este archivo")
    lines.append("1. Pegá primero el prompt sugerido.")
    lines.append("2. Pegá después el contexto completo, sin convertirlo en una pregunta aislada.")
    lines.append("3. Pedile a la IA que conserve desacuerdos, distinga declaración, inferencia, dato documentado, evidencia externa y supuesto y proponga movimientos mínimos verificables.")
    lines.append("### Prompt sugerido")
    lines.append("Leé el contexto siguiente desde Potencial de Situación. No des una respuesta rápida ni una lista de pros y contras. Primero evaluá la situación: condiciones, fuerzas, tiempos, propensiones e indicios. Después separá cada capa como plano estratégico: fuerza en movimiento, manifestaciones, interés propio, condiciones y aprovechamiento posible. Después desarrollá el potencial: qué conviene preparar, avivar, atenuar, investigar o dejar madurar. Finalmente leé beneficios e intereses: qué interés se satisface y qué beneficio nuevo aparece. Distinguí declaración de la persona, inferencia de la IA, dato documentado, evidencia externa, supuesto, condición y pregunta abierta; recorré los caminos ya abiertos por las distintas IA; buscá caminos indirectos; conservá tensiones; y proponé movimientos mínimos sin forzar una decisión.")
    lines.append("### Prompt vs. contexto")
    lines.append("El prompt es la instrucción breve que orienta a la IA. El contexto es la memoria estructurada de la situación: lo dicho, lo inferido, lo confirmado, lo pendiente, las relaciones y los recorridos multi-IA.")
    lines.append("### Estado de anonimización")
    lines.append("Por defecto este export NO anonimiza nada: el relato y las afirmaciones se exportan tal como fueron escritos. Agregando `?anonimizar=si` a esta URL se reemplazan automáticamente emails, CUIT/CUIL, DNI (con puntos) y teléfonos detectables por patrón. Eso NO alcanza para nombres propios, ubicaciones, instituciones, montos ni cualquier otro dato que permita reidentificar a alguien por combinación de datos: esa revisión sigue siendo manual antes de compartir el contexto fuera del entorno propio o de enviarlo a una IA externa.")

    if mode == "brief":
        return pretty_text("\n".join(lines[:120]) + "\n")
    return pretty_text("\n".join(lines) + "\n")


def export_payload(s):
    payload = context_package(s)
    payload["insights"] = context_insights(s)
    return payload

def export_markdown(s):
    lines = [context_markdown(s)]
    lines.append("\n## Dialogo completo\n")
    for e in s.get("entries", []):
        lines.append(f"### {e.get('created_at','')} - usuario\n{e.get('raw_text','')}\n")
        lines.append(f"### {e.get('created_at','')} - despleg.ar\n{e.get('assistant_text') or e.get('change_summary') or ''}\n")
    ci = context_insights(s)
    lines.append("\n## Fuerzas especificas\n")
    for f in ci.get("forces", []):
        lines.append(f"- {f['label']}: se debilita si {f['weakens_if']} Se fortalece si {f['strengthens_if']}")
    lines.append("\n## Movimientos minimos diferenciados\n")
    for m in ci.get("minimal_moves", []):
        lines.append(f"- {m['label']} ({m['status']}): {m['purpose']} Informacion generada: {m['information_generated']}")
    lines.append("\n## Lectura del indice\n")
    lines.append(ci["maturity"]["reading"])
    lines.append("Peso alto: señales externas verificables. Peso menor: preguntas abiertas.")
    return "\n".join(lines) + "\n"

def export_brief_markdown(s):
    return context_markdown(s, "brief")

def export_obsidian_markdown(s):
    ctx = context_package(s)
    lines = [f"# Grafo contextual - {ctx['title']}", "", "## Relato y bitacora"]
    for e in ctx["entries"]:
        lines.append(f"- {e.get('created_at','')}: {e.get('raw_text','')}")
        if e.get("assistant_text"):
            lines.append(f"  - despleg.ar: {e.get('assistant_text')}")
    lines.append("\n## Nodos")
    for n in ctx["nodes"]:
        lines.append(f"- [[{pretty_text(n.get('label'))}]] ({pretty_text(n.get('node_type'))}): {pretty_text(n.get('description',''))}")
    lines.append("\n## Relaciones")
    for c in ctx["connections"]:
        lines.append(f"- [[{pretty_text(c['source'])}]] -> {pretty_text(c['relation'])} -> [[{pretty_text(c['target'])}]]: {pretty_text(c['description'])}")
    return "\n".join(lines) + "\n"

def export_prompt(s):
    return "\n".join([
        "# Prompt + contexto",
        "No trates esto como una pregunta aislada. Usalo como contexto estructurado.",
        "Ayudame a leer potencial de situacion: fuerzas, disposicion, recursos, supuestos, evidencia, condiciones y movimientos minimos.",
        "",
        export_brief_markdown(s),
    ])


def suggested_plane_options(s, limit=5):
    catalog = framework_force_catalog(s)
    text = grounded_situation_text(s)
    suggestions = []
    for layer, words, reason in PLANE_SUGGESTION_RULES:
        if layer in catalog and any(contains_grounded_keyword(text, word) for word in words):
            suggestions.append({"layer": layer, "reason": reason})
    if "maduracion" in catalog and suggestions:
        suggestions.append({"layer": "maduracion", "reason": "Toda situación abierta necesita mirar tiempos, señales y condiciones de maduración."})
    deduped = []
    seen = set()
    for item in suggestions:
        if item["layer"] not in seen:
            deduped.append(item)
            seen.add(item["layer"])
    return deduped[:limit]


def plane_display_options(s):
    prefs = {p.get("layer"): p for p in s.get("plane_preferences", []) if isinstance(p, dict) and p.get("layer")}
    current = {v.get("layer"): v for v in s.get("layer_views", []) if isinstance(v, dict) and v.get("layer")}
    catalog = framework_force_catalog(s)
    suggested = {item["layer"]: item for item in suggested_plane_options(s)}
    has_manual_preferences = bool(prefs)
    keys = []
    for key in list(current) + list(suggested) + list(prefs) + list(catalog):
        if key not in keys:
            keys.append(key)
    options = []
    for key in keys:
        pref = prefs.get(key, {})
        view = current.get(key, {})
        suggestion = suggested.get(key, {})
        label = pref.get("label") or view.get("label") or key.replace("_", " ")
        is_suggested = bool(suggestion)
        options.append({
            "layer": key,
            "label": label,
            "selected": bool(pref.get("selected")) if has_manual_preferences else bool(view) or is_suggested,
            "suggested": is_suggested,
            "suggestion_reason": suggestion.get("reason", ""),
            "is_custom": bool(pref.get("is_custom")),
            "force": pref.get("force") or view.get("force") or "",
            "interest": pref.get("interest") or view.get("interest") or "",
            "alternatives": pref.get("alternatives") or "",
            "notes": pref.get("notes") or "",
            "existing": bool(view),
        })
    options.sort(key=lambda item: (not item.get("selected"), not item.get("suggested"), item.get("label", "")))
    return options


def update_plane_preferences_from_form(s, form):
    selected = set(form.getlist("selected_layers"))
    existing = {p.get("layer"): p for p in s.get("plane_preferences", []) if isinstance(p, dict) and p.get("layer")}
    views = {v.get("layer"): v for v in s.get("layer_views", []) if isinstance(v, dict) and v.get("layer")}
    keys = set(selected) | set(existing) | set(views) | set(framework_force_catalog(s))
    out = []
    for layer in sorted(keys):
        if not layer:
            continue
        prev = existing.get(layer, {})
        view = views.get(layer, {})
        label = form.get(f"label__{layer}") or prev.get("label") or view.get("label") or layer.replace("_", " ")
        item = {
            **prev,
            "layer": layer,
            "label": repair_text(label)[:90],
            "selected": layer in selected,
            "force": repair_text(form.get(f"force__{layer}") or prev.get("force") or view.get("force") or "")[:220],
            "interest": repair_text(form.get(f"interest__{layer}") or prev.get("interest") or "")[:700],
            "alternatives": repair_text(form.get(f"alternatives__{layer}") or prev.get("alternatives") or "")[:900],
            "notes": repair_text(form.get(f"notes__{layer}") or prev.get("notes") or "")[:900],
            "is_custom": bool(prev.get("is_custom")),
            "updated_at": now(),
        }
        out.append(item)
    custom_label = repair_text(form.get("custom_plane_label") or "").strip()
    if custom_label:
        layer = "custom_" + slugify_plane(custom_label)
        if layer not in {p.get("layer") for p in out}:
            out.append({
                "layer": layer,
                "label": custom_label[:90],
                "selected": True,
                "is_custom": True,
                "force": repair_text(form.get("custom_force") or custom_label)[:220],
                "interest": repair_text(form.get("custom_interest") or "")[:700],
                "alternatives": repair_text(form.get("custom_alternatives") or "")[:900],
                "notes": repair_text(form.get("custom_notes") or "")[:900],
                "updated_at": now(),
            })
    s["plane_preferences"] = out
    return out


def selected_plane_specs(s, limit=None):
    prefs = [p for p in s.get("plane_preferences", []) if isinstance(p, dict) and p.get("selected")]
    if not prefs:
        return []
    specs = []
    for i, pref in enumerate(prefs[:limit]):
        layer = pref.get("layer")
        provider = provider_at(i)
        base_focus = framework_force_catalog(s).get(layer, f"Plano propuesto por la persona: {pref.get('label') or layer}.")
        details = []
        if pref.get("force"):
            details.append("Fuerza sugerida por la persona: " + pref["force"])
        if pref.get("interest"):
            details.append("Interes declarado por la persona: " + pref["interest"])
        if pref.get("alternatives"):
            details.append("Alternativas o intereses posibles a contrastar: " + pref["alternatives"])
        if pref.get("notes"):
            details.append("Notas de la persona: " + pref["notes"])
        specs.append({
            "provider": provider,
            "layer": layer,
            "label": f"{PROVIDER_LABELS.get(provider, provider)} · {pref.get('label') or layer.replace('_',' ')}",
            "focus": base_focus + ("\n" + "\n".join(details) if details else ""),
            "user_interest": pref.get("interest") or "",
            "user_alternatives": pref.get("alternatives") or "",
            "user_force": pref.get("force") or "",
            "is_user_selected": True,
        })
    return specs


def question_text(item):
    if isinstance(item, dict):
        return str(item.get("question") or item.get("label") or item.get("text") or "").strip()
    return str(item or "").strip()


def question_key(item):
    text = repair_text(question_text(item)).lower()
    return re.sub(r"[^a-z0-9áéíóúñü]+", " ", text, flags=re.I).strip()


def add_suggested_question(s, question, limit=15):
    key = question_key(question)
    if not key:
        return False
    existing = s.setdefault("suggested_questions", [])
    existing[:] = [item for item in existing if question_key(item) != key]
    existing.insert(0, question)
    del existing[limit:]
    return True


def apply_layer_views(s, reading):
    if isinstance(reading, dict) and reading.get("_engine_ok") is False and reading.get("layer_views"):
        return
    reading = normalize_plane_payload(reading, normalize_layer_name)
    incoming = reading.get("layer_views") or []
    if not isinstance(incoming, list):
        return
    existing = {v.get("layer"): v for v in s.get("layer_views", []) if isinstance(v, dict) and v.get("layer")}
    node_ids = {n["id"] for n in s.get("nodes", [])}
    connection_ids = {c["id"] for c in s.get("connections", [])}
    for view in incoming[:7]:
        if not isinstance(view, dict):
            continue
        raw_layer = normalize_layer_name(view.get("layer") or view.get("capa") or "")
        layer = choice(raw_layer, set(LAYER_VIEW_TYPES) | set(framework_force_catalog(s)), "")
        if not layer and raw_layer.startswith("custom_") and re.match(r"^custom_[a-z0-9_]{1,42}$", raw_layer):
            layer = raw_layer
        if not layer:
            continue
        node_items = []
        for item in (view.get("node_reinterpretations") or [])[:10]:
            node_id = item.get("node_id") or (node_by_label(s, item.get("label") or item.get("node_label")) or {}).get("id")
            txt = str(item.get("reinterpretation") or item.get("reading") or item.get("description") or "").strip()
            if node_id in node_ids and len(txt) >= 12:
                node_items.append({"node_id": node_id, "reinterpretation": txt[:500], "weight": str(item.get("weight") or "medio")[:40]})
        rel_items = []
        for item in (view.get("relation_reinterpretations") or view.get("connection_reinterpretations") or [])[:10]:
            connection_id = item.get("connection_id")
            if not connection_id:
                src = item.get("source_label")
                dst = item.get("target_label")
                src_id = (node_by_label(s, src) or {}).get("id")
                dst_id = (node_by_label(s, dst) or {}).get("id")
                match = next((c for c in s.get("connections", []) if c.get("source_node_id") == src_id and c.get("target_node_id") == dst_id), None)
                connection_id = (match or {}).get("id")
            txt = str(item.get("reading") or item.get("reinterpretation") or item.get("description") or "").strip()
            if connection_id in connection_ids and len(txt) >= 12:
                rel_items.append({"connection_id": connection_id, "reading": txt[:500]})
        actors = []
        for item in (view.get("possible_new_actors") or view.get("new_actors") or [])[:5]:
            if isinstance(item, dict):
                label = str(item.get("label") or "").strip()
                why = str(item.get("why") or item.get("description") or "").strip()
            else:
                label, why = str(item).strip(), ""
            if label:
                actors.append({"label": label[:90], "why": why[:400]})
        prev = existing.get(layer, {}) if isinstance(existing.get(layer), dict) else {}
        force_name = str(
            view.get("force")
            or view.get("force_name")
            or view.get("fuerza")
            or prev.get("force")
            or prev.get("force_name")
            or view.get("label")
            or layer
        ).strip()
        plane = str(view.get("plane") or view.get("plano") or prev.get("plane") or layer).replace("_", " ").strip()
        existing[layer] = {
            **prev,
            "layer": layer,
            "plane": plane[:90],
            "label": str(view.get("label") or prev.get("label") or layer).replace("_", " ")[:80],
            "force": force_name[:120],
            "manifestations": compact_items(view.get("manifestations") or view.get("manifestaciones") or view.get("signals") or view.get("senales") or prev.get("manifestations"), 8),
            "interest": str(view.get("interest") or view.get("interes") or prev.get("interest") or "").strip()[:500],
            "conditions_to_develop": compact_items(view.get("conditions_to_develop") or view.get("condiciones") or view.get("conditions") or prev.get("conditions_to_develop"), 8),
            "leverage": str(view.get("leverage") or view.get("aprovechamiento") or view.get("leverage_possibility") or prev.get("leverage") or "").strip()[:500],
            "question": str(view.get("question") or view.get("pregunta") or prev.get("question") or "").strip()[:300],
            "research_focus": str(view.get("research_focus") or view.get("investigar") or prev.get("research_focus") or "").strip()[:500],
            "research_questions": (view.get("research_questions") or view.get("preguntas") or prev.get("research_questions") or [])[:8] if isinstance((view.get("research_questions") or view.get("preguntas") or prev.get("research_questions") or []), list) else [],
            "ai_tools": (view.get("ai_tools") or prev.get("ai_tools") or [])[:8] if isinstance((view.get("ai_tools") or prev.get("ai_tools") or []), list) else [],
            "node_reinterpretations": node_items or prev.get("node_reinterpretations") or [],
            "relation_reinterpretations": rel_items or prev.get("relation_reinterpretations") or [],
            "possible_new_actors": actors or prev.get("possible_new_actors") or [],
            "reading_currents": compact_current_items(view.get("reading_currents") or view.get("currents") or view.get("corrientes") or prev.get("reading_currents"), 5),
            "cross_layer_links": compact_cross_links(view.get("cross_layer_links") or view.get("cross_plane_links") or view.get("cruces_planos") or prev.get("cross_layer_links"), 8),
            "tensions_between_readings": compact_items(view.get("tensions_between_readings") or view.get("tensions") or view.get("tensiones") or prev.get("tensions_between_readings"), 6),
            "generated_by": view.get("generated_by") or prev.get("generated_by"),
            "updated_at": now(),
        }
    s["layer_views"] = list(existing.values())

def apply_reading(s, reading, entry_id):
    if reading.get("_engine_ok") is False:
        return {"nodes_added": 0, "connections_added": 0}
    if (s.get("metadata") or {}).get("equipo"):
        reading = sin_actores_alias(reading)
    n0, c0 = len(s.get("nodes", [])), len(s.get("connections", []))
    for item in (reading.get("nodes") or [])[:8]:
        add_node(s, item, entry_id)
    for item in (reading.get("connections") or [])[:10]:
        add_connection(s, item, entry_id)
    apply_layer_views(s, reading)
    return {"nodes_added": len(s.get("nodes", []))-n0, "connections_added": len(s.get("connections", []))-c0}

def update_maturity(s):
    counts = {k: 0 for k in STATES}
    for x in s.get("nodes", []) + s.get("connections", []):
        if x.get("state") in counts:
            counts[x["state"]] += 1
    moving = counts["emergente"] + counts["incierto"] + counts["en_transformacion"] + counts["potencialmente_relevante"]
    stable = counts["estable"] + counts["debilitandose"]
    s["current_maturity_state"] = {
        "state_counts": counts,
        "signals_for_observation": ["Siguen apareciendo elementos en movimiento."] if moving >= stable else ["Las capas nuevas parecen alterar menos la lectura; conviene revisarlo sin cerrar."],
        "signals_for_action_or_preparation": ["Hay conexiones que podrian probarse con una accion minima y reversible."] if len(s.get("connections", [])) >= 2 else ["Todavía faltan conexiones fertiles claras."],
        "suggested_return_date": (datetime.now(timezone.utc) + timedelta(days=3 if moving >= stable else 7)).date().isoformat(),
        "updated_at": now(),
    }

def snapshot(s, entry_id, changes):
    s.setdefault("snapshots", []).append({"id": nid(10), "situation_id": s["id"], "entry_id": entry_id, "created_at": now(), "nodes": deepcopy(s.get("nodes", [])), "connections": deepcopy(s.get("connections", [])), "maturity_reading": deepcopy(s.get("current_maturity_state", {})), "change_summary": changes})


def detect_force_specs(s, entry, reading):
    if s.get("plane_preferences"):
        return selected_plane_specs(s)
    existing = []
    for pref in s.get("plane_preferences", []):
        if not isinstance(pref, dict) or not pref.get("selected"):
            continue
        layer = normalize_layer_name(pref.get("layer"))
        if layer and layer not in existing:
            existing.append(layer)
    text = grounded_situation_text(s, entry)
    keyword_layers = [
        ("educativa", ["escuela", "colegio", "docente", "directivo", "vacante", "admision", "admisión", "pedagogica", "pedagógica", "grupo", "ciclo lectivo", "institucion privada", "institución privada"]),
        ("legal", ["terreno", "casa de los padres", "casa familiar", "propiedad", "escritura", "subdivision", "subdivisión", "ph", "herencia", "herederos", "sucesion", "sucesión", "permiso de obra", "inmueble", "titularidad", "servicios independientes", "construir arriba", "construir en"]),
        ("economica", ["alquiler", "plata", "dinero", "caro", "costo", "ingreso", "alquilar", "pagar", "cuota", "financiar", "inversion", "inversión"]),
        ("laboral", ["trabajo", "trabajos", "traslado", "viaje", "horario", "oficina"]),
        ("infraestructura", ["internet", "conectividad", "wifi", "electricidad", "luz", "transporte", "zona", "proveedor"]),
        ("vincular", ["novia", "pareja", "amigos", "familia", "madre", "vinculo", "vínculo"]),
        ("bienestar", ["tranquilo", "calma", "ansiedad", "cansancio", "salud", "miedo"]),
        ("contrato", ["contrato", "permiso", "papel", "garantia", "garantía"]),
        ("poder", ["presiona", "dependo", "depende", "autoridad", "dueño", "dueña"]),
        ("genero_machismo", ["machismo", "mujer", "varon", "varón", "genero", "género"]),
    ]
    for layer, words in keyword_layers:
        if any(contains_grounded_keyword(text, word) for word in words) and layer not in existing:
            existing.append(layer)
    if "maduracion" not in existing:
        existing.append("maduracion")
    catalog = framework_force_catalog(s)
    chosen = [layer for layer in existing if layer in catalog][:5]
    specs = []
    for i, layer in enumerate(chosen):
        provider = provider_at(i)
        specs.append({
            "provider": provider,
            "layer": layer,
            "label": f"{PROVIDER_LABELS.get(provider, provider)} · {layer.replace('_', ' ')}",
            "focus": catalog[layer],
        })
    return specs


def build_assistant_text(s, entry, integration=None, cycle=None):
    observation = (integration or {}).get("observation") or entry.get("change_summary") or "Estoy mirando cómo se mueve la situación."
    question = (integration or {}).get("next_question")
    resources = []
    connections = []
    moves = []
    for item in (integration or {}).get("available_resources", []) or []:
        text = item.get("label") if isinstance(item, dict) else str(item)
        if text and text not in resources:
            resources.append(text)
    for item in (integration or {}).get("new_connections", []) or []:
        text = item.get("label") or item.get("description") if isinstance(item, dict) else str(item)
        if text and text not in connections:
            connections.append(text)
    for item in (integration or {}).get("leverage_moves", []) or []:
        text = item.get("label") or item.get("description") if isinstance(item, dict) else str(item)
        if text and text not in moves:
            moves.append(text)
    confirmations = []
    for out in (cycle or []):
        for view in (out.get("result", {}).get("layer_views") or [])[:1]:
            for actor in (view.get("possible_new_actors") or [])[:1]:
                label = actor.get("label") if isinstance(actor, dict) else str(actor)
                if label and label not in confirmations:
                    confirmations.append(label)
    parts = [observation]
    if resources:
        parts.append("Recursos disponibles que ya aparecen: " + ", ".join(resources[:3]) + ".")
    if connections:
        parts.append("Conexiones nuevas para mirar: " + ", ".join(connections[:2]) + ".")
    if moves:
        parts.append("Movimiento posible para aprovechar la situación: " + ", ".join(moves[:2]) + ".")
    elif confirmations:
        parts.append("Antes de cerrar, yo confirmaría: " + ", ".join(confirmations[:3]) + ".")
    if question:
        parts.append(question)
    return "\n\n".join(parts)[:1400]

def legacy_title_of(text):
    """Título provisorio que usaban las versiones anteriores (ocho palabras sueltas)."""
    words = re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+", text or "")[:8]
    return (" ".join(words) or "Situacion sin titulo")[:80]


def title_is_provisional(s):
    first = next((e for e in s.get("entries", []) if isinstance(e, dict) and (e.get("raw_text") or "").strip()), None)
    text = (first or {}).get("raw_text", "")
    return s.get("title") in {title_of(text), legacy_title_of(text), "Situación sin título", "Situacion sin titulo", "", None}


def maybe_set_ai_title(s, new_title):
    """La IA titula la situación una sola vez, mientras siga el título provisorio.

    Antes cada pasada (aportes, revisiones, planos) lo reescribía, y al aplicar una revisión
    el título terminaba describiendo la corrección en lugar de la situación.
    """
    new_title = re.sub(r"\s+", " ", str(new_title or "")).strip()
    if not new_title or s.get("title_from_ai") or not title_is_provisional(s):
        return False
    s["title"] = new_title[:80]
    s["title_from_ai"] = True
    return True


def process_entry(s, entry):
    if entry.get("entry_type") == "generacion_capas":
        generate_more_layers(s, entry=entry)
        return
    if entry.get("entry_type") == "conversacion" or is_conversational_entry(entry.get("raw_text", "")):
        entry["processing_status"] = "conversacion"
        entry["assistant_text"] = "Lo tomo como diálogo, no como dato nuevo del contexto."
        return
    # Un paso del sistema (por ejemplo, aplicar revisiones) no es un relato: su texto es una instrucción
    # interna y no debe convertirse en nodos ni en «persona que cuenta la situación».
    system_step = entry.get("entry_type") in {"revision_humana", "paso_aprovechamiento"}
    if not system_step and is_sparse_context_entry(entry.get("raw_text", "")):
        reading = sparse_context_reading(entry["raw_text"])
        maybe_set_ai_title(s, reading.get("title"))
        changes = apply_reading(s, reading, entry["id"])
        for q in (reading.get("questions") or [])[:2]:
            add_suggested_question(s, q)
        entry["change_summary"] = reading.get("change_summary") or "La entrada abrió una intención inicial."
        entry["assistant_text"] = "Hay una intención inicial, pero todavía falta contexto. Antes de desplegar más, conviene saber para qué, con qué límites y qué dato concreto confirmar primero."
        snapshot(s, entry["id"], changes)
        s.setdefault("layer_integrations", []).append({
            "id": nid(10),
            "entry_id": entry["id"],
            "created_at": now(),
            "result": {
                "observation": entry["assistant_text"],
                "available_resources": [],
                "new_connections": [],
                "leverage_moves": [],
                "research_questions": reading.get("questions") or [],
                "tensions": ["La situación todavía no ofrece base suficiente para inferir actores, costos, documentos o pasos concretos."],
                "readiness": "seguir_observando",
                "next_question": (reading.get("questions") or [None])[0],
            },
        })
        return
    entry_for_ai = ("No hay un aporte nuevo de la persona: esta pasada revisa el mapa y los planos según las revisiones humanas guardadas."
                    if system_step else entry["raw_text"])
    fallback = {"nodes": [], "connections": [], "layer_views": [], "questions": []} if system_step else fallback_graph(entry["raw_text"])
    sys = f"{framework_doctrine(s)} Devuelve solo JSON valido."
    usr = f"""Mapa existente:
{summarize(s)}

Relato:
{entry_for_ai}

Detecta pocas fuerzas importantes a partir de lo que la persona acaba de contar. Si aparece construir, comprar, financiar o mejorar una vivienda sobre terreno familiar o inmueble de otra persona, activá explícitamente la dimensión patrimonial/legal: propiedad del terreno, escritura, subdivisión/PH, permisos, servicios, herencia, acuerdos familiares y protección de quien invierte. No lo ordenes como formulario ni lista de pros/contras. Primero identifica actores, instituciones, lugares, herramientas, documentos, reglas o recursos concretos disponibles. Despues inferi conexiones narrativas, practicas y temporales entre esos nodos y converti la lectura en agenda de investigacion: que mirar, que dato falta, donde buscarlo y que IA/herramienta podria ayudar. JSON: title, nodes[], connections[], layer_views[], questions[], change_summary.
Nodes: maximo 8 nuevos para el MAPA BASE. Un nodo NO es una abstraccion, estado emocional, problema, dimension, restriccion general ni pregunta suelta. Un nodo debe ser algo concreto con presencia en ESTA situacion: persona, institucion, organizacion, lugar, herramienta, regla, documento, recurso_concreto o acontecimiento. No uses ejemplos de otros dominios ni introduzcas actores que no aparezcan en el relato o no se deriven directamente de el. Si un elemento es restriccion general, deseo, duda, ritmo de maduracion o criterio de evaluacion, no lo conviertas en nodo: leelo en layer_views. Cada node debe tener label humano, node_type ({NODE_TYPES}), description concreta, state ({STATES}), confidence 0..1.
Connections: maximo 10 para el MAPA BASE; source_label,target_label,relation_type ({CONNECTION_TYPES}),description,state,confidence. Usa relaciones fuertes cuando el relato las da explicitamente: asiste_actualmente_a, considera_como_alternativa, esta_cerca_de, recomienda, necesita, condiciona, favorece o limita. Reserva podria_vincularse_con solo para vinculos inciertos. La description debe explicar POR QUE existe la conexion; si no podes justificarla, no la incluyas. Cada connection debe incluir ademas epistemic_category (exactamente uno de: declaracion_persona, inferencia_ia, dato_documentado, evidencia_externa, supuesto, condicion, pregunta_abierta) y trace_reason (una frase breve que justifique esa categoria). declaracion_persona es SOLO lo que la persona afirmo en el relato; dato_documentado/evidencia_externa exigen una fuente verificable ya mencionada; todo lo que vos mismo dedujiste sin que la persona lo haya dicho asi es inferencia_ia.
Layer_views: son planos estrategicos de lectura, no nodos ni temas sueltos. Para cada plano devolve: layer, plane/plano, label, force/fuerza (la corriente que se mueve en ese plano y que la persona no controla del todo), manifestations[]/manifestaciones[] (senales concretas visibles), interest/interes (hacia donde le convendria a la persona aprovechar esa fuerza), conditions_to_develop[]/condiciones[] (condiciones que habria que preparar o verificar), leverage/aprovechamiento (como encauzar o aprovechar la corriente con bajo desgaste), research_focus, research_questions[], ai_tools[], node_reinterpretations[], relation_reinterpretations[] y possible_new_actors[], reading_currents[] (corrientes de lectura con name, focus, finding y tension), cross_layer_links[] (cruces con otros planos o actores repetidos), tensions_between_readings[]. Los nombres, actores, instituciones y tensiones deben salir solo de ESTA situacion o de inferencias directas y trazables; no uses ejemplos escolares, laborales, institucionales ni de IA si el relato no los trae.
change_summary: una frase sobre que cambio o que se volvio visible en esta entrada."""
    reading = call_ai(sys, usr, fallback, provider=provider_for(s), lens_type="extraccion_rizomatica", situation=s, entry_id=entry["id"])
    maybe_set_ai_title(s, reading.get("title"))
    changes = apply_reading(s, reading, entry["id"])
    for q in (reading.get("questions") or [])[:2]:
        add_suggested_question(s, q)
    entry["change_summary"] = reading.get("change_summary") or "La entrada agrego elementos al mapa."
    force_specs = detect_force_specs(s, entry, reading)
    entry["active_forces"] = [{"provider": spec["provider"], "layer": spec["layer"], "label": spec["label"]} for spec in force_specs]
    cycle = []
    for spec in force_specs:
        layer = spec["layer"]
        label = spec["label"]
        focus = spec["focus"]
        provider = spec["provider"]
        fb = {"observation": f"No se pudo generar la lectura {layer}.", "nodes": [], "connections": [], "layer_views": [], "question": None, "substantial_change": False}
        res = call_ai(
            f"{framework_doctrine(s)} {label}. La dimensión de fuerza que vas a leer ahora es {layer}. {focus} No compitas con otras IA ni elijas una solucion. Tu tarea es leer esa capa como plano estrategico: nombrar la fuerza que se mueve en ese plano, sus manifestaciones concretas, el interes propio de la persona frente a esa fuerza, las condiciones para aprovecharla y un movimiento minimo de bajo desgaste. Tambien mira recursos disponibles o latentes, conexiones nuevas con otras fuerzas, supuestos/evidencias y agenda breve de investigacion. No leas esta capa como una opinion aislada: tratala como un plano atravesado por varias corrientes de lectura que buscan actores, cruces, tensiones y repeticiones con otros planos.",
            f"Mapa base con IDs de nodos y conexiones:\n{summarize(s)}\n\nEntrada reciente:\n{entry_for_ai}\n\nLecturas de capas anteriores:\n{fit_items(cycle, PREVIOUS_PLANES_BUDGET)}\n\nJSON: observation,nodes[],connections[],layer_views[],question,substantial_change. Cada connection incluye ademas epistemic_category (declaracion_persona/inferencia_ia/dato_documentado/evidencia_externa/supuesto/condicion/pregunta_abierta) y trace_reason. En layer_views[] devuelve exactamente una vista para layer='{layer}' e incluye plane/plano, force/fuerza, manifestations[]/manifestaciones[], interest/interes, conditions_to_develop[]/condiciones[], leverage/aprovechamiento, research_focus, research_questions[] y ai_tools[]. node_reinterpretations[] debe referir node_id o node_label y explicar como esta fuerza cambia el peso de ese actor, institucion, lugar, herramienta, regla o recurso concreto. relation_reinterpretations[] debe referir connection_id o source_label/target_label y explicar que conexion nueva permite aprovechar, cuidar o desbloquear algo. possible_new_actors[] son actores, instituciones, lugares, herramientas, reglas, documentos o recursos concretos que conviene verificar o activar. reading_currents[] incluye corrientes de lectura colaborativas (actores/vinculos, evidencia/supuestos, cruces con otros planos, potencial/movimiento) con name, focus, finding y tension. cross_layer_links[] nombra actores o relaciones que conectan esta capa con otras. tensions_between_readings[] conserva desacuerdos o fricciones entre miradas. Nodes/connections solo si aparece un nodo concreto o relación base realmente nueva. No crees nodos abstractos como margen, calma, distancia, ansiedad, decision o maduracion.",
            fb,
            provider=provider,
            lens_type=f"capa_{layer}",
            situation=s,
            entry_id=entry["id"],
            temperature=0.35,
        )
        apply_reading(s, res, entry["id"])
        if res.get("question"):
            add_suggested_question(s, res["question"])
        cycle.append({"lens": f"capa_{layer}", "provider": provider, "label": label, "layer": layer, "focus": focus, "result": res})

    integration_fb = {"tensions": [], "reinforcements": [], "available_resources": [], "new_connections": [], "leverage_moves": [], "most_transformative_layer": None, "readiness": "seguir_observando", "next_question": None, "observation": "No se pudo integrar las capas."}
    integration = call_ai(
        f"{framework_doctrine(s)} IA integradora. No votes una solucion. Integra lecturas de planos estrategicos: que fuerza se mueve en cada plano, que interes propio aparece, que manifestaciones concretas la vuelven visible, que condiciones permitirian aprovecharla, que tensiones quedan abiertas y si conviene actuar minimo, preparar o seguir observando.",
        f"Mapa base:\n{summarize(s)}\n\nLecturas por IA/fuerza:\n{fit_items(cycle, INTEGRATION_BUDGET)}\n\nJSON: observation,available_resources[],new_connections[],leverage_moves[],research_questions[],suggested_sources[],tensions[],reinforcements[],most_transformative_layer,readiness,next_question. No uses ejemplos de otros dominios: adapta todo al relato actual. Distingue declaracion_persona, inferencia_ia, dato_documentado, evidencia_externa, supuesto y pregunta_abierta. available_resources son recursos ya presentes o accesibles. new_connections son cruces entre recursos/fuerzas/planos que antes no se veian. leverage_moves debe ser una lista de objetos, no strings: {{label, purpose, information_generated, cost_score, time_score, risk_score, reversibility_score, status}}. cost_score, time_score, risk_score y reversibility_score son enteros 1..5 calculados de manera independiente para cada movimiento segun su naturaleza concreta; no repitas la misma plantilla entre movimientos educativos, vinculares, economicos, institucionales o practicos. status debe ser disponible: proponés acciones, no certificás su ejecución. No inventes evidencia generada ni movimientos iniciados o completados. readiness debe ser una de: actuar_minimo, preparar_condiciones, seguir_observando, esperar_maduracion."
        + desacuerdos_para_integrar(s),
        integration_fb,
        provider=INTEGRATOR_PROVIDER,
        lens_type="integracion_capas",
        situation=s,
        entry_id=entry["id"],
        temperature=0.25,
    )
    if integration.get("next_question"):
        add_suggested_question(s, integration["next_question"])
    s.setdefault("layer_integrations", []).append({"id": nid(10), "entry_id": entry["id"], "created_at": now(), "provider": INTEGRATOR_PROVIDER, "result": integration})
    s.setdefault("lens_cycles", []).append({"id": nid(10), "entry_id": entry["id"], "created_at": now(), "outputs": cycle, "integration": integration})
    entry["assistant_text"] = build_assistant_text(s, entry, integration, cycle)
    update_maturity(s)
    snapshot(s, entry["id"], changes)
    entry["extracted_changes"] = changes


def choose_next_layer_specs(s, limit=5):
    user_specs = selected_plane_specs(s)
    if s.get("plane_preferences"):
        return user_specs
    existing = []
    layer_aliases = {
        "demanda_comercial": "economica",
        "flujo_de_caja": "economica",
        "soporte_tecnico": "contrato",
        "capacidad_operativa": "operativa",
        "ai_como_recurso": "inteligencia_artificial",
    }
    for v in s.get("layer_views", []) or []:
        layer = v.get("layer") if isinstance(v, dict) else None
        layer = layer_aliases.get(layer, layer)
        if layer and layer not in existing:
            existing.append(layer)
    priority = ["educativa", "vincular", "bienestar", "economica", "infraestructura", "contrato", "poder", "laboral", "operativa", "inteligencia_artificial", "simbolica", "maduracion", "genero_machismo"]
    catalog = framework_force_catalog(s)
    chosen = [layer for layer in priority if layer in catalog and layer not in existing]
    if len(chosen) < limit:
        # Si ya estan todas, volver sobre las menos desarrolladas.
        scored = []
        for v in s.get("layer_views", []) or []:
            if not isinstance(v, dict):
                continue
            richness = len(v.get("research_questions") or []) + len(v.get("node_reinterpretations") or []) + len(v.get("relation_reinterpretations") or []) + len(v.get("ai_tools") or [])
            layer = v.get("layer")
            if layer in catalog:
                scored.append((richness, layer))
        for _, layer in sorted(scored):
            if layer not in chosen:
                chosen.append(layer)
            if len(chosen) >= limit:
                break
    if not chosen:
        chosen = priority[:limit]
    specs = []
    for i, layer in enumerate(chosen[:limit]):
        provider = provider_at(i)
        specs.append({"provider": provider, "layer": layer, "label": f"{PROVIDER_LABELS.get(provider, provider)} · {layer.replace('_',' ')}", "focus": catalog.get(layer, layer)})
    return specs

def fallback_layer_generation(layer, labels):
    human = layer.replace("_", " ")
    return {
        "observation": f"El plano {human} todavía puede abrir nuevas conexiones si se lo investiga sobre el mapa actual.",
        "nodes": [],
        "connections": [],
        "layer_views": [{
            "layer": layer,
            "label": human,
            "interest": "Entender que interes propio podria aprovechar esta fuerza sin intentar controlarla por completo.",
            "question": "Que dato concreto cambiaria el peso de esta fuerza?",
            "research_focus": "Buscar evidencia externa y recursos disponibles antes de convertir esta lectura en conclusion.",
            "conditions_to_develop": ["Identificar que condicion haria aprovechable esta fuerza", "Separar lo que se puede afectar de lo que solo se puede seguir"],
            "leverage": "Aprovechar la corriente con un movimiento minimo que genere informacion nueva.",
            "research_questions": [
                "Que afirmacion de este plano sigue siendo supuesto?",
                "Que actor, institucion o recurso podria confirmar esta fuerza?",
                "Que movimiento minimo generaria informacion verificable?",
            ],
            "ai_tools": ["Buscar fuentes", "Comparar alternativas", "Preparar mensajes o preguntas de verificacion"],
            "node_reinterpretations": [],
            "relation_reinterpretations": [],
            "possible_new_actors": [],
        }],
        "question": "Que evidencia nueva podria confirmar o debilitar esta fuerza?",
        "substantial_change": False,
    }

def generate_more_layers(s, entry=None):
    entry_id = entry["id"] if entry is not None else nid(10)
    entry = entry if entry is not None else {
        "id": entry_id,
        "situation_id": s["id"],
        "created_at": now(),
        "raw_text": "Seguir desplegando planos estrategicos desde el mapa actual.",
        "entry_type": "generacion_capas",
        "extracted_changes": {},
        "user_notes": "",
    }
    if entry not in s.setdefault("entries", []):
        s["entries"].append(entry)
    specs = entry.get("plane_specs") if "plane_specs" in entry else choose_next_layer_specs(s, 5)
    if not specs:
        entry["change_summary"] = "No hay planos seleccionados para recorrer."
        return {}
    cycle = []
    before_nodes, before_connections = len(s.get("nodes", [])), len(s.get("connections", []))
    for spec in specs:
        layer = spec["layer"]
        provider = spec["provider"]
        fallback = fallback_layer_generation(layer, node_label_map(s))
        result = call_ai(
            f"{framework_doctrine(s)} Nueva ronda de planos. Lee solo el plano {layer}. {spec['focus']} Si la persona declaro intereses o alternativas, tomalos como orientacion provisoria, no como conclusion. No repitas lo ya dicho: lee este plano como forma de pensar la situacion desde el marco activo, nombra sus manifestaciones, criterios de lectura, condiciones, cruces, una conexion nueva, un recurso disponible, una pregunta investigable o un actor/institucion que convenga verificar. No decidas por la persona.",
            f"Mapa actual con IDs:\n{summarize(s)}\n\nCaminos relacionales ya detectados:\n{json.dumps((db_derived_relations(s) or {}).get('paths', [])[:8], ensure_ascii=False)}\n\nCapas existentes:\n{fit_items(s.get('layer_views', []), LAYERS_BUDGET)}\n\nJSON: observation,nodes[],connections[],layer_views[],question,substantial_change. Cada connection incluye ademas epistemic_category (declaracion_persona/inferencia_ia/dato_documentado/evidencia_externa/supuesto/condicion/pregunta_abierta) y trace_reason. Devuelve exactamente una layer_view con layer='{layer}', plane/plano, label, force/fuerza, manifestations[]/manifestaciones[], interest/interes, conditions_to_develop[]/condiciones[], leverage/aprovechamiento, question, research_focus, research_questions[], ai_tools[], node_reinterpretations[], relation_reinterpretations[], possible_new_actors[], reading_currents[] (name, focus, finding, tension), cross_layer_links[] (label, description, source_layer, target_layer), tensions_between_readings[]. Nodes y connections solo si son concretos y justificables.",
            fallback,
            provider=provider,
            lens_type=f"expansion_capa_{layer}",
            situation=s,
            entry_id=entry_id,
            temperature=0.42,
        )
        apply_reading(s, result, entry_id)
        if result.get("question"):
            add_suggested_question(s, result["question"])
        cycle.append({"lens": f"expansion_capa_{layer}", "provider": provider, "label": spec["label"], "layer": layer, "focus": spec["focus"], "user_interest": spec.get("user_interest"), "user_alternatives": spec.get("user_alternatives"), "user_force": spec.get("user_force"), "result": result})
    integration_fb = {"observation": "Se abrieron nuevos planos de lectura para investigar sin cerrar la decision.", "available_resources": [], "new_connections": [], "leverage_moves": [], "research_questions": [], "suggested_sources": [], "tensions": [], "reinforcements": [], "most_transformative_layer": None, "readiness": "seguir_observando", "next_question": "Que plano conviene investigar primero con un dato real?"}
    integration = call_ai(
        f"{framework_doctrine(s)} Integra esta ronda nueva de planos. Tu tarea es mostrar como evolucionan las fuerzas, donde se entrecruzan los planos, que intereses o alternativas nuevas aparecen, que recursos disponibles pueden aprovecharse y que movimiento minimo genera informacion verificable. Conserva desacuerdos entre IA si los hay; no cierres la decision.",
        f"Mapa actual:\n{summarize(s)}\n\nPlanos elegidos/propuestos por la persona:\n{fit_items(s.get('plane_preferences', []), PREFERENCES_BUDGET)}\n\nRonda de planos:\n{fit_items(cycle, INTEGRATION_BUDGET)}\n\nJSON: observation,available_resources[],new_connections[],leverage_moves[],research_questions[],suggested_sources[],tensions[],reinforcements[],synergies[],unresolved_disagreements[],most_transformative_layer,readiness,next_question."
        + desacuerdos_para_integrar(s),
        integration_fb,
        provider=INTEGRATOR_PROVIDER,
        lens_type="integracion_expansion_capas",
        situation=s,
        entry_id=entry_id,
        temperature=0.28,
    )
    s.setdefault("lens_cycles", []).append({"id": nid(10), "entry_id": entry_id, "created_at": now(), "outputs": cycle, "integration": integration})
    s.setdefault("layer_integrations", []).append({"id": nid(10), "entry_id": entry_id, "created_at": now(), "provider": INTEGRATOR_PROVIDER, "result": integration})
    if integration.get("next_question"):
        add_suggested_question(s, integration["next_question"])
    changes = {"nodes_added": len(s.get("nodes", [])) - before_nodes, "connections_added": len(s.get("connections", [])) - before_connections, "layers_reviewed": [spec["layer"] for spec in specs]}
    successful = [o['layer'] for o in cycle if o['result'].get('_engine_ok') is not False and o['result'].get('layer_views')]
    entry['plane_results'] = {'completed': successful, 'failed': [o['layer'] for o in cycle if o['layer'] not in successful]}
    entry['change_summary'] = f"Se desarrollaron {len(successful)} de {len(specs)} planos solicitados."
    entry["assistant_text"] = build_assistant_text(s, entry, integration, cycle)
    entry["active_forces"] = [{"provider": spec["provider"], "layer": spec["layer"], "label": spec["label"]} for spec in specs]
    entry["extracted_changes"] = changes
    update_maturity(s)
    snapshot(s, entry_id, changes)
    return changes

def make_situation(text, ref="", framework_id=DEFAULT_FRAMEWORK_ID):
    s = {"entity": "situation", "id": nid(), "title": title_of(text), "created_at": now(), "updated_at": now(), "status": "viva", "reference_person": ref[:120], "metadata": {}, "entries": [], "nodes": [], "connections": [], "ai_lens_runs": [], "reflection_resources": [], "snapshots": [], "suggested_questions": [], "lens_cycles": [], "layer_views": [], "layer_integrations": [], "plane_preferences": []}
    e = {"id": nid(10), "situation_id": s["id"], "created_at": now(), "raw_text": text, "entry_type": "relato_inicial", "extracted_changes": {}, "user_notes": "", "change_summary": "Relato base guardado.", "assistant_text": "Relato base guardado. El marco ya está elegido; todavía falta procesarlo con IA para construir nodos, relaciones, planos y corrientes.", "processing_status": "pendiente"}
    s["entries"].append(e)
    reading = make_analysis_reading(s, framework_id, migrate_from_root=False)
    s["analysis_readings"] = [reading]
    s["active_reading_id"] = reading["id"]
    sync_situation_from_active_reading(s)
    return s

def safe_next_path(value):
    """Solo permite redirigir a una ruta interna relativa (ej. /s/abc123),
    nunca a una URL absoluta ni a //host (evita open redirect tras login)."""
    if not value or not isinstance(value, str):
        return None
    if not value.startswith("/") or value.startswith("//"):
        return None
    if "\\" in value or value.startswith("/\\"):
        return None
    return value

@app.route("/login", methods=["GET","POST"])
def login():
    error = ""
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        # Detrás de nginx la conexión llega desde la propia máquina: la dirección real viene en la cabecera.
        ip = request.remote_addr
        if ip == "127.0.0.1":
            ip = request.headers.get("X-Real-IP", ip)
        if pg_enabled() and accounts.login_blocked(ip, username):
            return render_template("login.html", error="Demasiados intentos. Esperá 15 minutos."), 429
        user = db_authenticate(username, request.form.get("password"))
        if user:
            if pg_enabled():
                accounts.login_succeeded(ip, username)
            session.clear()
            session["logged_in"] = True
            session["user_id"] = user["id"] if isinstance(user, dict) else accounts.ADMIN_ID
            session["session_version"] = user.get("session_version") if isinstance(user, dict) else None
            return redirect(safe_next_path(request.args.get("next")) or url_for("index"))
        if pg_enabled():
            accounts.login_failed(ip, username)
        error = "Datos incorrectos."
    return render_template("login.html", error=error)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/favicon.ico")
def favicon():
    return "", 204

@app.route("/health")
def health():
    db = "disabled"
    healthy = not POSTGRES_REQUIRED
    if pg_enabled():
        try:
            pg_init_schema()
            with pg_conn() as conn, conn.cursor() as cur:
                cur.execute("select 1")
                cur.fetchone()
            db = "postgres"
            healthy = True
        except Exception as exc:
            db = f"postgres_error:{exc.__class__.__name__}"
            healthy = False
    return {"app": "despleg.ar", "ok": healthy, "db": db}, 200 if healthy else 503


@app.get("/presentacion")
def presentacion():
    return render_template("presentacion.html")


def requested_quality_days():
    try:
        return max(1, min(365, int(request.args.get("days", "30"))))
    except (TypeError, ValueError):
        return 30


@app.get("/quality")
@login_required
def quality_monitor():
    if viewer()["role"] != "admin":
        abort(404)
    return render_template("quality.html", report=quality_monitor_data(requested_quality_days()))


@app.get("/api/quality-monitor")
@login_required
def quality_monitor_api():
    if viewer()["role"] != "admin":
        abort(404)
    return quality_monitor_data(requested_quality_days())

@app.route("/")
@login_required
def index():
    return render_template("index.html", situations=list_situations(), framework_options=framework_options())

@app.get("/situations")
@login_required
def situations_index():
    return redirect(url_for("index"))

@app.post("/situations")
@login_required
def create():
    text = request.form.get("raw_text", "").strip()
    if not text:
        return redirect(url_for("index"))
    s = make_situation(text, request.form.get("reference_person", ""), request.form.get("framework_id") or DEFAULT_FRAMEWORK_ID)
    s["owner_id"] = viewer()["id"]
    save_situation(s)
    return redirect(url_for("view", sid=s["id"]))

TRANSCRIBE_MAX_BYTES = 19 * 1024 * 1024  # el servidor web corta en 20 MB

@app.post("/api/transcribe")
@login_required
def transcribe_audio():
    audio = request.files.get("audio")
    if not audio or not audio.filename:
        return {"error": "sin_audio"}, 400
    audio.stream.seek(0, 2)
    size = audio.stream.tell()
    audio.stream.seek(0)
    if size == 0:
        return {"error": "sin_audio"}, 400
    if size > TRANSCRIBE_MAX_BYTES:
        return {"error": "audio_muy_largo"}, 413
    if not (OpenAI and os.getenv("OPENAI_API_KEY")):
        return {"error": "transcripcion_no_disponible"}, 503
    audio.filename = audio.filename or "grabacion.webm"
    attempts = 2
    for attempt in range(1, attempts + 1):
        try:
            c = OpenAI(api_key=os.getenv("OPENAI_API_KEY"), timeout=60)
            r = c.audio.transcriptions.create(model="whisper-1", file=(audio.filename, audio.stream, audio.mimetype), language="es")
            return {"text": (r.text or "").strip()}
        except Exception as exc:
            transient = openai_sdk and isinstance(exc, (openai_sdk.APITimeoutError, openai_sdk.APIConnectionError))
            if transient and attempt < attempts:
                audio.stream.seek(0)
                continue
            if openai_sdk and isinstance(exc, (openai_sdk.APITimeoutError, openai_sdk.APIConnectionError)):
                return {"error": "sin_conexion"}, 504
            if openai_sdk and isinstance(exc, openai_sdk.AuthenticationError):
                return {"error": "transcripcion_no_disponible"}, 503
            if openai_sdk and isinstance(exc, openai_sdk.BadRequestError):
                app.logger.warning("transcripcion rechazada: %s", str(exc)[:300])
                return {"error": "audio_invalido"}, 400
            app.logger.warning("fallo de transcripcion: %s", str(exc)[:300])
            return {"error": "fallo_transcripcion"}, 502

@app.route("/s/<sid>")
@login_required
def view(sid):
    s = resume_orphaned_processing(sid, load_situation(sid))
    if normalize_processing_state(s):
        save_situation(s)
    return render_template("situation.html", s=s, steps=situation_steps(s), ctx=context_package(s), focus=focus_scope_view(s), plane_options=plane_display_options(s), graph=graph_payload(s), node_types=NODE_TYPES, connection_types=CONNECTION_TYPES, states=STATES, framework_options=framework_options())


def focus_scope_view(s):
    """Datos del panel de amplitud de enfoque; los criterios vigentes solo hacen falta si el caso no tiene registro."""
    record = active_focus_scope(s)
    standing = None if record else standing_criteria(list_situations(), exclude_id=s.get("id"))
    base = record or standing or {}
    chosen = {c["key"]: c.get("note", "") if record else "" for c in base.get("criteria", [])}
    if not base:
        chosen = {key: "" for key, _ in BASE_CRITERIA}
    custom = [c for c in base.get("criteria", []) if c["key"].startswith(CUSTOM_PREFIX)][:3]
    return {
        "record": record,
        "standing": standing,
        "history": list(reversed(focus_records(s)))[1:] if record else [],
        "amplitudes": AMPLITUDES,
        "options": [{"key": key, "label": label, "checked": key in chosen, "note": chosen.get(key, ""), "base": key in dict(BASE_CRITERIA)} for key, label in BASE_CRITERIA + EXTRA_CRITERIA],
        "custom": [{"label": c["label"], "note": c.get("note", "") if record else ""} for c in custom] + [{"label": "", "note": ""}] * (3 - len(custom)),
        "criteria_reason": record.get("criteria_reason", "") if record else "",
        "criteria_reading": dict(criteria_reading_state(s), note=CRITERIA_READING_NOTE,
                                 busy=any(e.get("processing_status") == "procesando" for e in s.get("entries", []))),
    }


def criteria_reading_source(s):
    """Relato y aportes de la persona (sin diálogo ni pasos del sistema) que se leen según los criterios."""
    text = "\n\n".join(f"[{(e.get('created_at') or '')[:10]}] {e.get('raw_text', '').strip()}" for e in story_entries(s))
    return text[-6000:]


def run_criteria_reading(s):
    """Lectura «Según tus criterios»: la única llamada a una IA que recibe los criterios de amplitud."""
    record = active_focus_scope(s)
    relato = criteria_reading_source(s) if record else ""
    if not record or not relato:
        return None
    result = call_ai(criteria_reading_system(), criteria_reading_user(record, relato, summarize(s)),
                     {"criterios": [], "queda_afuera": ""}, provider=INTEGRATOR_PROVIDER,
                     lens_type="lectura_criterios", situation=s, temperature=0.2)
    return add_criteria_reading(s, record, result, s.get("active_reading_id"), story_entry_ids(s), now(), nid(10))


@app.post("/s/<sid>/amplitud/leer")
@login_required
def criteria_reading_route(sid):
    s = load_situation(sid)
    if any(e.get("processing_status") == "procesando" for e in s.get("entries", [])):
        return "Esperá a que termine el análisis en curso antes de leer según tus criterios.", 409
    if not active_focus_scope(s):
        return "Primero registrá la amplitud de enfoque y los criterios.", 400
    if not run_criteria_reading(s):
        return "Todavía no hay relato para leer según tus criterios.", 400
    save_situation(s)
    return redirect(url_for("view", sid=sid) + "#lectura-criterios")


@app.post("/s/<sid>/amplitud")
@login_required
def save_focus_scope_route(sid):
    s = load_situation(sid)
    form = request.form
    custom = [(form.get(f"propio_label_{i}", ""), form.get(f"propio_nota_{i}", "")) for i in range(1, 4)]
    criteria = clean_criteria(form.getlist("criteria"), {key: form.get(f"nota_{key}", "") for key in KNOWN_CRITERIA}, custom)
    standing = standing_criteria(list_situations(), exclude_id=sid)
    try:
        _, changed = save_focus_scope(s, form.get("amplitude", ""), criteria, form.get("criteria_reason", ""), form.get("left_out", ""), form.get("change_reason", ""), nid(10), now(), standing, form.get("replaces_id") or None)
    except ValueError as exc:
        return str(exc), 400
    if changed:
        save_situation(s)
    return redirect(url_for("view", sid=sid) + "#amplitud-enfoque")


@app.post("/s/<sid>/readings")
@login_required
def create_reading_route(sid):
    s = load_situation(sid)
    if any(e.get("processing_status") == "procesando" for e in s.get("entries", [])):
        return "Esperá a que termine el análisis antes de cambiar de lectura.", 409
    ensure_analysis_readings(s)
    framework_id = request.form.get("framework_id") or DEFAULT_FRAMEWORK_ID
    for existing in s.get("analysis_readings", []):
        if existing.get("framework_id") == framework_id and not reading_has_content(existing):
            s["active_reading_id"] = existing["id"]
            sync_situation_from_active_reading(s)
            save_situation(s)
            return redirect(url_for("view", sid=sid))
    current = active_reading(s)
    reading = make_analysis_reading(s, framework_id, migrate_from_root=False)
    if current and not reading_has_content(current):
        reading["id"] = current.get("id") or reading["id"]
        reading["created_at"] = current.get("created_at") or reading.get("created_at")
        s["analysis_readings"] = [reading if r.get("id") == current.get("id") else r for r in s.get("analysis_readings", [])]
    else:
        s.setdefault("analysis_readings", []).append(reading)
    s["active_reading_id"] = reading["id"]
    sync_situation_from_active_reading(s)
    save_situation(s)
    return redirect(url_for("view", sid=sid))


@app.post("/s/<sid>/readings/<reading_id>/activate")
@login_required
def activate_reading_route(sid, reading_id):
    s = load_situation(sid)
    if any(e.get("processing_status") == "procesando" for e in s.get("entries", [])):
        return "Esperá a que termine el análisis antes de cambiar de lectura.", 409
    ensure_analysis_readings(s)
    if not any(r.get("id") == reading_id for r in s.get("analysis_readings", [])):
        abort(404)
    s["active_reading_id"] = reading_id
    sync_situation_from_active_reading(s)
    save_situation(s)
    return redirect(url_for("view", sid=sid))


@app.post("/s/<sid>/readings/start")
@login_required
def start_reading_route(sid):
    s = load_situation(sid)
    reading = active_reading(s)
    if not s.get("entries"):
        abort(400)
    if not reading.get("ai_lens_runs") and not reading.get("layer_views"):
        first = s["entries"][0]
        if first.get("processing_status") not in {"procesada", "procesando"}:
            first["processing_status"] = "pendiente"
        launch_processing_job(sid, s)
    return redirect(url_for("view", sid=sid))


@app.post("/s/<sid>/focus/<slug>")
@login_required
def focus_step(sid, slug):
    s = load_situation(sid)
    allowed = {"contar", "evaluar", "desarrollar", "aprovechar"}
    if slug not in allowed:
        abort(404)
    s["method_step"] = slug
    save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/advance/disposicion")
@login_required
def advance_disposition(sid):
    s = load_situation(sid)
    added = build_initial_disposition(s)
    s["method_step"] = "disposicion"
    s.setdefault("entries", []).append({
        "id": nid(10),
        "situation_id": sid,
        "created_at": now(),
        "raw_text": "Pasar a disposición.",
        "entry_type": "paso_metodo",
        "change_summary": "Se ordenó la disposición inicial entre actores.",
        "assistant_text": f"Ahora miramos disposición: cómo se ubican los actores entre sí. Agregué {added} vínculo(s) inicial(es) para empezar a leer dependencias, apoyos y límites.",
        "extracted_changes": {"nodes_added": 0, "connections_added": added},
        "user_notes": "",
        "active_forces": [],
    })
    save_situation(s)
    return redirect(url_for("view", sid=sid))


def selected_plane_preferences(s, limit=3):
    prefs = [p for p in s.get("plane_preferences", []) if p.get("selected")]
    if not prefs:
        prefs = s.get("plane_preferences", [])
    if not prefs:
        fallback = ["educativa", "vincular", "bienestar"]
        catalog = framework_force_catalog(s)
        prefs = [{"layer": layer, "label": layer.replace("_", " ").title(), "focus": catalog.get(layer, "")} for layer in fallback if layer in catalog]
    return prefs[:limit]


def _fallback_potential_views(s):
    now_value = now()
    views = []
    for pref in selected_plane_preferences(s):
        layer = pref.get("layer") or "plano"
        label = pref.get("label") or layer.replace("_", " ").title()
        views.append({
            "layer": layer,
            "label": label,
            "plane": label,
            "force": pref.get("force") or "Fuerza a precisar en este plano",
            "manifestations": [],
            "interest": pref.get("interest") or "Comprender que interes conviene cuidar antes de intervenir.",
            "conditions_to_develop": [
                "Separar declaracion de la persona, inferencia de la IA, dato documentado y evidencia externa.",
                "Verificar que datos faltan antes de convertir el plano en recomendacion.",
            ],
            "leverage": "Abrir una investigacion minima y reversible sobre este plano.",
            "question": pref.get("question") or "Que dato concreto haria mas confiable la lectura de este plano?",
            "research_focus": pref.get("notes") or "Identificar senales verificables, preguntas abiertas y fuentes posibles sin cerrar la decision.",
            "research_questions": [
                "Que afirmaciones vienen del relato y cuales estan documentadas?",
                "Que fuente externa podria confirmar o debilitar esta lectura?",
                "Que movimiento minimo generaria informacion nueva sin comprometer la decision?",
            ],
            "ai_tools": [
                "Preparar preguntas para entrevistas o reuniones",
                "Ordenar datos relatados, datos documentados y evidencia externa",
                "Comparar alternativas con criterios explicitos y trazables",
            ],
            "possible_new_actors": [],
            "node_reinterpretations": [],
            "relation_reinterpretations": [],
            "updated_at": now_value,
        })
    return views


def ensure_context_potential(s, entry_id=None):
    if s.get("layer_views"):
        return 0
    prefs = selected_plane_preferences(s)
    fallback = {"observation": "Primera lectura de planos seleccionados.", "layer_views": _fallback_potential_views(s), "question": "", "substantial_change": False}
    result = call_ai(
        f"{framework_doctrine(s)} Primera lectura de potencial. Para cada plano seleccionado por la persona, mira el relato real de la situacion (no genérico) y devolvé fuerza en movimiento, manifestaciones concretas, interés propio, condiciones a desarrollar y una pregunta que oriente la lectura. No decidas por la persona ni cierres la situación.",
        f"Planos seleccionados:\n{json.dumps(prefs, ensure_ascii=False)}\n\nMapa actual:\n{summarize(s)}\n\nRelato:\n{(s.get('entries') or [{}])[0].get('raw_text','')[:2000]}\n\nJSON: observation, layer_views[] (uno por plano, con layer, plane, label, force, manifestations[], interest, conditions_to_develop[], leverage, question, research_focus, research_questions[], ai_tools[], reading_currents[], cross_layer_links[], tensions_between_readings[]), question, substantial_change.",
        fallback,
        provider=provider_for(s),
        lens_type="lectura_potencial_inicial",
        situation=s,
        entry_id=entry_id,
        temperature=0.3,
    )
    if not result.get("_engine_ok") and not s.get("layer_views"):
        # Primera siembra: si la IA falló y todavía no hay nada, aplicar
        # igual el fallback (la protección de apply_layer_views está pensada
        # para no pisar lecturas reales previas, no para bloquear la semilla inicial).
        forced = dict(result)
        forced["_engine_ok"] = True
        apply_layer_views(s, forced)
    else:
        apply_layer_views(s, result)
    return len(s.get("layer_views", []))


def ensure_context_research(s, entry_id=None):
    added = ensure_context_potential(s, entry_id=entry_id)
    views = s.get("layer_views", [])
    fallback = {
        "layer_views": [
            {"layer": v.get("layer"), "research_focus": "Convertir preguntas abiertas en fuentes verificables y movimientos minimos.", "research_questions": ["Que afirmacion de este plano sigue siendo supuesto?", "Que actor o institucion podria confirmar esta fuerza?"], "ai_tools": ["Preparar preguntas para entrevistas o reuniones", "Ordenar datos relatados, dato documentado y evidencia externa", "Comparar alternativas con criterios explicitos"]}
            for v in views
        ],
        "research_questions": ["Que fuente externa falta?", "Que supuesto conviene revisar primero?"],
    }
    result = call_ai(
        f"{framework_doctrine(s)} Etapa de investigación: para cada plano ya leído, señalá qué falta verificar, qué preguntas de investigación son concretas para esta situación (no genéricas) y en qué puede ayudar una IA a buscar o comparar información.",
        f"Planos actuales:\n{fit_items(views, LAYERS_BUDGET)}\n\nMapa:\n{summarize(s)}\n\nJSON: layer_views[] (uno por plano existente, con layer, research_focus, research_questions[], ai_tools[]), research_questions[] (generales de la situación).",
        fallback,
        provider=provider_for(s),
        lens_type="investigacion_planos",
        situation=s,
        entry_id=entry_id,
        temperature=0.32,
    )
    apply_layer_views(s, result)
    new_questions = compact_items(result.get("research_questions"), 8)
    if new_questions:
        for q in reversed(new_questions):
            add_suggested_question(s, q, limit=12)
    return added


def ensure_context_leverage(s, entry_id=None):
    ensure_context_research(s, entry_id=entry_id)
    fallback = {
        "observation": "La situacion todavia no pide una decision cerrada. Pide preparar condiciones, verificar datos y elegir movimientos minimos que generen informacion nueva.",
        "available_resources": ["Relato inicial", "Actores identificados", "Preguntas abiertas", "Planos seleccionados"],
        "new_connections": ["Relato -> preguntas verificables", "Planos -> movimientos minimos", "Actores -> fuentes de contraste"],
        "leverage_moves": [
            {"label": "Registrar una conversacion situada", "purpose": "Precisar malestares, intereses o tensiones concretas.", "information_generated": "Declaraciones mas especificas y preguntas mejor formuladas.", "cost_score": 1, "time_score": 1, "risk_score": 1, "reversibility_score": 5, "status": "disponible"},
            {"label": "Consultar una fuente externa", "purpose": "Distinguir dato relatado de informacion verificable.", "information_generated": "Dato documentado o evidencia externa para el mapa.", "cost_score": 2, "time_score": 2, "risk_score": 1, "reversibility_score": 5, "status": "disponible"},
            {"label": "Comparar alternativas con criterios", "purpose": "Evitar que la decision quede atrapada en una oposicion binaria.", "information_generated": "Criterios, supuestos y umbrales de cambio.", "cost_score": 2, "time_score": 2, "risk_score": 2, "reversibility_score": 4, "status": "disponible"},
        ],
        "research_questions": ["Que fuente externa falta?", "Que supuesto conviene revisar primero?", "Que condicion cambiaria el estado de la situacion?"],
        "readiness": "preparar_condiciones",
        "next_question": "Que movimiento minimo puede generar informacion verificable sin forzar la decision?",
    }
    integration = call_ai(
        f"{framework_doctrine(s)} Etapa de aprovechamiento. Mirá el mapa y los planos ya leídos y proponé movimientos mínimos reversibles concretos para ESTA situación (no genéricos), con su costo/tiempo/riesgo/reversibilidad relativos y qué información generaría cada uno. No recomiendes una decisión final; indicá si conviene preparar condiciones, investigar o esperar.",
        f"Mapa:\n{summarize(s)}\n\nPlanos:\n{fit_items(s.get('layer_views', []), LAYERS_BUDGET)}\n\nJSON: observation, available_resources[], new_connections[], leverage_moves[] (label, purpose, information_generated, cost_score 1-5, time_score 1-5, risk_score 1-5, reversibility_score 1-5, status), research_questions[], readiness (uno de: seguir_observando/preparar_condiciones/actuar_minimo), next_question.",
        fallback,
        provider=INTEGRATOR_PROVIDER,
        lens_type="aprovechamiento_movimientos",
        situation=s,
        entry_id=entry_id,
        temperature=0.3,
    )
    s.setdefault("lens_cycles", []).append({"id": nid(10), "entry_id": entry_id or "paso_aprovechamiento", "created_at": now(), "outputs": [], "integration": integration})
    s.setdefault("layer_integrations", []).append({"id": nid(10), "entry_id": entry_id or "paso_aprovechamiento", "created_at": now(), "provider": integration.get("_engine_used", INTEGRATOR_PROVIDER), "result": integration})
    return len(integration.get("leverage_moves") or [])


@app.post("/s/<sid>/advance/potencial")
@login_required
def advance_potential(sid):
    s = load_situation(sid)
    entry_id = nid(10)
    added = ensure_context_potential(s, entry_id=entry_id)
    s["method_step"] = "potencial"
    s.setdefault("entries", []).append({
        "id": entry_id, "situation_id": sid, "created_at": now(), "raw_text": "Pasar a potencial.",
        "entry_type": "paso_metodo", "change_summary": "Se identificaron potenciales iniciales.",
        "assistant_text": f"Ahora miramos potencial: qué posibilidad contiene la disposición actual. Agregué {added} lectura(s) inicial(es).",
        "extracted_changes": {"nodes_added": 0, "connections_added": 0}, "user_notes": "", "active_forces": []
    })
    save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/advance/investigacion")
@login_required
def advance_research(sid):
    s = load_situation(sid)
    entry_id = nid(10)
    ensure_context_research(s, entry_id=entry_id)
    s["method_step"] = "investigacion"
    s.setdefault("entries", []).append({
        "id": entry_id, "situation_id": sid, "created_at": now(), "raw_text": "Pasar a investigación.",
        "entry_type": "paso_metodo", "change_summary": "Se ordenaron preguntas de investigación.",
        "assistant_text": "Ahora investigamos: qué datos faltan, quién puede responderlos y cómo puede ayudar la IA.",
        "extracted_changes": {"nodes_added": 0, "connections_added": 0}, "user_notes": "", "active_forces": []
    })
    save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/advance/aprovechamiento")
@login_required
def advance_leverage(sid):
    s = load_situation(sid)
    entry_id = nid(10)
    ensure_context_leverage(s, entry_id=entry_id)
    s["method_step"] = "aprovechamiento"
    s.setdefault("entries", []).append({
        "id": entry_id, "situation_id": sid, "created_at": now(), "raw_text": "Mirar aprovechamiento.",
        "entry_type": "paso_metodo", "change_summary": "Se propusieron formas de aprovechar sin forzar.",
        "assistant_text": "Ahora miramos aprovechamiento: no cerrar por ansiedad, sino elegir un movimiento minimo, reversible o indirecto si la situacion ya da margen.",
        "extracted_changes": {"nodes_added": 0, "connections_added": 0}, "user_notes": "", "active_forces": []
    })
    save_situation(s)
    return redirect(url_for("view", sid=sid))


def ensure_context_interests(s, entry_id=None):
    if not s.get("layer_views"):
        ensure_context_potential(s, entry_id=entry_id)
    if not s.get("connections"):
        build_initial_disposition(s)
    return len(s.get("layer_views", []))

@app.post("/s/<sid>/advance/intereses")
@login_required
def advance_interests(sid):
    s = load_situation(sid)
    entry_id = nid(10)
    added = ensure_context_interests(s, entry_id=entry_id)
    s["method_step"] = "intereses"
    s.setdefault("entries", []).append({
        "id": entry_id, "situation_id": sid, "created_at": now(), "raw_text": "Pasar a intereses.",
        "entry_type": "paso_metodo", "change_summary": "Se precisaron intereses iniciales.",
        "assistant_text": f"Ahora miramos intereses: qué quiere, necesita o intenta cuidar cada actor. Hay {added} interés(es) inicial(es) para revisar.",
        "extracted_changes": {"nodes_added": 0, "connections_added": 0}, "user_notes": "", "active_forces": []
    })
    save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/advance/analisis")
@login_required
def advance_analysis(sid):
    s = load_situation(sid)
    entry_id = nid(10)
    added = build_initial_disposition(s)
    ensure_context_interests(s, entry_id=entry_id)
    s["method_step"] = "analisis"
    s.setdefault("entries", []).append({
        "id": entry_id, "situation_id": sid, "created_at": now(), "raw_text": "Evaluar la situacion.",
        "entry_type": "paso_metodo", "change_summary": "Se evaluo la disposicion de la situacion.",
        "assistant_text": f"Estoy evaluando la situacion: actores, condiciones, indicios y relaciones que pueden cambiar el curso. Agregue {added} vinculo(s) para leer la disposicion.",
        "extracted_changes": {"nodes_added": 0, "connections_added": added}, "user_notes": "", "active_forces": []
    })
    save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/advance/desarrollo")
@login_required
def advance_development(sid):
    s = load_situation(sid)
    entry_id = nid(10)
    ensure_context_leverage(s, entry_id=entry_id)
    s["method_step"] = "desarrollo"
    s.setdefault("entries", []).append({
        "id": entry_id, "situation_id": sid, "created_at": now(), "raw_text": "Desarrollar condiciones.",
        "entry_type": "paso_metodo", "change_summary": "Se ordenaron condiciones a desarrollar.",
        "assistant_text": "Ahora desarrollamos condiciones: que investigar, que preparar, que fuerza conviene avivar o atenuar y que puede madurar sin forzar.",
        "extracted_changes": {"nodes_added": 0, "connections_added": 0}, "user_notes": "", "active_forces": []
    })
    save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.route("/s/<sid>/grafica")
@login_required
def graph_view(sid):
    s = load_situation(sid)
    return render_template("graph.html", s=s, graph=graph_payload(s), node_types=NODE_TYPES, connection_types=CONNECTION_TYPES, states=STATES)

@app.post("/s/<sid>/planes")
@login_required
def update_planes_route(sid):
    s = load_situation(sid)
    if any(e.get("processing_status") == "procesando" for e in s.get("entries", [])):
        return "Hay un análisis en curso. Esperá a que termine para cambiar los planos.", 409
    prefs = update_plane_preferences_from_form(s, request.form)
    selected_count = sum(1 for p in prefs if p.get("selected"))
    s.setdefault("entries", []).append({
        "id": nid(10),
        "situation_id": sid,
        "created_at": now(),
        "raw_text": "La persona ajustó planos de análisis, intereses y alternativas.",
        "entry_type": "configuracion_planos",
        "change_summary": f"Se seleccionaron {selected_count} plano(s) para orientar los recorridos de IA.",
        "assistant_text": "Tomo estos planos como orientación. Las IA los van a recorrer para ver fuerzas, cruces, intereses, alternativas, recursos disponibles y aprovechamientos posibles.",
        "extracted_changes": {"planes_configurados": len(prefs), "planes_seleccionados": selected_count},
        "user_notes": "",
        "active_forces": [{"provider": "", "layer": p.get("layer"), "label": p.get("label")} for p in prefs if p.get("selected")],
    })
    update_maturity(s)
    save_situation(s)
    if request.form.get("run_ai"):
        queue_plane_generation(sid, s)
    return redirect(url_for("view", sid=sid) + "#tab-fuerzas")

@app.post("/s/<sid>/layers/generate")
@login_required
def generate_layers_route(sid):
    s = load_situation(sid)
    if any(e.get("processing_status") == "procesando" for e in s.get("entries", [])):
        return "Ya hay un análisis en curso.", 409
    queue_plane_generation(sid, s)
    return redirect(url_for("view", sid=sid) + "#tab-fuerzas")


def queue_plane_generation(sid, s):
    specs = choose_next_layer_specs(s)
    if not specs:
        return False
    entry = {'id': nid(10), 'situation_id': sid, 'created_at': now(),
             'entry_type': 'generacion_capas', 'review_reading_id': s['active_reading_id'],
             'raw_text': 'Recorrer los planos seleccionados del contexto.',
             'plane_specs': specs, 'processing_status': 'pendiente',
             'change_summary': 'Recorrido de planos guardado para analizar.', 'extracted_changes': {}, 'user_notes': ''}
    s.setdefault('entries', []).append(entry)
    return launch_processing_job(sid, s)


def dialogue_history(s, limit=6):
    items = []
    for entry in (s.get("entries") or [])[-limit:]:
        raw = (entry.get("raw_text") or "").strip()
        assistant = (entry.get("assistant_text") or entry.get("change_summary") or "").strip()
        if raw:
            items.append(raw)
        if assistant:
            items.append(assistant)
    return items


def build_dialogue_reply(s, text):
    normalized = normalized_entry_text(text)
    if "no me contest" in normalized or "no contestas" in normalized:
        return "Tenés razón: estoy guardando tus mensajes, pero todavía no hice un análisis de esta entrada. Para obtener una lectura, usá el botón de preparar o actualizar lectura."
    if is_conversational_entry(text):
        return "Mensaje guardado. Podés revisar la lectura disponible o agregar un dato concreto sobre la situación para actualizarla."
    return "Guardé tu aporte. Todavía no lo analicé: al actualizar la lectura se incorporará junto con el contexto anterior."


@app.post("/s/<sid>/entries")
@login_required
def entry(sid):
    s = load_situation(sid)
    text = request.form.get("raw_text", "").strip()
    if text:
        last = (s.get("entries") or [None])[-1]
        age = _iso_age_minutes(last.get("created_at")) if last else None
        if last and (last.get("raw_text") or "").strip() == text and age is not None and age < 2:
            return redirect(url_for("view", sid=sid, guardado="repetido") + "#agregar-cambio")
        conversational = is_conversational_entry(text)
        e = {
            "id": nid(10),
            "situation_id": sid,
            "created_at": now(),
            "raw_text": text,
            "entry_type": "conversacion" if conversational else "cambio",
            "extracted_changes": {},
            "user_notes": "",
            "processing_status": "conversacion" if conversational else "pendiente",
            "change_summary": "Mensaje de diálogo guardado." if conversational else "Entrada guardada sin procesar todavía.",
            "assistant_text": build_dialogue_reply(s, text),
        }
        s.setdefault("entries", []).append(e)
        save_situation(s)
        return redirect(url_for("view", sid=sid, guardado="aporte") + "#agregar-cambio")
    return redirect(url_for("view", sid=sid))


PROCESSING_LOCK = threading.Lock()
PROCESSING_SITUATIONS = set()


def _iso_age_minutes(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - parsed).total_seconds() / 60
    except Exception:
        return None


def entry_needs_processing(s, entry):
    if entry.get("review_reading_id") and entry["review_reading_id"] != s.get("active_reading_id"):
        return False
    status = entry.get("processing_status")
    if entry.get("entry_type") == "conversacion" or status == "conversacion":
        return False
    if status == "pendiente":
        return True
    if status == "procesando":
        age = _iso_age_minutes(entry.get("processing_started_at"))
        return age is not None and age > 20
    return (
        not status
        and entry.get("entry_type") == "relato_inicial"
        and not s.get("nodes")
        and not s.get("layer_views")
    )


def normalize_processing_state(s, max_minutes=20):
    changed = False
    for entry in s.get("entries", []):
        if entry.get("processing_status") != "procesando":
            continue
        age = _iso_age_minutes(entry.get("processing_started_at"))
        if age is not None and age > max_minutes:
            entry["processing_status"] = "pendiente"
            entry["assistant_text"] = "El procesamiento anterior no terminó. La entrada quedó guardada para reintentar."
            entry["processing_error"] = "processing_timeout"
            changed = True
    return changed


def save_background_situation(s):
    if not pg_enabled():
        return save_situation(s)
    connection = open_case_lock(s["id"])
    try:
        return save_situation(s)
    finally:
        connection.close()


def _process_pending_entries_once(sid):
    s = load_situation(sid)
    processed = 0
    for index, e in enumerate(s.get("entries", [])):
        if e.get("review_reading_id") and e["review_reading_id"] != s.get("active_reading_id"):
            continue
        if e.get("processing_status") == "procesando":
            before_entry = deepcopy(s)
            try:
                process_entry(s, e)
                record_entry_comparison(before_entry, s, e, now())
                review_reading = next((r for r in s.get('analysis_readings', []) if r.get('id') == s.get('active_reading_id')), None)
                new_runs = s.get('ai_lens_runs', [])[len(before_entry.get('ai_lens_runs', [])):]
                if review_reading is not None and new_runs and not any(r.get('fallback_used') for r in new_runs):
                    review_reading['applied_review_ids'] = [r['id'] for r in active_reviews(s)]
                e["processing_status"] = "procesada"
                e.pop("processing_attempts", None)
                e["assistant_text"] = e.get("change_summary") or "Entrada procesada con IA."
                e.pop("processing_error", None)
                processed += 1
                save_background_situation(s)
            except pg_storage.ConcurrentUpdateError:
                raise
            except Exception as exc:
                # Discard partial changes from the failed entry before allowing a retry.
                s = before_entry
                failed = s["entries"][index]
                failed["processing_status"] = "error"
                failed["assistant_text"] = "No pude procesar esta entrada todavía. Quedó guardada para reintentar."
                failed["processing_error"] = exc.__class__.__name__
                for waiting in s["entries"][index + 1:]:
                    if waiting.get("processing_status") == "procesando":
                        waiting["processing_status"] = "pendiente"
                        waiting.pop("processing_started_at", None)
                        waiting["assistant_text"] = "Entrada guardada. El análisis quedó pendiente porque una entrada anterior falló."
                save_background_situation(s)
                break
    if processed:
        reading = active_reading(s)
        if reading and reading.get("status") == "no_iniciada":
            reading["status"] = "en_desarrollo"
        update_maturity(s)
        if active_focus_scope(s):
            try:
                run_criteria_reading(s)
            except Exception:
                # Si falla, la lectura principal ya está guardada; se puede pedir de nuevo desde el panel.
                pass
        save_background_situation(s)


MAX_PROCESSING_ATTEMPTS = 3
ORPHAN_AFTER_MINUTES = 1


def job_lock_key(sid):
    return case_lock_key("analisis:" + sid)


def try_job_lock(sid):
    """Candado en la base que dura lo que dura el análisis, visible para todos los procesos."""
    connection = pg_conn()
    connection.autocommit = True
    with connection.cursor() as cur:
        cur.execute("select pg_try_advisory_lock(%s)", (job_lock_key(sid),))
        if cur.fetchone()[0]:
            return connection
    connection.close()
    return None


def orphaned_entries(s):
    found = []
    for e in s.get("entries", []):
        if e.get("processing_status") != "procesando":
            continue
        age = _iso_age_minutes(e.get("processing_started_at"))
        if age is not None and age >= ORPHAN_AFTER_MINUTES:
            found.append(e)
    return found


def resume_orphaned_processing(sid, s):
    """Si figura «procesando» y ningún proceso tiene el candado, el análisis se cortó: retomarlo."""
    if not pg_enabled() or not orphaned_entries(s):
        return s
    case_lock = open_case_lock(sid)
    try:
        s = load_situation(sid)
        orphans = orphaned_entries(s)
        free = try_job_lock(sid) if orphans else None
        if free is None:
            return s
        free.close()
        with PROCESSING_LOCK:
            PROCESSING_SITUATIONS.discard(sid)
        for e in orphans:
            if e.get("processing_attempts", 1) >= MAX_PROCESSING_ATTEMPTS:
                e["processing_status"] = "error"
                e["processing_error"] = "processing_interrupted"
                e["assistant_text"] = "El análisis se interrumpió varias veces. La entrada quedó guardada para reintentar."
            else:
                e["processing_status"] = "pendiente"
        if not launch_processing_job(sid, s):
            save_situation(s)
        return s
    finally:
        case_lock.close()


def process_pending_entries_job(sid):
    job_lock = None
    try:
        if pg_enabled():
            job_lock = try_job_lock(sid)
            if job_lock is None:
                return
        for attempt in range(3):
            try:
                _process_pending_entries_once(sid)
                return
            except pg_storage.ConcurrentUpdateError:
                if attempt == 2:
                    raise
    finally:
        if job_lock is not None:
            job_lock.close()
        with PROCESSING_LOCK:
            PROCESSING_SITUATIONS.discard(sid)


def launch_processing_job(sid, s):
    pending = [e for e in s.get("entries", []) if entry_needs_processing(s, e)]
    if not pending:
        return False

    with PROCESSING_LOCK:
        if sid in PROCESSING_SITUATIONS:
            return False
        PROCESSING_SITUATIONS.add(sid)

    for e in pending:
        e["processing_status"] = "procesando"
        e["processing_started_at"] = now()
        e["processing_attempts"] = e.get("processing_attempts", 0) + 1
        e["assistant_text"] = "Procesando con IA. Podés volver a esta situación en unos segundos."
        e.pop("processing_error", None)
    try:
        save_situation(s)
        worker = threading.Thread(target=process_pending_entries_job, args=(sid,), daemon=True)
        worker.start()
    except Exception:
        with PROCESSING_LOCK:
            PROCESSING_SITUATIONS.discard(sid)
        raise
    return True


@app.post("/s/<sid>/entries/process")
@login_required
def process_pending_entries_route(sid):
    s = load_situation(sid)
    launch_processing_job(sid, s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/entries/retry")
@login_required
def retry_failed_entries_route(sid):
    s = load_situation(sid)
    if any(e.get("processing_status") == "procesando" for e in s.get("entries", [])):
        return "Todavía hay un análisis en curso. Esperá a que termine antes de reintentar.", 409
    failed = [e for e in s.get("entries", []) if e.get("processing_status") == "error" and e.get("entry_type") != "conversacion"]
    if failed:
        for e in failed:
            e["processing_status"] = "pendiente"
            e.pop("processing_attempts", None)
        launch_processing_job(sid, s)
    return redirect(url_for("view", sid=sid))


@app.get("/s/<sid>/processing-status")
@login_required
def processing_status_route(sid):
    s = resume_orphaned_processing(sid, load_situation(sid))
    entries = visible_entries(s)
    counts = {state: sum(e.get("processing_status") == state for e in entries)
              for state in ("pendiente", "procesando", "procesada", "error")}
    response = app.json.response(counts)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/s/<sid>/reviews")
@login_required
def save_review_route(sid):
    s = load_situation(sid)
    if request.form.get('reading_id') != s.get('active_reading_id'):
        return 'La lectura activa cambió. Recargá la página antes de guardar la revisión.', 409
    try:
        review, changed = save_review(s, request.form.get('statement', ''), request.form.get('verdict', ''), request.form.get('note', ''), nid(10), now(), request.form.get('replaces_id') or None)
    except ValueError as exc:
        return str(exc), 400
    if changed:
        save_situation(s)
        return redirect(url_for('view', sid=sid, guardado='correccion') + '#human-reviews')
    return redirect(url_for('view', sid=sid) + '#human-reviews')


@app.post("/s/<sid>/reviews/process")
@login_required
def process_reviews_route(sid):
    s = load_situation(sid)
    if request.form.get('reading_id') != s.get('active_reading_id'):
        return 'La lectura activa cambió. Recargá la página.', 409
    if any(e.get('processing_status') == 'procesando' for e in s.get('entries', [])):
        return 'Ya hay un análisis en curso.', 409
    if reviews_need_processing(s):
        if not any(e.get('entry_type') == 'revision_humana' and e.get('review_reading_id') == s['active_reading_id'] and e.get('processing_status') in {'pendiente', 'error'} for e in s.get('entries', [])):
            s.setdefault('entries', []).append({'id': nid(10), 'situation_id': sid, 'created_at': now(), 'entry_type': 'revision_humana', 'review_reading_id': s['active_reading_id'], 'raw_text': 'Revisar la interpretación actual del contexto tomando en cuenta las revisiones humanas guardadas en esta lectura.', 'processing_status': 'pendiente', 'change_summary': 'Revisiones guardadas, pendientes de aplicar.', 'extracted_changes': {}, 'user_notes': ''})
        for e in s['entries']:
            if e.get('entry_type') == 'revision_humana' and e.get('review_reading_id') == s['active_reading_id'] and e.get('processing_status') == 'error':
                e['processing_status'] = 'pendiente'
        launch_processing_job(sid, s)
    return redirect(url_for('view', sid=sid))


@app.post("/s/<sid>/nodes")
@login_required
def manual_node(sid):
    s = load_situation(sid)
    add_node(s, request.form, None)
    update_maturity(s)
    save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/nodes/<node_id>")
@login_required
def update_node(sid, node_id):
    s = load_situation(sid)
    n = node_by_id(s, node_id)
    if n:
        n["label"] = request.form.get("label", n["label"])[:80]
        n["node_type"] = choice(request.form.get("node_type"), NODE_TYPES, n["node_type"])
        n["state"] = choice(request.form.get("state"), STATES, n["state"])
        n["description"] = request.form.get("description", n.get("description", ""))[:700]
        n["updated_at"] = now()
        update_maturity(s)
        save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/connections")
@login_required
def manual_connection(sid):
    s = load_situation(sid)
    add_connection(s, request.form, None)
    update_maturity(s)
    save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/connections/<connection_id>")
@login_required
def update_connection(sid, connection_id):
    s = load_situation(sid)
    c = connection_by_id(s, connection_id)
    ids = {n["id"] for n in s.get("nodes", [])}
    if c:
        src = request.form.get("source_node_id", c["source_node_id"])
        dst = request.form.get("target_node_id", c["target_node_id"])
        if src in ids and dst in ids and src != dst:
            c["source_node_id"] = src
            c["target_node_id"] = dst
        c["relation_type"] = choice(request.form.get("relation_type"), CONNECTION_TYPES, c["relation_type"])
        c["state"] = choice(request.form.get("state"), STATES, c["state"])
        c["description"] = request.form.get("description", c.get("description", ""))[:500]
        c["updated_at"] = now()
        update_maturity(s)
        save_situation(s)
    return redirect(url_for("view", sid=sid))

@app.post("/s/<sid>/resource")
@login_required
def resource(sid):
    s = load_situation(sid)
    fb = {
        "resource_type": "guia_potencial",
        "title": "Qué leer ahora",
        "disposition_to_read": "Qué parte de la disposición actual está ordenando el resto de la situación.",
        "force_to_watch": "Qué fuerza está creciendo o perdiendo peso.",
        "fertile_connection": "Qué conexión entre nodos podría abrir margen de maniobra.",
        "maturation_condition": "Qué condición mostraría que la situación maduró un poco más.",
        "do_not_force": "Qué cierre conviene no precipitar todavía.",
        "next_question": "Qué tendría que cambiar para que la situación pida acción y no solo observación?",
        "reason_for_selection": "Orientar la lectura del potencial sin convertirla en consejo."
    }
    r = call_ai(
        f"{framework_doctrine(s)} No escribas anécdotas ni parábolas. Señalá qué partes del potencial de situación conviene leer mientras la persona va tomando la decisión. No des una orden ni una recomendación final.",
        f"Mapa actual:\n{summarize(s)}\n\nMaduración:\n{json.dumps(s.get('current_maturity_state',{}), ensure_ascii=False)}\n\nJSON: resource_type='guia_potencial', title, disposition_to_read, force_to_watch, fertile_connection, maturation_condition, do_not_force, next_question, reason_for_selection.",
        fb, provider=provider_for(s), lens_type="guia_lectura_potencial", situation=s, temperature=0.35
    )
    r["resource_type"] = "guia_potencial"
    s.setdefault("reflection_resources", []).insert(0, {"id": nid(10), "created_at": now(), "user_response": "", **r})
    save_situation(s)
    return redirect(url_for("view", sid=sid))


AVISO_IA = ("Contiene texto generado por inteligencia artificial (lecturas, relaciones, preguntas). "
            "No está verificado y puede tener errores.")
AVISO_IA_MD = f"<!-- contenido-generado-por-ia: si -->\n> **Aviso:** {AVISO_IA}\n\n"


def tiene_contenido_de_ia(s):
    runs = list(s.get("ai_lens_runs") or [])
    for reading in s.get("analysis_readings") or []:
        runs += reading.get("ai_lens_runs") or []
    return any(not r.get("fallback_used") for r in runs)


@app.route("/s/<sid>/export/contexto.md")
@login_required
def export_context_markdown(sid):
    s = load_situation(sid)
    body = context_markdown(s, request.args.get("modo", "complete"))
    anonimizar = request.args.get("anonimizar") in {"1", "si", "true"}
    if anonimizar:
        body, counts = anonymize_export_text(body)
        total = sum(counts.values())
        note = (
            f"\n\n---\n**Identificadores ocultos:** se reemplazaron {total} coincidencias "
            f"({counts['emails']} email(s), {counts['cuit_cuil']} CUIT/CUIL, {counts['dni']} DNI, "
            f"{counts['telefonos']} telefono(s)). Esto NO detecta nombres propios, direcciones, "
            f"instituciones ni montos: revisa el documento a mano antes de compartirlo fuera de tu entorno.\n"
        )
        body += note
    if tiene_contenido_de_ia(s):
        body = AVISO_IA_MD + body
    filename = re.sub(r"[^a-zA-Z0-9_-]+", "-", s.get("title", "contexto")).strip("-").lower() or "contexto"
    return Response(body, mimetype="text/markdown; charset=utf-8", headers={"Content-Disposition": f"attachment; filename={filename}-contexto.md"})

def reading_export_summary(reading):
    """Datos de una lectura para exportar, sin las corridas de IA ni sus respuestas crudas."""
    keep = {k: reading.get(k) for k in ("id", "title", "framework_id", "framework_version", "status", "created_at", "updated_at", "applied_review_ids") if k in reading}
    keep["analisis_de_ia_registrados"] = len(reading.get("ai_lens_runs") or [])
    keep["planos"] = [v.get("layer") for v in reading.get("layer_views") or [] if isinstance(v, dict) and v.get("layer")]
    return keep


@app.route("/s/<sid>/export/contexto.json")
@login_required
def export_context_json(sid):
    s = load_situation(sid)
    data = context_package(s)
    # La lectura completa (con cada respuesta cruda de la IA) iba dos veces y hacía pesar el archivo
    # más de un megabyte; el contexto ya está en nodos, relaciones, planos y afirmaciones.
    data["reading"] = reading_export_summary(data.get("reading") or {})
    data["readings"] = [reading_export_summary(r) for r in data.get("readings") or [] if isinstance(r, dict)]
    anonimizar = request.args.get("anonimizar") in {"1", "si", "true"}
    if anonimizar:
        data, counts = anonymize_export_data(data)
        data["anonimizacion"] = {
            "reemplazos": counts,
            "total": sum(counts.values()),
            "alcance": "Solo correos, CUIT/CUIL, DNI con puntos y teléfonos. No detecta nombres, direcciones, instituciones ni montos.",
        }
    if tiene_contenido_de_ia(s):
        data["contenido_generado_por_ia"] = {"incluye": True, "aviso": AVISO_IA}
    body = json.dumps(data, ensure_ascii=False, indent=2)
    filename = re.sub(r"[^a-zA-Z0-9_-]+", "-", s.get("title", "contexto")).strip("-").lower() or "contexto"
    return Response(body, mimetype="application/json; charset=utf-8", headers={"Content-Disposition": f"attachment; filename={filename}-contexto.json"})

@app.route("/s/<sid>/db/relaciones.json")
@login_required
def export_db_relations_json(sid):
    s = load_situation(sid)
    body = json.dumps(db_derived_relations(s), ensure_ascii=False, indent=2, default=str)
    return Response(body, mimetype="application/json; charset=utf-8")

@app.route("/s/<sid>/moment")
@login_required
def moment(sid):
    s = load_situation(sid)
    fb = {"growing_forces": [], "weakening_forces": [], "fertile_connections": [], "missing_conditions": [], "if_act_now": "Podria mover algo, pero conviene no forzar.", "if_wait": "Podrian estabilizarse fuerzas todavía inciertas.", "minimal_reversible_action": "Una conversacion o prueba pequena.", "do_not_force": "No convertir una lectura provisoria en conclusion.", "provisional_question": "La situacion pide accion, preparacion o mas observacion?"}
    r = call_ai(f"{framework_doctrine(s)} Vista Momento de la situacion. No recomiendes ganadores.", f"Mapa:\n{summarize(s)}\nMaduracion:\n{json.dumps(s.get('current_maturity_state',{}), ensure_ascii=False)}\nJSON: growing_forces[],weakening_forces[],fertile_connections[],missing_conditions[],if_act_now,if_wait,minimal_reversible_action,do_not_force,provisional_question.", fb, provider=provider_for(s), lens_type="momento_de_la_situacion", situation=s)
    save_situation(s)
    return render_template("moment.html", s=s, r=r)


@app.post("/s/<sid>/borrar")
@login_required
def delete_situation_route(sid):
    if (request.form.get("confirmar") or "").strip().upper() != "BORRAR":
        flash("Para borrar la situación escribí BORRAR.", "error")
        return redirect(url_for("view", sid=sid))
    path = path_for(sid)
    if pg_enabled():
        if not accounts.delete_situation(sid, viewer()["id"]):
            abort(404)
    elif not path.exists():
        abort(404)
    # Puede quedar una copia en archivo de antes de la base de datos: también se elimina.
    path.unlink(missing_ok=True)
    flash("Situación borrada. Las copias de seguridad anteriores pueden conservarla.", "ok")
    return redirect(url_for("index"))


register_team_routes(app, login_required, viewer, pg_enabled, list_situations, load_situation,
                     make_situation, save_situation)
register_connection_routes(app, login_required, viewer, pg_enabled, lambda *a, **kw: call_ai(*a, **kw), configured_providers, model_name)
register_team_ai_routes(app, login_required, viewer, pg_enabled, lambda *a, **kw: call_ai(*a, **kw), configured_providers, model_name)
register_framework_document_routes(app, login_required, viewer, pg_enabled, lambda *a, **kw: call_ai(*a, **kw), configured_providers, model_name)
register_decision_routes(app, login_required, viewer, pg_enabled)
register_privacy_routes(app, login_required, viewer, pg_enabled, path_for, configured_providers)

if __name__ == "__main__":
    from desplegar.config import IS_PRODUCTION
    app.run("0.0.0.0", 6130, debug=not IS_PRODUCTION)


