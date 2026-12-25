import json
import re

import pytest

import app as app_module


@pytest.fixture
def client(monkeypatch):
    app_module.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    monkeypatch.setattr(app_module, "POSTGRES_ENABLED", False)
    with app_module.app.test_client() as client:
        yield client


def csrf_from_login(client):
    response = client.get("/login")
    assert response.status_code == 200
    match = re.search(
        rb'name="_csrf_token"\s+value="([^"]+)"',
        response.data,
    )
    assert match, response.data.decode("utf-8", "replace")
    return match.group(1).decode("utf-8")


def test_login_requires_valid_csrf_and_accepts_valid_token(client, monkeypatch):
    monkeypatch.setattr(app_module, "db_authenticate", lambda username, password: False)

    missing = client.post("/login", data={"username": "admin", "password": "bad"})
    assert missing.status_code == 400

    token = csrf_from_login(client)
    response = client.post(
        "/login",
        data={"_csrf_token": token, "username": "admin", "password": "bad"},
    )
    assert response.status_code == 200
    assert "Datos incorrectos".encode("utf-8") in response.data


def test_login_success_sets_session(client, monkeypatch):
    monkeypatch.setattr(app_module, "db_authenticate", lambda username, password: True)

    token = csrf_from_login(client)
    response = client.post(
        "/login",
        data={"_csrf_token": token, "username": "admin", "password": "ok"},
        follow_redirects=False,
    )
    assert response.status_code == 302

    with client.session_transaction() as session:
        assert session["logged_in"] is True


def test_production_session_cookie_is_secure_httponly_and_samesite(monkeypatch):
    monkeypatch.setitem(app_module.app.config, "SESSION_COOKIE_SECURE", True)
    monkeypatch.setitem(app_module.app.config, "SESSION_COOKIE_HTTPONLY", True)
    monkeypatch.setitem(app_module.app.config, "SESSION_COOKIE_SAMESITE", "Lax")

    with app_module.app.test_client() as secure_client:
        response = secure_client.get("/login", base_url="https://despleg.ar")

    cookie = response.headers.get("Set-Cookie", "")
    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie


def test_json_fallback_save_and_load_situation(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "POSTGRES_REQUIRED", False)
    monkeypatch.setattr(app_module, "DATA", tmp_path)
    monkeypatch.setattr(app_module, "db_save_situation", lambda situation: False)
    monkeypatch.setattr(app_module, "db_load_situation", lambda sid: None)

    situation = {
        "entity": "situation",
        "id": "abcdef123456",
        "title": "Caso mínimo",
        "created_at": "2026-08-05T00:00:00Z",
        "updated_at": "2026-08-05T00:00:00Z",
        "entries": [],
        "nodes": [],
        "connections": [],
    }

    app_module.save_situation(dict(situation))

    saved_path = tmp_path / "abcdef123456.json"
    assert saved_path.exists()
    saved = json.loads(saved_path.read_text(encoding="utf-8"))
    assert saved["title"] == "Caso mínimo"
    assert saved["updated_at"]

    loaded = app_module.load_situation("abcdef123456")
    assert loaded["id"] == "abcdef123456"
    assert loaded["title"] == "Caso mínimo"


def test_view_loads_existing_situation(client, monkeypatch):
    situation = {
        "entity": "situation",
        "id": "abcdef123456",
        "title": "Situación visible",
        "entries": [],
        "nodes": [],
        "connections": [],
        "layer_views": [],
        "lens_cycles": [],
        "layer_integrations": [],
        "ai_lens_runs": [],
        "reflection_resources": [],
        "snapshots": [],
        "suggested_questions": [],
    }
    monkeypatch.setattr(app_module, "load_situation", lambda sid: situation)

    with client.session_transaction() as session:
        session["logged_in"] = True

    response = client.get("/s/abcdef123456")
    assert response.status_code == 200
    assert "Situación visible".encode("utf-8") in response.data
    assert "Corrientes IA".encode("utf-8") in response.data


def test_export_context_markdown(client, monkeypatch):
    situation = {
        "entity": "situation",
        "id": "abcdef123456",
        "title": "Export mínimo",
    }
    monkeypatch.setattr(app_module, "load_situation", lambda sid: situation)
    monkeypatch.setattr(app_module, "context_markdown", lambda situation, mode: "# Contexto mínimo\n")

    with client.session_transaction() as session:
        session["logged_in"] = True

    response = client.get("/s/abcdef123456/export/contexto.md")
    assert response.status_code == 200
    assert response.mimetype == "text/markdown"
    assert response.data == b"# Contexto m\xc3\xadnimo\n"
    assert "export-m-nimo-contexto.md" in response.headers["Content-Disposition"]


def test_health_does_not_leak_secrets(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret")
    monkeypatch.setenv("DATABASE_URL", "postgres://secret-user:secret-pass@localhost/db")
    monkeypatch.setattr(app_module, "POSTGRES_ENABLED", False)
    monkeypatch.setattr(app_module, "POSTGRES_REQUIRED", False)

    response = client.get("/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload == {"app": "despleg.ar", "ok": True, "db": "disabled"}

    body = response.get_data(as_text=True)
    assert "sk-test-secret" not in body
    assert "secret-pass" not in body
    assert "DATABASE_URL" not in body


def test_health_reports_required_database_failure(client, monkeypatch):
    monkeypatch.setattr(app_module, "POSTGRES_REQUIRED", True)
    monkeypatch.setattr(app_module, "POSTGRES_ENABLED", True)
    monkeypatch.setattr(app_module, "pg_init_schema", lambda: (_ for _ in ()).throw(RuntimeError("database unavailable")))

    response = client.get("/health")
    assert response.status_code == 503
    assert response.get_json() == {
        "app": "despleg.ar",
        "ok": False,
        "db": "postgres_error:RuntimeError",
    }


def test_anonymized_json_export_remains_valid_with_numeric_phone(client, monkeypatch):
    monkeypatch.setattr(app_module, "load_situation", lambda sid: {"title": "Prueba"})
    monkeypatch.setattr(
        app_module,
        "context_package",
        lambda situation: {"telefono": 1123456789, "nota": "Escribir a prueba@example.com"},
    )
    with client.session_transaction() as session:
        session["logged_in"] = True

    response = client.get("/s/abcdef123456/export/contexto.json?anonimizar=1")
    assert response.status_code == 200
    data = response.get_json()
    assert data["telefono"].startswith("[TELEFONO-")
    assert "[EMAIL-" in data["nota"]


def test_failed_processing_start_releases_in_memory_lock(monkeypatch):
    sid = "abcdef123456"
    situation = {"entries": [{"entry_type": "cambio", "processing_status": "pendiente"}]}
    app_module.PROCESSING_SITUATIONS.discard(sid)
    monkeypatch.setattr(
        app_module,
        "save_situation",
        lambda situation: (_ for _ in ()).throw(RuntimeError("database unavailable")),
    )

    with pytest.raises(RuntimeError, match="database unavailable"):
        app_module.launch_processing_job(sid, situation)

    assert sid not in app_module.PROCESSING_SITUATIONS


def test_background_processing_retries_after_concurrent_update(monkeypatch):
    sid = "abcdef123456"
    attempts = []
    saves = []
    app_module.PROCESSING_SITUATIONS.add(sid)
    monkeypatch.setattr(app_module, "pg_enabled", lambda: False)
    monkeypatch.setattr(
        app_module,
        "load_situation",
        lambda case_id: {
            "entries": [{"entry_type": "cambio", "processing_status": "procesando"}],
            "analysis_readings": [],
        },
    )
    monkeypatch.setattr(app_module, "process_entry", lambda situation, entry: attempts.append(1))
    monkeypatch.setattr(app_module, "active_reading", lambda situation: None)
    monkeypatch.setattr(app_module, "update_maturity", lambda situation: None)

    def save_with_one_conflict(situation):
        saves.append(1)
        if len(saves) == 1:
            raise app_module.pg_storage.ConcurrentUpdateError("changed")

    monkeypatch.setattr(app_module, "save_situation", save_with_one_conflict)
    app_module.process_pending_entries_job(sid)

    assert len(attempts) == 2
    assert len(saves) == 3
    assert sid not in app_module.PROCESSING_SITUATIONS


def test_presentation_is_public(client):
    response = client.get("/presentacion")
    assert response.status_code == 200
    assert "despleg.ar" in response.get_data(as_text=True)


def test_context_claims_separates_relatos_from_external_evidence():
    situation = {
        "entity": "situation",
        "id": "schoolcase01",
        "title": "Cambio escolar",
        "updated_at": "2026-08-05T00:00:00Z",
        "nodes": [
            {
                "id": "n1",
                "label": "Niño",
                "node_type": "persona",
                "description": "El niño aparece en el relato como actor principal.",
                "source_entry_ids": ["e1"],
            }
        ],
        "connections": [],
        "layer_views": [],
    }

    claims = app_module.context_claims(situation)

    assert claims[0]["category"] == "inferencia_ia"
    assert claims[0]["source"] == "e1"
    assert "evidencia" not in claims[0]["category"]


def test_explicit_school_relation_does_not_fall_back_to_weak_link():
    situation = {
        "id": "schoolcase01",
        "nodes": [
            {"id": "n1", "label": "Niño", "node_type": "persona"},
            {"id": "n2", "label": "Escuela privada actual", "node_type": "institucion"},
        ],
        "connections": [],
    }

    app_module.add_connection(
        situation,
        {
            "source_label": "Niño",
            "target_label": "Escuela privada actual",
            "relation_type": "relacion",
            "description": "El niño asiste actualmente a esta institución privada.",
            "confidence": 0.9,
        },
        "e1",
    )

    assert situation["connections"][0]["relation_type"] == "asiste_actualmente_a"


def test_situation_can_exist_before_analysis_reading_starts():
    situation = app_module.make_situation("Relato base sin análisis todavía", "")

    assert situation["entries"][0]["entry_type"] == "relato_inicial"
    assert situation["entries"][0]["processing_status"] == "pendiente"
    assert situation["analysis_readings"]
    reading = situation["analysis_readings"][0]
    assert reading["framework_id"] == app_module.DEFAULT_FRAMEWORK_ID
    assert reading["status"] == "no_iniciada"
    assert reading["layer_views"] == []
    assert situation["layer_views"] == []


def test_readings_keep_analysis_results_separated():
    situation = app_module.make_situation("Relato base", "")
    first = app_module.active_reading(situation)
    situation["layer_views"] = [{"layer": "educativa", "label": "Educativa"}]
    app_module.sync_active_reading_from_situation(situation)

    second = app_module.make_analysis_reading(situation, app_module.DEFAULT_FRAMEWORK_ID, migrate_from_root=False)
    situation["analysis_readings"].append(second)
    situation["active_reading_id"] = second["id"]
    app_module.sync_situation_from_active_reading(situation)

    assert first["layer_views"] == [{"layer": "educativa", "label": "Educativa"}]
    assert second["layer_views"] == []
    assert situation["layer_views"] == []


def test_framework_registry_exposes_multiple_models():
    options = app_module.framework_options()
    ids = {item["id"] for item in options}

    assert "potential_situation" in ids
    assert "kahneman_tversky" in ids
    assert "systemic_thinking" in ids
    assert "actor_network" in ids


def test_framework_specific_planes_drive_new_reading():
    situation = app_module.make_situation("Evaluar una decisión con incertidumbre", "", "kahneman_tversky")
    assert app_module.active_framework(situation)["id"] == "kahneman_tversky"

    options = app_module.plane_display_options(situation)
    layers = [item["layer"] for item in options]

    assert "encuadre_decision" in layers
    assert "heuristicas_sesgos" in layers
    assert "educativa" not in layers


def test_actor_network_framework_uses_mediation_planes():
    situation = app_module.make_situation("Evaluar cambio escolar con documentos e instituciones", "", "actor_network")
    assert app_module.active_framework(situation)["id"] == "actor_network"

    options = app_module.plane_display_options(situation)
    layers = [item["layer"] for item in options]

    assert "actantes_red" in layers
    assert "mediaciones" in layers
    assert "inscripciones_documentales" in layers
    assert "educativa" not in layers

def test_postgres_schema_has_normalized_reading_tables():
    from desplegar.postgres_schema import PG_SCHEMA

    assert "create table if not exists frameworks" in PG_SCHEMA
    assert "create table if not exists analysis_readings" in PG_SCHEMA
    assert "alter table ai_runs add column if not exists reading_id" in PG_SCHEMA
    assert "idx_analysis_readings_caso" in PG_SCHEMA


def test_prepare_situation_readings_for_persistence_migrates_legacy_results():
    situation = {
        "entity": "situation",
        "id": "legacycase01",
        "title": "Caso legacy",
        "entries": [],
        "nodes": [],
        "connections": [],
        "ai_lens_runs": [{"id": "run1", "provider": "openai", "lens_type": "test"}],
        "layer_views": [{"layer": "educativa", "label": "Educativa"}],
        "lens_cycles": [],
        "layer_integrations": [],
        "suggested_questions": [],
        "reflection_resources": [],
        "snapshots": [],
    }

    app_module.prepare_situation_readings_for_persistence(situation)

    assert situation["analysis_readings"]
    reading = situation["analysis_readings"][0]
    assert reading["framework_id"] == app_module.DEFAULT_FRAMEWORK_ID
    assert reading["ai_lens_runs"][0]["id"] == "run1"
    assert reading["layer_views"][0]["layer"] == "educativa"


def test_pg_refresh_derived_relations_path_insert_placeholder_count():
    import inspect

    source = inspect.getsource(app_module.pg_refresh_derived_relations)

    assert "insert into caminos_relacionales" in source
    assert "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now())" in source





def test_potential_situation_exposes_orientation_contrast_without_leaking_to_other_frameworks():
    potential = app_module.active_framework(app_module.make_situation("Relato", "", "potential_situation"))
    contrast = potential["orientation_contrast"]

    assert contrast["title"] == "Dos modos de leer la situación"
    labels = [column["label"] for column in contrast["columns"]]
    assert "Lectura occidental" in labels
    assert "Lectura oriental / potencial" in labels
    assert any("movimiento mínimo" in question for question in contrast["questions"])

    decision = app_module.active_framework(app_module.make_situation("Relato", "", "kahneman_tversky"))
    assert "orientation_contrast" not in decision


def test_contextual_currents_groups_plane_reading_streams():
    situation = {
        "id": "schoolcase01",
        "nodes": [
            {"id": "n1", "label": "Madre", "node_type": "persona"},
            {"id": "n2", "label": "Escuela actual", "node_type": "institucion"},
        ],
        "connections": [],
        "layer_views": [
            {
                "layer": "educativa",
                "plane": "educativo",
                "force": "trayectoria escolar e integración",
                "interest": "Comprender bienestar y aprendizaje antes de decidir.",
                "node_reinterpretations": [{"node_id": "n1", "reinterpretation": "La madre aparece como articuladora entre niño, escuela actual y alternativas."}],
                "reading_currents": [{"name": "Actores y vínculos", "focus": "Mirar integración del niño", "finding": "La madre conecta escuela y familia", "tension": "Deseo del niño versus información incompleta"}],
                "cross_layer_links": [{"label": "Madre", "description": "Conecta plano educativo y familiar", "source_layer": "educativa", "target_layer": "vincular"}],
                "tensions_between_readings": ["El cambio puede aliviar cansancio pero también cortar vínculos existentes."],
            }
        ],
        "lens_cycles": [],
    }

    currents = app_module.contextual_currents(situation)

    assert currents[0]["plane"] == "educativo"
    assert currents[0]["currents"][0]["name"] == "Actores y vínculos"
    assert currents[0]["cross_links"][0]["label"] == "Madre"
    assert "aliviar cansancio" in currents[0]["tensions"][0]


def test_empty_readings_are_deduplicated_by_framework():
    situation = app_module.make_situation("Relato base", "", "potential_situation")
    first_id = situation["active_reading_id"]
    duplicate = app_module.make_analysis_reading(situation, "potential_situation", migrate_from_root=False)
    duplicate["id"] = "duplicate-empty"
    situation["analysis_readings"].append(duplicate)
    situation["active_reading_id"] = duplicate["id"]

    app_module.ensure_analysis_readings(situation)

    assert len(situation["analysis_readings"]) == 1
    assert situation["active_reading_id"] == first_id


def test_empty_active_reading_can_change_framework_without_duplicating():
    situation = app_module.make_situation("Relato base", "", "potential_situation")
    current = app_module.active_reading(situation)
    replacement = app_module.make_analysis_reading(situation, "actor_network", migrate_from_root=False)
    replacement["id"] = current["id"]
    situation["analysis_readings"] = [replacement if r.get("id") == current.get("id") else r for r in situation["analysis_readings"]]
    situation["active_reading_id"] = replacement["id"]
    app_module.sync_situation_from_active_reading(situation)

    assert len(situation["analysis_readings"]) == 1
    assert app_module.active_framework(situation)["id"] == "actor_network"


def test_entry_post_saves_fast_without_processing(client, monkeypatch):
    situation = app_module.make_situation("Relato base", "")
    saved = []
    monkeypatch.setattr(app_module, "load_situation", lambda sid: situation)
    monkeypatch.setattr(app_module, "save_situation", lambda s: saved.append(s))
    monkeypatch.setattr(app_module, "process_entry", lambda s, e: (_ for _ in ()).throw(AssertionError("should not process on send")))

    with client.session_transaction() as session:
        session["logged_in"] = True
        session["_csrf_token"] = "tok"

    response = client.post("/s/abcdef123456/entries", data={"_csrf_token": "tok", "raw_text": "dato nuevo"})

    assert response.status_code == 302
    assert saved
    assert situation["entries"][-1]["raw_text"] == "dato nuevo"
    assert situation["entries"][-1]["processing_status"] == "pendiente"
    assert "Entrada guardada" not in situation["entries"][-1]["assistant_text"]


def test_build_assistant_text_accepts_string_possible_new_actor():
    text = app_module.build_assistant_text(
        {"id": "case"},
        {"change_summary": "Lectura base"},
        {"observation": "Se abrió una lectura."},
        [{"result": {"layer_views": [{"possible_new_actors": ["Registro automotor"]}]}}],
    )

    assert "Registro automotor" in text


def test_auto_finance_export_has_no_foreign_domain_fallbacks():
    situation = app_module.make_situation("Quiero comprar un auto mejor pero no tengo mucha plata y puedo financiarme en el banco", "")

    markdown = app_module.context_markdown(situation).lower()

    forbidden = [
        "niño",
        "escuela",
        "escolar",
        "docente",
        "adaptación",
        "garantías de cuidado",
        "condiciones institucionales",
        "cuidar derechos",
        "desplazamiento",
        "garantías laborales",
    ]
    for term in forbidden:
        assert term not in markdown


def test_initial_extraction_prompt_does_not_seed_school_examples():
    import inspect

    source = inspect.getsource(app_module.process_entry)

    assert "madre, hijo" not in source
    assert "escuela actual" not in source
    assert "plano educativo" not in source
    assert "propuesta pedagogica" not in source


def test_unprocessed_reading_uses_user_friendly_label(client, monkeypatch):
    situation = app_module.make_situation("quiero comprar un barco", "", "potential_situation")
    monkeypatch.setattr(app_module, "load_situation", lambda sid: situation)

    with client.session_transaction() as session:
        session["logged_in"] = True

    response = client.get(f"/s/{situation['id']}")
    body = response.data.decode("utf-8")

    assert response.status_code == 200
    assert "modelo elegido · sin procesar" in body
    assert "Potencial de Situación · sin procesar" in body
    assert "Procesar con IA" in body
    assert "no iniciada" not in body

def test_process_route_starts_background_without_processing_in_request(client, monkeypatch):
    situation = app_module.make_situation("quiero comprar un barco", "")
    saved = []
    started = []

    class FakeThread:
        def __init__(self, target, args, daemon):
            self.target = target
            self.args = args
            self.daemon = daemon

        def start(self):
            started.append((self.target, self.args, self.daemon))

    monkeypatch.setattr(app_module, "load_situation", lambda sid: situation)
    monkeypatch.setattr(app_module, "save_situation", lambda s: saved.append(s))
    monkeypatch.setattr(app_module.threading, "Thread", FakeThread)
    monkeypatch.setattr(app_module, "process_entry", lambda s, e: (_ for _ in ()).throw(AssertionError("should run in background thread only")))

    with client.session_transaction() as session:
        session["logged_in"] = True
        session["_csrf_token"] = "tok"

    try:
        response = client.post(f"/s/{situation['id']}/entries/process", data={"_csrf_token": "tok"})
    finally:
        app_module.PROCESSING_SITUATIONS.discard(situation["id"])

    assert response.status_code == 302
    assert saved
    assert started
    assert situation["entries"][0]["processing_status"] == "procesando"
    assert "Procesando con IA" in situation["entries"][0]["assistant_text"]

def test_conversational_entry_is_not_context_for_graph(client, monkeypatch):
    situation = app_module.make_situation("quiero comprar un barco", "")
    saved = []
    monkeypatch.setattr(app_module, "load_situation", lambda sid: situation)
    monkeypatch.setattr(app_module, "save_situation", lambda s: saved.append(s))

    with client.session_transaction() as session:
        session["logged_in"] = True
        session["_csrf_token"] = "tok"

    response = client.post(f"/s/{situation['id']}/entries", data={"_csrf_token": "tok", "raw_text": "que me podes decir"})

    assert response.status_code == 302
    entry = situation["entries"][-1]
    assert entry["entry_type"] == "conversacion"
    assert entry["processing_status"] == "conversacion"
    assert app_module.entry_needs_processing(situation, entry) is False


def test_sparse_context_processing_does_not_invent_purchase_details():
    situation = app_module.make_situation("quiero comprar un barco", "")
    entry = situation["entries"][0]

    app_module.process_entry(situation, entry)
    body = json.dumps(situation, ensure_ascii=False).lower()

    assert "presupuesto disponible" not in body
    assert "documentación legal" not in body
    assert "inspección técnica" not in body
    assert "corredor" not in body
    assert "agente" not in body
    assert "todavía falta contexto" in entry["assistant_text"].lower()
    assert app_module.context_maturity(situation)["score"] < 40

def test_sparse_context_object_extracts_service_activity():
    assert app_module.sparse_context_object("quiero brindar cursos de capacitación") == "Cursos de capacitación"


def test_processing_state_timeout_returns_to_pending():
    situation = app_module.make_situation("quiero brindar cursos de capacitación", "")
    entry = situation["entries"][0]
    entry["processing_status"] = "procesando"
    entry["processing_started_at"] = "2026-01-01T00:00:00Z"

    changed = app_module.normalize_processing_state(situation, max_minutes=5)

    assert changed is True
    assert entry["processing_status"] == "pendiente"
    assert entry["processing_error"] == "processing_timeout"

def test_required_postgres_save_does_not_write_json_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "POSTGRES_REQUIRED", True)
    monkeypatch.setattr(app_module, "DATA", tmp_path)
    saved = []
    monkeypatch.setattr(app_module, "db_save_situation", lambda situation: saved.append(situation) or True)

    situation = app_module.make_situation("Relato mínimo", "")
    app_module.save_situation(situation)

    assert saved
    assert not list(tmp_path.glob("*.json"))


def test_required_postgres_without_connection_refuses_json_fallback(monkeypatch):
    monkeypatch.setattr(app_module, "POSTGRES_REQUIRED", True)
    monkeypatch.setattr(app_module, "POSTGRES_ENABLED", False)

    with pytest.raises(RuntimeError):
        app_module.db_save_situation({"id": "case"})

def test_entry_reply_answers_contextual_message_without_processing(client, monkeypatch):
    situation = app_module.make_situation("quiero comprar un barco", "")
    saved = []
    monkeypatch.setattr(app_module, "load_situation", lambda sid: situation)
    monkeypatch.setattr(app_module, "save_situation", lambda s: saved.append(s))

    with client.session_transaction() as session:
        session["logged_in"] = True
        session["_csrf_token"] = "tok"

    response = client.post(f"/s/{situation['id']}/entries", data={"_csrf_token": "tok", "raw_text": "es el sueño de mi vida, para pasear con mi mujer"})

    assert response.status_code == 302
    entry = situation["entries"][-1]
    assert entry["processing_status"] == "pendiente"
    assert "Todavía no lo analicé" in entry["assistant_text"]
    assert "barco" not in entry["assistant_text"]
    assert "Entrada guardada" not in entry["assistant_text"]


def test_entry_reply_acknowledges_no_answer_complaint(client, monkeypatch):
    situation = app_module.make_situation("quiero comprar un barco", "")
    monkeypatch.setattr(app_module, "load_situation", lambda sid: situation)
    monkeypatch.setattr(app_module, "save_situation", lambda s: None)

    with client.session_transaction() as session:
        session["logged_in"] = True
        session["_csrf_token"] = "tok"

    response = client.post(f"/s/{situation['id']}/entries", data={"_csrf_token": "tok", "raw_text": "pero no me contestas"})

    assert response.status_code == 302
    entry = situation["entries"][-1]
    assert entry["processing_status"] == "conversacion"
    assert "Tenés razón" in entry["assistant_text"]
    assert "guardando" in entry["assistant_text"]






def test_house_on_family_land_activates_patrimonial_legal_layer():
    situation = app_module.make_situation(
        "Una vecina imaginaria quiere construir su casa en Argentina sobre el terreno de sus padres.",
        "",
    )
    entry = situation["entries"][0]
    reading = {"layer_views": [], "nodes": [], "connections": []}

    specs = app_module.detect_force_specs(situation, entry, reading)
    layers = [spec["layer"] for spec in specs]

    assert "legal" in layers
    assert any("propiedad" in spec["focus"].lower() for spec in specs if spec["layer"] == "legal")



def test_plane_options_suggest_relevant_layers_before_manual_selection():
    situation = app_module.make_situation(
        "Una vecina imaginaria quiere construir una casa sobre el terreno de sus padres y financiar la obra.",
        "",
    )

    options = app_module.plane_display_options(situation)
    by_layer = {item["layer"]: item for item in options}

    assert by_layer["legal"]["suggested"] is True
    assert by_layer["legal"]["selected"] is True
    assert by_layer["economica"]["suggested"] is True
    assert by_layer["operativa"]["suggested"] is True
    assert "terreno" in by_layer["legal"]["suggestion_reason"].lower() or "inmueble" in by_layer["legal"]["suggestion_reason"].lower()


def test_provider_rotation_skips_disabled_engines(monkeypatch):
    monkeypatch.setattr(app_module, "OpenAI", object())
    monkeypatch.setattr(app_module, "anthropic", object())
    monkeypatch.setattr(app_module, "genai", object())
    monkeypatch.setenv("OPENAI_API_KEY", "configured")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "configured")
    monkeypatch.setenv("GEMINI_API_KEY", "configured")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://local.invalid")
    monkeypatch.setenv("DISABLED_AI_PROVIDERS", "local")

    assert app_module.configured_providers() == ["openai", "claude", "gemini"]
    assert [app_module.provider_at(i) for i in range(5)] == ["openai", "claude", "gemini", "openai", "claude"]


def test_force_detection_uses_grounded_user_text_only():
    situation = app_module.make_situation("Quiero organizar unas vacaciones con mi familia.", "")
    injected = {
        "layer_views": [{"layer": "educativa", "force": "Escuela, docentes e inteligencia artificial"}],
        "nodes": [],
        "connections": [],
    }

    layers = [spec["layer"] for spec in app_module.detect_force_specs(situation, situation["entries"][0], injected)]

    assert "educativa" not in layers
    assert "tecnologica" not in layers
    assert "vincular" in layers


def test_short_ia_keyword_does_not_match_inside_familia():
    situation = app_module.make_situation("Necesito conversar con mi familia.", "")

    options = {item["layer"]: item for item in app_module.plane_display_options(situation)}

    assert options["tecnologica"]["suggested"] is False


def test_layer_aliases_and_cross_links_are_normalized():
    situation = app_module.make_situation("Evaluar tiempos y tecnología.", "")
    app_module.apply_layer_views(
        situation,
        {
            "_engine_ok": True,
            "layer_views": [{
                "layer": "maduración",
                "force": "Tiempo disponible",
                "cross_layer_links": [{
                    "label": "Cruce técnico",
                    "source_layer": "maduración",
                    "target_layer": "técnica",
                    "description": "La tecnología modifica los tiempos.",
                }],
            }],
        },
    )

    view = situation["layer_views"][0]
    assert view["layer"] == "maduracion"
    assert view["cross_layer_links"][0]["source_layer"] == "maduracion"
    assert view["cross_layer_links"][0]["target_layer"] == "tecnologica"


def test_suggested_questions_are_deduplicated_by_normalized_text():
    situation = {"suggested_questions": ["¿Qué dato falta?"]}

    app_module.add_suggested_question(situation, "Qué dato falta")

    assert situation["suggested_questions"] == ["Qué dato falta"]


def test_semantic_gate_rejects_cross_domain_plane():
    situation = app_module.make_situation("Quiero organizar vacaciones con mi familia en la costa.", "")
    reading = {
        "nodes": [],
        "connections": [],
        "layer_views": [{
            "layer": "educativa",
            "force": "La escuela define las vacantes",
            "manifestations": ["Hay docentes y un ciclo lectivo en curso"],
            "interest": "Conseguir una vacante escolar",
            "conditions_to_develop": ["Hablar con directivos"],
            "leverage": "Solicitar una entrevista en el colegio",
        }],
    }

    cleaned, report = app_module.semantic_quality_gate(situation, reading, lens_type="extraccion_rizomatica")

    assert report["rejected"] is True
    assert cleaned["layer_views"] == []
    assert "plano_fuera_de_contexto" in report["reasons"]


def test_semantic_gate_requires_complete_requested_plane():
    situation = app_module.make_situation("Quiero construir una casa en el terreno de mis padres.", "")
    reading = {"nodes": [], "connections": [], "layer_views": [{"layer": "legal", "force": "Titularidad del terreno"}]}

    _cleaned, report = app_module.semantic_quality_gate(
        situation, reading, expected_layer="legal", lens_type="capa_legal"
    )

    assert report["rejected"] is True
    assert "plano_incompleto" in report["reasons"]


def test_semantic_gate_accepts_grounded_complete_plane():
    situation = app_module.make_situation("Quiero construir una casa en el terreno de mis padres.", "")
    reading = {
        "nodes": [],
        "connections": [],
        "layer_views": [{
            "layer": "legal",
            "force": "La titularidad del terreno condiciona la construcción",
            "manifestations": ["El terreno pertenece a los padres"],
            "interest": "Proteger a quien invierte en la casa",
            "conditions_to_develop": ["Confirmar escritura y permisos"],
            "leverage": "Aclarar la titularidad antes de construir",
        }],
    }

    cleaned, report = app_module.semantic_quality_gate(
        situation, reading, expected_layer="legal", lens_type="capa_legal"
    )

    assert report["rejected"] is False
    assert len(cleaned["layer_views"]) == 1


def test_semantic_gate_rejects_external_evidence_without_trace():
    situation = app_module.make_situation("Ana compara dos colegios para su hijo.", "")
    situation["nodes"] = [
        {"id": "ana", "label": "Ana", "description": "Persona que compara colegios"},
        {"id": "colegio", "label": "Colegio", "description": "Colegio considerado por Ana"},
    ]
    reading = {
        "nodes": [],
        "connections": [{
            "source_label": "Ana",
            "target_label": "Colegio",
            "relation_type": "considera_como_alternativa",
            "description": "Una fuente externa confirma que es la mejor opción educativa.",
            "epistemic_category": "evidencia_externa",
            "trace_reason": "",
        }],
        "layer_views": [],
    }

    cleaned, report = app_module.semantic_quality_gate(situation, reading)

    assert cleaned["connections"] == []
    assert report["discarded"]["connections"] == 1
    assert "evidencia_sin_fuente" in report["reasons"]


def test_quality_monitor_aggregates_rejections_and_partial_discards():
    runs = [
        {
            "provider": "claude",
            "lens_type": "capa_legal",
            "fallback_used": True,
            "created_at": "2026-09-13T20:00:00Z",
            "output": {"_quality_gate": {"rejected": True, "reasons": ["plano_incompleto"], "discarded": {"nodes": 0, "connections": 0, "planes": 1}}},
        },
        {
            "provider": "claude",
            "lens_type": "extraccion_rizomatica",
            "fallback_used": False,
            "output": {"_quality_gate": {"rejected": False, "reasons": ["nodo_sin_anclaje"], "discarded": {"nodes": 1, "connections": 0, "planes": 0}}},
        },
        {
            "provider": "openai",
            "lens_type": "integracion_capas",
            "fallback_used": False,
            "output": {"_quality_gate": {"rejected": False, "reasons": [], "discarded": {"nodes": 0, "connections": 0, "planes": 0}}},
        },
        {"provider": "gemini", "fallback_used": True, "output": {}},
    ]

    report = app_module.quality_monitor_report(runs, days=30)
    claude = next(item for item in report["providers"] if item["provider"] == "claude")

    assert report["totals"]["runs"] == 4
    assert report["totals"]["evaluated"] == 3
    assert report["totals"]["rejected"] == 1
    assert report["totals"]["partial_discards"] == 1
    assert report["totals"]["rejection_rate"] == 33.3
    assert claude["rejection_rate"] == 50.0
    assert claude["discarded"] == {"nodes": 1, "connections": 0, "planes": 1}
    assert report["reasons"][0] == {"reason": "nodo_sin_anclaje", "count": 1}


def test_quality_monitor_routes_require_login_and_render(client, monkeypatch):
    report = app_module.quality_monitor_report([], days=30)
    monkeypatch.setattr(app_module, "quality_monitor_data", lambda days: report)

    anonymous = client.get("/quality")
    assert anonymous.status_code == 302
    assert "/login" in anonymous.headers["Location"]

    with client.session_transaction() as session:
        session["logged_in"] = True
    page = client.get("/quality?days=30")
    api = client.get("/api/quality-monitor?days=30")

    assert page.status_code == 200
    assert "Monitoreo de calidad".encode("utf-8") in page.data
    assert api.status_code == 200
    assert api.get_json()["totals"]["runs"] == 0
