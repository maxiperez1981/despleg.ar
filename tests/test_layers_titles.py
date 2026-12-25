import app
from desplegar.focus_scope import criteria_reading_system, criteria_reading_user
from desplegar.utils import repair_encoding, title_of


def test_repair_does_not_touch_layer_ids_but_fixes_text():
    out = repair_encoding({"layer": "maduracion", "label": "maduracion", "items": [{"layer": "maduracion"}]})
    assert out["layer"] == "maduracion" and out["items"][0]["layer"] == "maduracion"
    assert out["label"] == "maduración"


def test_load_normalizes_accented_layer_ids_and_the_plane_is_listed_once(monkeypatch):
    s = app.make_situation("Un club de ajedrez decide si abre los domingos.")
    view = {"layer": "maduración", "label": "maduración", "force": "Ritmo de la decisión"}
    s["layer_views"] = [dict(view)]
    s["analysis_readings"][0]["layer_views"] = [dict(view)]
    monkeypatch.setattr(app, "db_load_situation", lambda sid: s)
    loaded = app.load_situation(s["id"])
    assert [v["layer"] for v in loaded["layer_views"]] == ["maduracion"]
    layers = [o["layer"] for o in app.plane_display_options(loaded)]
    assert layers.count("maduracion") == 1 and "maduración" not in layers


def test_title_is_the_first_sentence_cut_at_a_whole_word():
    text = "Coordino un club de ajedrez imaginario con ocho voluntarios. La comisión propone abrir los domingos."
    assert title_of(text) == "Coordino un club de ajedrez imaginario con ocho voluntarios"
    long_title = title_of("Somos " + "una cooperativa muy grande " * 6 + "de panificación.")
    assert len(long_title) <= 80 and long_title.endswith("…") and not long_title[:-1].endswith(" ")
    assert title_of("") == "Situación sin título"


def test_title_does_not_end_in_a_word_that_needs_a_continuation():
    text = ("Mi sobrino y yo pensamos organizar un observatorio en el fondo del almacén de nuestra tía, "
            "que hoy está vacío y sin ningún uso previsto.")
    assert title_of(text) == "Mi sobrino y yo pensamos organizar un observatorio en el fondo del almacén…"


def test_criteria_reading_asks_for_facts_and_not_to_repeat_the_notes():
    system = criteria_reading_system()
    assert "no las repitas" in system and "no los ponderes" in system
    record = {"criteria": [{"label": "Quién paga el error", "note": "Los voluntarios."}], "amplitude": "estrecho", "criteria_reason": "Así comparamos."}
    user = criteria_reading_user(record, "Uno de los voluntarios se muda en dos meses.", "(sin nodos)")
    assert "sin repetir la nota" in user and "se muda en dos meses" in user
