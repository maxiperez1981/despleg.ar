import json

import app
from desplegar.focus_scope import clean_criteria, criteria_reading_state, save_focus_scope
from desplegar.reviews import save_review
from desplegar.utils import title_of


RELATO = "La imprenta inventada decide si adopta un asistente de pedidos. La jefa de taller pide revisar cada muestra."


def client_for(s, monkeypatch):
    monkeypatch.setattr(app, "POSTGRES_ENABLED", False)
    monkeypatch.setattr(app, "load_situation", lambda sid: s)
    monkeypatch.setattr(app, "save_situation", lambda s: None)
    monkeypatch.setattr(app, "list_situations", lambda: [s])
    app.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    client = app.app.test_client()
    with client.session_transaction() as session:
        session["logged_in"] = True
        session["_csrf_token"] = "tok"
    return client


def test_ai_titles_the_situation_only_once():
    s = app.make_situation(RELATO)
    assert s["title"] == title_of(RELATO) and app.title_is_provisional(s)
    assert app.maybe_set_ai_title(s, "Un asistente de pedidos en una imprenta inventada")
    assert not app.maybe_set_ai_title(s, "Ajuste de lectura: capacidad real de veto")
    assert s["title"] == "Un asistente de pedidos en una imprenta inventada"
    legacy = app.make_situation(RELATO)
    legacy["title"] = app.legacy_title_of(RELATO)
    assert app.maybe_set_ai_title(legacy, "Un título de la IA")
    titled = app.make_situation(RELATO)
    titled["title"] = "Título que ya había puesto la IA"
    assert not app.maybe_set_ai_title(titled, "Otro título")


def test_system_steps_are_not_shown_as_the_persons_story(monkeypatch):
    s = app.make_situation(RELATO)
    s["entries"].append({"id": "rev1", "entry_type": "revision_humana", "review_reading_id": s["active_reading_id"],
                         "raw_text": "Revisar la interpretación actual del contexto tomando en cuenta las revisiones humanas guardadas en esta lectura.",
                         "processing_status": "procesada", "created_at": app.now(), "change_summary": "Se incorpora la aclaración."})
    html = client_for(s, monkeypatch).get(f"/s/{s['id']}").data.decode()
    assert "Lo último en el hilo" in html and "Revisiones aplicadas" in html
    assert "Se aplicaron a la lectura las revisiones que guardaste." in html
    assert "Revisar la interpretación actual del contexto" not in html
    md = app.context_markdown(s)
    assert "· Revisiones aplicadas" in md and "· Tu relato" in md


def test_applying_reviews_does_not_turn_the_internal_text_into_nodes(monkeypatch):
    s = app.make_situation(RELATO)
    entry = {"id": "rev1", "entry_type": "revision_humana", "review_reading_id": s["active_reading_id"],
             "raw_text": "Revisar la interpretación actual del contexto tomando en cuenta las revisiones humanas guardadas en esta lectura.",
             "processing_status": "procesando", "created_at": app.now()}
    s["entries"].append(entry)
    prompts = []
    def failing_ai(system, user, fallback, **kwargs):
        prompts.append(user)
        return dict(fallback, _engine_ok=False)
    monkeypatch.setattr(app, "call_ai", failing_ai)
    monkeypatch.setattr(app, "detect_force_specs", lambda s, e, r: [])
    app.process_entry(s, entry)
    texts = " ".join(f"{n.get('label')} {n.get('description')}" for n in s.get("nodes", []))
    assert "Revisar la interpretación actual" not in texts and "Persona que cuenta la situación" not in texts
    assert prompts and "Revisar la interpretación actual" not in prompts[0]
    assert s["title"] == title_of(RELATO)


def test_demonstrative_esta_keeps_no_accent():
    from desplegar.utils import pretty_text
    assert pretty_text("Lo que cambió en esta lectura y esta semana.") == "Lo que cambió en esta lectura y esta semana."
    assert app.source_text_label("Revisar la interpretación actual del contexto tomando en cuenta las revisiones humanas guardadas en esta lectura.") == "Se aplicaron a la lectura las revisiones que guardaste."
    assert app.source_text_label("La financiera mandó una adenda.") == "La financiera mandó una adenda."


def test_export_lists_human_reviews_and_flags_the_history():
    s = app.make_situation(RELATO)
    save_review(s, "La jefa de taller no puede frenar el encargo.", "incorrecto",
                "La jefa de taller aprueba la revisión de muestras antes de cada tirada.", "r1", app.now())
    md = app.context_markdown(s)
    assert "## Revisiones humanas" in md
    assert "Rechazado por la persona: «La jefa de taller no puede frenar el encargo.»" in md
    assert "aprueba la revisión de muestras" in md
    assert "Es historial: puede conservar afirmaciones anteriores" in md
    assert "en esta lectura" in md and "en está lectura" not in md


def test_json_export_does_not_carry_the_raw_ai_runs(monkeypatch):
    s = app.make_situation(RELATO)
    s["ai_lens_runs"] = [{"id": f"run{i}", "raw_response": "x" * 5000, "prompt": {"system": "y" * 1200}} for i in range(30)]
    app.sync_active_reading_from_situation(s)
    response = client_for(s, monkeypatch).get(f"/s/{s['id']}/export/contexto.json")
    data = json.loads(response.data.decode())
    assert "ai_lens_runs" not in data["reading"] and data["reading"]["analisis_de_ia_registrados"] == 30
    assert all("ai_lens_runs" not in r for r in data["readings"])
    assert len(response.data) < 60000


def test_criteria_reading_warns_about_saved_but_unprocessed_contributions(monkeypatch):
    s = app.make_situation(RELATO)
    save_focus_scope(s, "amplio", clean_criteria(["tiempo"], {}), "Así comparamos.", "", "", "f1", app.now())
    monkeypatch.setattr(app, "call_ai", lambda *a, **k: {"criterios": [{"criterio": "Cuánto tiempo hay para decidir", "lo_que_dice": "Diez días.", "lo_que_falta": ""}], "_engine_ok": True})
    app.run_criteria_reading(s)
    assert criteria_reading_state(s)["stale"] == ""
    s["entries"].append({"id": "nuevo", "entry_type": "cambio", "raw_text": "La financiera mandó una adenda.", "processing_status": "pendiente"})
    assert "todavía no tomó" in criteria_reading_state(s)["stale"]
    s["entries"].append({"id": "sistema", "entry_type": "revision_humana", "raw_text": "Instrucción interna.", "processing_status": "pendiente"})
    assert "Instrucción interna." not in app.criteria_reading_source(s)
