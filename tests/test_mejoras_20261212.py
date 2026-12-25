import json
from datetime import datetime, timedelta, timezone

import app as app_module


class _Connection:
    def close(self):
        pass


def _stale_case(attempts=1):
    started = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    return {"id": "s1", "entries": [{"id": "e1", "entry_type": "cambio", "processing_status": "procesando",
                                     "processing_started_at": started, "processing_attempts": attempts}]}


def _fake_db(monkeypatch, case, job_free):
    launched, saved = [], []
    monkeypatch.setattr(app_module, "pg_enabled", lambda: True)
    monkeypatch.setattr(app_module, "open_case_lock", lambda sid: _Connection())
    monkeypatch.setattr(app_module, "try_job_lock", lambda sid: _Connection() if job_free else None)
    monkeypatch.setattr(app_module, "load_situation", lambda sid: case)
    monkeypatch.setattr(app_module, "save_situation", saved.append)

    def launch(sid, s):
        pending = any(e["processing_status"] == "pendiente" for e in s["entries"])
        if pending:
            launched.append(sid)
        return pending

    monkeypatch.setattr(app_module, "launch_processing_job", launch)
    return launched, saved


def test_orphaned_analysis_is_resumed(monkeypatch):
    case = _stale_case()
    launched, _ = _fake_db(monkeypatch, case, job_free=True)
    app_module.resume_orphaned_processing("s1", case)
    assert launched == ["s1"]


def test_running_analysis_is_left_alone(monkeypatch):
    case = _stale_case()
    launched, saved = _fake_db(monkeypatch, case, job_free=False)
    app_module.resume_orphaned_processing("s1", case)
    assert not launched and not saved
    assert case["entries"][0]["processing_status"] == "procesando"


def test_repeated_interruptions_stop_retrying(monkeypatch):
    case = _stale_case(attempts=app_module.MAX_PROCESSING_ATTEMPTS)
    launched, saved = _fake_db(monkeypatch, case, job_free=True)
    app_module.resume_orphaned_processing("s1", case)
    assert not launched and saved
    assert case["entries"][0]["processing_status"] == "error"


def test_every_limited_endpoint_exists():
    assert app_module.ai_limits.AI_ENDPOINTS <= set(app_module.app.view_functions)


def test_export_uses_the_on_screen_index_name():
    import inspect
    source = inspect.getsource(app_module)
    assert "maduración del contexto" not in source
