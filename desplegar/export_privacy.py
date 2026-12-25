"""Enmascaramiento parcial de identificadores en las exportaciones."""
import re


EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


CUIT_CUIL_PATTERN = re.compile(r"\b(20|23|24|27|30|33|34)-?\d{8}-?\d\b")


PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?54[\s.-]?)?(?:9[\s.-]?)?(?:11|[2-9]\d{1,3})[\s.-]?\d{3,4}[\s.-]?\d{4}(?!\d)")


DNI_PATTERN = re.compile(r"\b\d{1,2}\.\d{3}\.\d{3}\b")


def anonymize_export_text(text):
    """Anonimizacion basica por regex: emails, CUIT/CUIL, DNI con puntos y
    telefonos. NO detecta nombres propios, direcciones, instituciones ni
    montos -- eso sigue exigiendo revision manual antes de compartir el
    contexto fuera del entorno propio (ver seccion 11 del preprint: la
    anonimizacion robusta por reidentificacion es una linea de desarrollo,
    no algo que este regex resuelva)."""
    if not text:
        return text, {"emails": 0, "cuit_cuil": 0, "dni": 0, "telefonos": 0}
    counts = {"emails": 0, "cuit_cuil": 0, "dni": 0, "telefonos": 0}

    def _make_repl(key, tag):
        def _repl(m):
            counts[key] += 1
            return f"[{tag}-{counts[key]}]"
        return _repl

    text = CUIT_CUIL_PATTERN.sub(_make_repl("cuit_cuil", "CUIT-CUIL"), text)
    text = EMAIL_PATTERN.sub(_make_repl("emails", "EMAIL"), text)
    text = DNI_PATTERN.sub(_make_repl("dni", "DNI"), text)
    text = PHONE_PATTERN.sub(_make_repl("telefonos", "TELEFONO"), text)
    return text, counts


def anonymize_export_data(value):
    counts = {"emails": 0, "cuit_cuil": 0, "dni": 0, "telefonos": 0}

    def walk(item):
        if isinstance(item, dict):
            return {key: walk(child) for key, child in item.items()}
        if isinstance(item, list):
            return [walk(child) for child in item]
        if isinstance(item, str) or (isinstance(item, int) and not isinstance(item, bool)):
            replacement, found = anonymize_export_text(str(item))
            for key, count in found.items():
                counts[key] += count
            return replacement if any(found.values()) else item
        return item

    return walk(value), counts
