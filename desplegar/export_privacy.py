"""Ocultado parcial de identificadores: en las exportaciones y en lo que se envía a un proveedor de IA.

No es anonimización: nombres propios, direcciones, instituciones y montos no se detectan.
"""
import json
import re


EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


CUIT_CUIL_PATTERN = re.compile(r"\b(20|23|24|27|30|33|34)-?\d{8}-?\d\b")


# Los límites con letras evitan cortar identificadores internos que traen tiradas de números.
PHONE_PATTERN = re.compile(r"(?<![A-Za-z0-9_])(?:\+?54[\s.-]?)?(?:9[\s.-]?)?(?:11|[2-9]\d{1,3})[\s.-]?\d{3,4}[\s.-]?\d{4}(?![A-Za-z0-9_])")


DNI_PATTERN = re.compile(r"\b\d{1,2}\.\d{3}\.\d{3}\b")


# España
NIE_PATTERN = re.compile(r"(?<![A-Za-z0-9_])[XYZ]-?\d{7}-?[A-Z](?![A-Za-z0-9_])")
DNI_ES_PATTERN = re.compile(r"(?<![A-Za-z0-9_])\d{8}-?[A-HJ-NP-TV-Z](?![A-Za-z0-9_])")
PHONE_ES_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_+])(?:"
    r"(?:\+34|0034)[ .-]?[6-9](?:[ .-]?\d){8}"      # con prefijo del país
    r"|[6-9]\d{2}([ .-])\d{3}\1\d{3}"               # 612 345 678
    r"|[6-9]\d{2}([ .-])\d{2}\2\d{2}\2\d{2}"        # 612 34 56 78
    r"|[67]\d{8}"                                   # móvil escrito de corrido
    r")(?![A-Za-z0-9_])")


_REGLAS = (
    (CUIT_CUIL_PATTERN, "cuit_cuil", "CUIT-CUIL", False),
    (EMAIL_PATTERN, "emails", "EMAIL", False),
    (DNI_PATTERN, "dni", "DNI", True),
    (NIE_PATTERN, "dni", "NIE", False),
    (DNI_ES_PATTERN, "dni", "DNI", False),
    (PHONE_ES_PATTERN, "telefonos", "TELEFONO", True),
    (PHONE_PATTERN, "telefonos", "TELEFONO", True),
)

_ANTES_DINERO = re.compile(r"(?:\$|€|\bUSD|\bEUR|\bARS)\s*$")
_DESPUES_DINERO = re.compile(r"^\s*(?:pesos\b|euros\b|d[oó]lares\b|USD\b|EUR\b|€)")
_ANIOS = re.compile(r"^(?:19|20)\d\d(?:[\s.-](?:19|20)\d\d)+$")


def _es_cifra(text, m):
    """Un monto o una lista de años no son un documento ni un teléfono."""
    return bool(_ANTES_DINERO.search(text[max(0, m.start() - 8):m.start()])
                or _DESPUES_DINERO.match(text[m.end():m.end() + 12])
                or _ANIOS.match(m.group(0)))


def _sustituir(text, nueva_marca):
    for pattern, key, tag, puede_ser_cifra in _REGLAS:
        def _repl(m, key=key, tag=tag, revisar=puede_ser_cifra, texto=text):
            if revisar and _es_cifra(texto, m):
                return m.group(0)
            return nueva_marca(key, tag, m.group(0))
        text = pattern.sub(_repl, text)
    return text


def anonymize_export_text(text):
    """Ocultado por patrón de emails, CUIT/CUIL, DNI, NIE y teléfonos (Argentina y España).

    NO detecta nombres propios, direcciones, instituciones ni montos: eso sigue exigiendo revisión
    manual antes de compartir el contexto fuera del entorno propio.
    """
    counts = {"emails": 0, "cuit_cuil": 0, "dni": 0, "telefonos": 0}
    if not text:
        return text, counts

    def marca(key, tag, original):
        counts[key] += 1
        return f"[{tag}-{counts[key]}]"

    return _sustituir(text, marca), counts


def ocultar_para_envio(system, user):
    """(system, user, reponer): el proveedor ve marcas; `reponer` devuelve los datos a su respuesta, acá."""
    marcas, originales = {}, {}

    def marca(key, tag, original):
        if original not in marcas:
            nueva = f"[{tag}-{len(marcas) + 1}]"
            marcas[original] = nueva
            originales[nueva] = original
        return marcas[original]

    system = _sustituir(system, marca) if system else system
    user = _sustituir(user, marca) if user else user

    def reponer(respuesta):
        for nueva, original in originales.items():
            # La respuesta es JSON: el dato vuelve escapado para no romperlo.
            respuesta = respuesta.replace(nueva, json.dumps(original, ensure_ascii=False)[1:-1])
        return respuesta

    return system, user, reponer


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
