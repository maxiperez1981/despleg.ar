from desplegar.utils import pretty_text, repair_text


def test_no_rompe_plurales_ni_derivados():
    palabras = [
        "limitaciones", "transformaciones", "decisiones", "situaciones", "secciones",
        "informaciones", "exposiciones", "operaciones", "intenciones", "relacionado",
        "condicionar", "vinculado", "interesante", "intereses", "estancia", "metodologia",
        "evaluacion", "evaluar", "propensiones",
    ]
    for palabra in palabras:
        resultado = pretty_text(palabra)
        assert "ónes" not in resultado, (palabra, resultado)
        assert resultado.replace("ó", "o").replace("ú", "u") == palabra, (palabra, resultado)


def test_titulo_de_la_prueba_en_vivo_queda_igual():
    titulo = "Taller de encuadernación ante pedido urgente y limitaciones operativas"
    assert pretty_text(titulo) == titulo
    assert pretty_text("transformaciones silenciosas") == "transformaciones silenciosas"


def test_sigue_acentuando_palabras_sueltas():
    assert pretty_text("limitacion") == "limitación"
    assert pretty_text("Una decision tecnica") == "Una decisión técnica"
    assert pretty_text("los vinculos minimos") == "los vínculos mínimos"
    assert pretty_text("tecnicos") == "técnicos"
    assert pretty_text("la evaluacion") == "la evaluación"
    assert pretty_text("metodo") == "método"


def test_sigue_reparando_caracteres_danados():
    assert pretty_text("situaci?n") == "situación"
    assert repair_text("a?os") == "años"
    assert pretty_text("Qu? relaci?n") == "Qué relación"
