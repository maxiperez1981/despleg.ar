"""El proveedor retirado no debe aparecer en la configuración ni en ninguna llamada."""
import pathlib

import app as app_module

RETIRADO = "deep" + "seek"
RAIZ = pathlib.Path(__file__).resolve().parents[1]


def test_no_code_or_screen_text_mentions_it():
    archivos = [RAIZ / "app.py", RAIZ / ".env.example"]
    for carpeta in ("desplegar", "templates", "static", "tests"):
        archivos += [p for p in (RAIZ / carpeta).rglob("*") if p.suffix in {".py", ".html", ".js", ".css", ".json"}]
    hallados = [str(p.relative_to(RAIZ)) for p in archivos
                if p.exists() and p.name != pathlib.Path(__file__).name and RETIRADO in p.read_text(encoding="utf-8-sig", errors="ignore").lower()]
    assert hallados == []


def test_it_is_never_called_even_if_an_old_key_is_still_around(monkeypatch):
    llamadas = []

    class Cliente:
        def __init__(self, **kwargs):
            llamadas.append(kwargs)
            raise RuntimeError("sin red en las pruebas")

    for nombre in ("OpenAI",):
        monkeypatch.setattr(app_module, nombre, Cliente)
    monkeypatch.setattr(app_module, "anthropic", None)
    monkeypatch.setattr(app_module, "genai", None)
    monkeypatch.setenv(RETIRADO.upper() + "_API_KEY", "clave-vieja")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.delenv("DISABLED_AI_PROVIDERS", raising=False)

    assert RETIRADO not in app_module.PROVIDERS and RETIRADO not in app_module.configured_providers()
    for i in range(10):
        assert app_module.provider_at(i) != RETIRADO
    # Un registro viejo que pida ese proveedor no lo llama: cae en otro de los configurados.
    resultado = app_module.call_ai("s", "u", {}, provider=RETIRADO)
    assert resultado.get("_engine_used") != RETIRADO
    assert all(RETIRADO not in str(kwargs).lower() for kwargs in llamadas)


def test_each_reading_records_the_model_that_answered(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "modelo-de-prueba")
    assert app_module.model_name("claude") == "modelo-de-prueba"
    assert app_module.model_name(RETIRADO) == ""
