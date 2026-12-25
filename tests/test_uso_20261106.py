"""Arreglos surgidos de una prueba de uso (6/11/2026)."""
import pytest

import app as app_module
from desplegar.focus_scope import clean_criteria, save_focus_scope
from desplegar.reviews import QUALITY_POLICY, REVIEW_POLICY


@pytest.fixture
def client(monkeypatch):
    app_module.app.config.update(TESTING=True, SESSION_COOKIE_SECURE=False)
    monkeypatch.setattr(app_module, "POSTGRES_ENABLED", False)
    with app_module.app.test_client() as c:
        yield c


def login(c):
    with c.session_transaction() as session:
        session["logged_in"] = True
        session["_csrf_token"] = "tok"


def test_review_policy_does_not_turn_not_said_into_the_opposite():
    assert "no fue dicho" in REVIEW_POLICY
    assert "no equivale" in REVIEW_POLICY
    assert "incorpora la aclaración como declaración de la persona." not in REVIEW_POLICY


def test_quality_policy_forbids_invented_facts_figures_and_premature_data_transfers():
    assert "estados de ánimo" in QUALITY_POLICY and "cifras" in QUALITY_POLICY
    assert "supuesto a validar" in QUALITY_POLICY
    assert "base legal" in QUALITY_POLICY


def test_new_case_inherits_the_criteria_but_not_the_reason(monkeypatch):
    other = app_module.make_situation("Caso anterior de trabajo con un proveedor.")
    save_focus_scope(other, "amplio", clean_criteria(("tiempo", "costo_error"), {"tiempo": "Una semana."}),
                     "Por qué de otro caso.", "", "", "f1", app_module.now(), None, None)
    new = app_module.make_situation("Caso nuevo, sin registro de amplitud.")
    monkeypatch.setattr(app_module, "list_situations", lambda: [other, new])
    view = app_module.focus_scope_view(new)
    assert [c["key"] for c in view["standing"]["criteria"]] == ["tiempo", "costo_error"]
    assert view["criteria_reason"] == ""
    assert all(o["note"] == "" for o in view["options"])


def test_repeated_entry_is_not_duplicated_and_saving_is_announced(client, monkeypatch):
    s = app_module.make_situation("quiero comprar un barco", "")
    monkeypatch.setattr(app_module, "load_situation", lambda sid: s)
    monkeypatch.setattr(app_module, "save_situation", lambda x: None)
    login(client)
    before = len(s["entries"])
    r1 = client.post(f"/s/{s['id']}/entries", data={"_csrf_token": "tok", "raw_text": "El presupuesto es de 20 mil."})
    r2 = client.post(f"/s/{s['id']}/entries", data={"_csrf_token": "tok", "raw_text": "El presupuesto es de 20 mil."})
    r3 = client.post(f"/s/{s['id']}/entries", data={"_csrf_token": "tok", "raw_text": "Otro dato distinto."})
    assert len(s["entries"]) == before + 2
    assert "guardado=aporte" in r1.headers["Location"]
    assert "guardado=repetido" in r2.headers["Location"]
    assert "guardado=aporte" in r3.headers["Location"]


def test_the_page_says_the_entry_was_saved(client, monkeypatch):
    s = app_module.make_situation("quiero comprar un barco", "")
    monkeypatch.setattr(app_module, "load_situation", lambda sid: s)
    monkeypatch.setattr(app_module, "list_situations", lambda: [s])
    login(client)
    page = client.get(f"/s/{s['id']}?guardado=aporte")
    assert page.status_code == 200
    assert "Aporte guardado." in page.get_data(as_text=True)
    assert "Aporte guardado." not in client.get(f"/s/{s['id']}").get_data(as_text=True)
