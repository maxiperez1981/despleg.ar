import json
import re
import uuid
from datetime import datetime, timezone
def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")

def nid(n=12):
    return uuid.uuid4().hex[:n]

TITLE_TRAILING_WORDS = frozenset({
    "a", "al", "como", "con", "de", "del", "desde", "e", "el", "en", "entre", "hasta", "la", "las", "lo",
    "los", "mi", "mis", "ni", "o", "para", "por", "que", "se", "sin", "sobre", "su", "sus", "tu", "u",
    "un", "una", "unas", "unos", "y",
})


def title_of(text, limit=80):
    """Título provisorio: la primera oración del relato, cortada en una palabra completa."""
    clean = re.sub(r"\s+", " ", text or "").strip()
    if not clean:
        return "Situación sin título"
    first = re.split(r"(?<=[.!?])\s", clean, maxsplit=1)[0].strip().rstrip(".!?;:, ")
    if len(first) <= limit:
        return first
    words = first[:limit - 1].rsplit(" ", 1)[0].rstrip(".,;: ").split(" ")
    # No cortar en una palabra que pide continuación («…del terreno de…»).
    while len(words) > 1 and words[-1].lower() in TITLE_TRAILING_WORDS:
        words.pop()
    return " ".join(words).rstrip(".,;: ") + "…"

def parse_json(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None

def choice(v, allowed, default):
    return v if v in allowed else default

def safe_float(value, default=0.45):
    try:
        return float(value)
    except (TypeError, ValueError):
        labels = {"baja": 0.25, "media": 0.5, "alta": 0.75}
        return labels.get(str(value).lower(), default)

MOJIBAKE_MARKERS = ("\u00c3", "\u00c2", "\ufffd")

QUESTION_MARK_FIXES = {
    "desempe?o": "desempe\u00f1o",
    "Desempe?o": "Desempe\u00f1o",
    "peque?o": "peque\u00f1o",
    "peque?os": "peque\u00f1os",
    "Peque?o": "Peque\u00f1o",
    "Peque?os": "Peque\u00f1os",
    "se?al": "se\u00f1al",
    "se?ales": "se\u00f1ales",
    "Se?al": "Se\u00f1al",
    "Se?ales": "Se\u00f1ales",
    "da?o": "da\u00f1o",
    "Da?o": "Da\u00f1o",
    "a?o": "a\u00f1o",
    "a?os": "a\u00f1os",
    "pol?tica": "pol\u00edtica",
    "Pol?tica": "Pol\u00edtica",
    "pol?ticas": "pol\u00edticas",
    "Pol?ticas": "Pol\u00edticas",
    "revisi?n": "revisi\u00f3n",
    "Revisi?n": "Revisi\u00f3n",
    "formaci?n": "formaci\u00f3n",
    "Formaci?n": "Formaci\u00f3n",
    "Direcci?n": "Direcci\u00f3n",
    "direcci?n": "direcci\u00f3n",
    "evaluaci?n": "evaluaci\u00f3n",
    "Evaluaci?n": "Evaluaci\u00f3n",
    "evalu?o": "eval\u00fao",
    "Eval?o": "Eval\u00fao",
    "eval?a": "eval\u00faa",
    "Eval?a": "Eval\u00faa",
    "eval?an": "eval\u00faan",
    "Eval?an": "Eval\u00faan",
    "evalu?adas": "evaluadas",
    "Evalu?adas": "Evaluadas",
    "evalu?ados": "evaluados",
    "Evalu?ados": "Evaluados",
    "decisi?n": "decisi\u00f3n",
    "Decisi?n": "Decisi\u00f3n",
    "decisi?nes": "decisiones",
    "Decisi?nes": "Decisiones",
    "informaci?n": "informaci\u00f3n",
    "Informaci?n": "Informaci\u00f3n",
    "investigaci?n": "investigaci\u00f3n",
    "Investigaci?n": "Investigaci\u00f3n",
    "intervenci?n": "intervenci\u00f3n",
    "Intervenci?n": "Intervenci\u00f3n",
    "participaci?n": "participaci\u00f3n",
    "Participaci?n": "Participaci\u00f3n",
    "capacitaci?n": "capacitaci\u00f3n",
    "Capacitaci?n": "Capacitaci\u00f3n",
    "aceptaci?n": "aceptaci\u00f3n",
    "Aceptaci?n": "Aceptaci\u00f3n",
    "explicaci?n": "explicaci\u00f3n",
    "Explicaci?n": "Explicaci\u00f3n",
    "documentaci?n": "documentaci\u00f3n",
    "Documentaci?n": "Documentaci\u00f3n",
    "correcci?n": "correcci\u00f3n",
    "Correcci?n": "Correcci\u00f3n",
    "situaci?n": "situaci\u00f3n",
    "Situaci?n": "Situaci\u00f3n",
    "relaci?n": "relaci\u00f3n",
    "Relaci?n": "Relaci\u00f3n",
    "relaci?nes": "relaciones",
    "Relaci?nes": "Relaciones",
    "relaci?nal": "relacional",
    "Relaci?nal": "Relacional",
    "configuraci?n": "configuraci\u00f3n",
    "Configuraci?n": "Configuraci\u00f3n",
    "transformaci?n": "transformaci\u00f3n",
    "Transformaci?n": "Transformaci\u00f3n",
    "ocasi?n": "ocasi\u00f3n",
    "Ocasi?n": "Ocasi\u00f3n",
    "m?nimo": "m\u00ednimo",
    "m?nimos": "m\u00ednimos",
    "M?nimo": "M\u00ednimo",
    "M?nimos": "M\u00ednimos",
    "m?tricas": "m\u00e9tricas",
    "M?tricas": "M\u00e9tricas",
    "t?cnica": "t\u00e9cnica",
    "t?cnico": "t\u00e9cnico",
    "T?cnica": "T\u00e9cnica",
    "T?cnico": "T\u00e9cnico",
    "t?cnico": "t\u00e9cnico",
    "te?rica": "te\u00f3rica",
    "Te?rica": "Te\u00f3rica",
    "pr?ctico": "pr\u00e1ctico",
    "Pr?ctico": "Pr\u00e1ctico",
    "r?pido": "r\u00e1pido",
    "r?pida": "r\u00e1pida",
    "R?pido": "R\u00e1pido",
    "R?pida": "R\u00e1pida",
    "m?s": "m\u00e1s",
    "M?s": "M\u00e1s",
    "est?": "est\u00e1",
    "Est?": "Est\u00e1",
    "est?n": "est\u00e1n",
    "Est?n": "Est\u00e1n",
    "est?ndar": "est\u00e1ndar",
    "est?ndares": "est\u00e1ndares",
    "todav?a": "todav\u00eda",
    "Todav?a": "Todav\u00eda",
    "cu?n": "cu\u00e1n",
    "Cu?n": "Cu\u00e1n",
    "cu?les": "cu\u00e1les",
    "Cu?les": "Cu\u00e1les",
    "cu?l": "cu\u00e1l",
    "Cu?l": "Cu\u00e1l",
    "c?mo": "c\u00f3mo",
    "C?mo": "C\u00f3mo",
    "qu?": "qu\u00e9",
    "Qu?": "Qu\u00e9",
    "qui?n": "qui\u00e9n",
    "Qui?n": "Qui\u00e9n",
    "v?a": "v\u00eda",
    "V?a": "V\u00eda",
    "l?mites": "l\u00edmites",
    "L?mites": "L\u00edmites",
    "l?mite": "l\u00edmite",
    "L?mite": "L\u00edmite",
    "asimetr?a": "asimetr\u00eda",
    "Asimetr?a": "Asimetr\u00eda",
    "autom?ticas": "autom\u00e1ticas",
    "autom?tica": "autom\u00e1tica",
    "autom?tico": "autom\u00e1tico",
    "matem?tica": "matem\u00e1tica",
    "precisi?n": "precisi\u00f3n",
    "propensi?n": "propensi\u00f3n",
    "Propensi?n": "Propensi\u00f3n",
    "bit?cora": "bit\u00e1cora",
    "Bit?cora": "Bit\u00e1cora",
    "epistemol?gica": "epistemol\u00f3gica",
    "Epistemol?gica": "Epistemol\u00f3gica",
    "hip?tesis": "hip\u00f3tesis",
    "Hip?tesis": "Hip\u00f3tesis",
    "condici?n": "condici\u00f3n",
    "Condici?n": "Condici\u00f3n",
    "versi?n": "versi\u00f3n",
    "Versi?n": "Versi\u00f3n",
    "gen?ricos": "gen\u00e9ricos",
    "gen?rico": "gen\u00e9rico",
    "recibi?": "recibi\u00f3",
    "ocurri?": "ocurri\u00f3",
    "podr?": "podr\u00e1",
    "Podr?": "Podr\u00e1",
    "permitir?a": "permitir\u00eda",
    "permitir?an": "permitir\u00edan",
    "indicar?an": "indicar\u00edan",
    "indicar?a": "indicar\u00eda",
    "deber?a": "deber\u00eda",
    "podr?a": "podr\u00eda",
    "podr?an": "podr\u00edan",
    "ser?a": "ser\u00eda",
    "Reorganizaci?n": "Reorganizaci\u00f3n",
    "reorganizaci?n": "reorganizaci\u00f3n",
    "Implementaci?n": "Implementaci\u00f3n",
    "implementaci?n": "implementaci\u00f3n",
    "incorporaci?n": "incorporaci\u00f3n",
    "Incorporaci?n": "Incorporaci\u00f3n",
    "organizaci?n": "organizaci\u00f3n",
    "Organizaci?n": "Organizaci\u00f3n",
    "adopci?n": "adopci\u00f3n",
    "Adopci?n": "Adopci\u00f3n",
    "automatizaci?n": "automatizaci\u00f3n",
    "Automatizaci?n": "Automatizaci\u00f3n",
    "innovaci?n": "innovaci\u00f3n",
    "Innovaci?n": "Innovaci\u00f3n",
    "recomendaci?n": "recomendaci\u00f3n",
    "Recomendaci?n": "Recomendaci\u00f3n",
    "representaci?n": "representaci\u00f3n",
    "Representaci?n": "Representaci\u00f3n",
    "descripci?n": "descripci\u00f3n",
    "Descripci?n": "Descripci\u00f3n",
    "funci?n": "funci\u00f3n",
    "Funci?n": "Funci\u00f3n",
    "conversaci?n": "conversaci\u00f3n",
    "Conversaci?n": "Conversaci\u00f3n",
    "datificaci?n": "datificaci\u00f3n",
    "Datificaci?n": "Datificaci\u00f3n",
    "gesti?n": "gesti\u00f3n",
    "Gesti?n": "Gesti\u00f3n",
    "tensi?n": "tensi\u00f3n",
    "Tensi?n": "Tensi\u00f3n",
    "interpretaci?n": "interpretaci\u00f3n",
    "Interpretaci?n": "Interpretaci\u00f3n",
    "garant?as": "garant\u00edas",
    "Garant?as": "Garant\u00edas",
    "antig?edad": "antig\u00fcedad",
    "Antig?edad": "Antig\u00fcedad",
    "autonom?a": "autonom\u00eda",
    "Autonom?a": "Autonom\u00eda",
    "asim?trica": "asim\u00e9trica",
    "Asim?trica": "Asim\u00e9trica",
    "estrat?gico": "estrat\u00e9gico",
    "estrat?gica": "estrat\u00e9gica",
    "Estrat?gico": "Estrat\u00e9gico",
    "Estrat?gica": "Estrat\u00e9gica",
    "tecnol?gica": "tecnol\u00f3gica",
    "tecnol?gico": "tecnol\u00f3gico",
    "Tecnol?gica": "Tecnol\u00f3gica",
    "Tecnol?gico": "Tecnol\u00f3gico",
    "f?rtil": "f\u00e9rtil",
    "F?rtil": "F\u00e9rtil",
    "seg?n": "seg\u00fan",
    "Seg?n": "Seg\u00fan",
    "reducir?a": "reducir\u00eda",
    "Reducir?a": "Reducir\u00eda",
}

EXTRA_TEXT_FIXES = {
    "?Que": "\u00bfQue",
    "?Qu\u00e9": "\u00bfQu\u00e9",
    "?Como": "\u00bfComo",
    "?C\u00f3mo": "\u00bfC\u00f3mo",
    "?Cual": "\u00bfCual",
    "?Cu\u00e1l": "\u00bfCu\u00e1l",
    "?Cuales": "\u00bfCuales",
    "?Cu\u00e1les": "\u00bfCu\u00e1les",
    "?La ": "\u00bfLa ",
    "?El ": "\u00bfEl ",
    "?Las ": "\u00bfLas ",
    "?Los ": "\u00bfLos ",
    "?Una ": "\u00bfUna ",
    "?Un ": "\u00bfUn ",
    "?Quien": "\u00bfQuien",
    "?Qui\u00e9n": "\u00bfQui\u00e9n",
    "eval\u00faadas": "evaluadas",
    "Eval\u00faadas": "Evaluadas",
    "eval\u00faados": "evaluados",
    "Eval\u00faados": "Evaluados",
    "eval\u00faativa": "evaluativa",
    "Eval\u00faativa": "Evaluativa",
    "eval\u00faables": "evaluables",
    "Eval\u00faables": "Evaluables",
    "decisi\u00f3nes": "decisiones",
    "Decisi\u00f3nes": "Decisiones",
    "Francois": "Fran\u00e7ois",
    "formacion": "formaci\u00f3n",
    "Formacion": "Formaci\u00f3n",
    "metodo": "m\u00e9todo",
    "Metodo": "M\u00e9todo",
    "practico": "pr\u00e1ctico",
    "Practico": "Pr\u00e1ctico",
    "teorica": "te\u00f3rica",
    "Teorica": "Te\u00f3rica",
    "propension": "propensi\u00f3n",
    "Propension": "Propensi\u00f3n",
    "automatica": "autom\u00e1tica",
    "Automatica": "Autom\u00e1tica",
    "busqueda": "b\u00fasqueda",
    "Busqueda": "B\u00fasqueda",
    "ampliacion": "ampliaci\u00f3n",
    "Ampliacion": "Ampliaci\u00f3n",
    "maduracion": "maduraci\u00f3n",
    "Maduracion": "Maduraci\u00f3n",
    "estrategico": "estrat\u00e9gico",
    "Estrategico": "Estrat\u00e9gico",
    "exposicion": "exposici\u00f3n",
    "Exposicion": "Exposici\u00f3n",
    "propensi\u00f3nes": "propensiones",
    "Propensi\u00f3nes": "Propensiones",
}


_PLAIN_WORD = re.compile(r"^[A-Za-z]+$")


def _replace_fix(text, old, new):
    """Aplica una regla de tildes sin romper otras palabras.

    Si la regla es una palabra simple (solo letras sin tilde), cambia solo palabras
    completas, más una «s» de plural cuando termina en vocal: «limitacion» corrige
    «limitacion» pero no toca «limitaciones», y «tecnico» corrige «tecnicos».
    Las reglas que reparan caracteres dañados («situaci?n») o frases siguen
    reemplazando el texto tal cual.
    """
    if not _PLAIN_WORD.match(old):
        return text.replace(old, new)
    plural = "s?" if old[-1] in "aeiouAEIOU" else ""
    pattern = r"(?<!\w)" + old + "(" + plural + r")(?!\w)"
    return re.sub(pattern, lambda m: new + m.group(1), text)


def repair_question_marks(text):
    for fixes in (QUESTION_MARK_FIXES, EXTRA_TEXT_FIXES):
        for damaged, fixed in fixes.items():
            if damaged not in text:  # ninguna regla cambia algo que no está
                continue
            try:
                replacement = fixed.encode("ascii").decode("unicode_escape")
            except UnicodeEncodeError:
                replacement = fixed
            text = _replace_fix(text, damaged, replacement)
    return text


def repair_text(value):
    if not isinstance(value, str):
        return value
    text = value
    if any(marker in text for marker in MOJIBAKE_MARKERS):
        try:
            fixed = text.encode("latin1").decode("utf-8")
        except UnicodeError:
            fixed = text
        old_score = sum(text.count(marker) for marker in MOJIBAKE_MARKERS)
        new_score = sum(fixed.count(marker) for marker in MOJIBAKE_MARKERS)
        if new_score < old_score:
            text = fixed
    return repair_question_marks(text)

# Valores que son identificadores, no texto para leer: la reparación de tildes no los toca
# (por ejemplo, la clave de plano «maduracion» no debe volverse «maduración»).
IDENTIFIER_KEYS = frozenset({"layer"})


def repair_encoding(value):
    if isinstance(value, dict):
        return {k: (v if k in IDENTIFIER_KEYS and isinstance(v, str) else repair_encoding(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [repair_encoding(v) for v in value]
    return repair_text(value)


def pretty_text(value):
    if value is None:
        return ""
    text = repair_text(str(value))
    replacements = {
        "Situacion": "Situaci\u00f3n", "situacion": "situaci\u00f3n",
        "evalua": "eval\u00faa", "Evalua": "Eval\u00faa",
        "Evaluacion": "Evaluaci\u00f3n", "evaluacion": "evaluaci\u00f3n",
        "Implementacion": "Implementaci\u00f3n", "implementacion": "implementaci\u00f3n",
        "Validacion": "Validaci\u00f3n", "validacion": "validaci\u00f3n",
        "Decision": "Decisi\u00f3n", "decision": "decisi\u00f3n",
        "Maquina": "M\u00e1quina", "maquina": "m\u00e1quina",
        "tecnica": "t\u00e9cnica", "tecnico": "t\u00e9cnico", "tecnicamente": "t\u00e9cnicamente",
        "instalacion": "instalaci\u00f3n", "operacion": "operaci\u00f3n", "ventilacion": "ventilaci\u00f3n",
        "prospeccion": "prospecci\u00f3n", "preparacion": "preparaci\u00f3n",
        "intencion": "intenci\u00f3n", "sena": "se\u00f1a", "calculo": "c\u00e1lculo",
        "analisis": "an\u00e1lisis", "hipotesis": "hip\u00f3tesis", "indice": "\u00edndice",
        "senales": "se\u00f1ales", "relacion": "relaci\u00f3n", "conexion": "conexi\u00f3n",
        "tambien": "tambi\u00e9n", "todavia": "todav\u00eda", "automaticamente": "autom\u00e1ticamente",
        "matematica": "matem\u00e1tica", "precision": "precisi\u00f3n", "Interes": "Inter\u00e9s", "interes": "inter\u00e9s",
    }
    for old, new in replacements.items():
        try:
            replacement = new.encode("ascii").decode("unicode_escape")
        except UnicodeEncodeError:
            replacement = new
        text = _replace_fix(text, old, replacement)
    fixes = {
        "Eval" + chr(250) + "acion": "Evaluaci" + chr(243) + "n",
        "eval" + chr(250) + "acion": "evaluaci" + chr(243) + "n",
        "Eval" + chr(250) + "aci?n": "Evaluaci" + chr(243) + "n",
        "eval" + chr(250) + "aci?n": "evaluaci" + chr(243) + "n",
        "eval" + chr(250) + "ar": "evaluar",
        "eval" + chr(250) + "arse": "evaluarse",
        "relaci" + chr(243) + "nes": "relaciones",
        "Relaci" + chr(243) + "nes": "Relaciones",
        "conexi" + chr(243) + "nes": "conexiones",
        "Conexi" + chr(243) + "nes": "Conexiones",
        "conclusi" + chr(243) + "nes": "conclusiones",
        "Conclusi" + chr(243) + "nes": "Conclusiones",
        "eval" + chr(250) + "aci" + chr(243) + "n": "evaluaci" + chr(243) + "n",
        "Eval" + chr(250) + "aci" + chr(243) + "n": "Evaluaci" + chr(243) + "n",
        "interrupcion": "interrupci" + chr(243) + "n",
        "conclusion": "conclusi" + chr(243) + "n",
        "Que relaci" + chr(243) + "n": chr(191) + "Qu? relaci?n",
        chr(191) + "Qu? relaci?n": chr(191) + "Qu? relaci?n",
        "Qu? relaci?n": "Qu? relaci?n",
        "limitacion": "limitaci" + chr(243) + "n",
        "Limitacion": "Limitaci" + chr(243) + "n",
    }
    for old_fix, new_fix in fixes.items():
        text = _replace_fix(text, old_fix, new_fix)
    text = text.replace(chr(191) + "Qu? relaci?n", chr(191) + "Qu" + chr(233) + " relaci" + chr(243) + "n")
    text = text.replace("Qu? relaci?n", "Qu" + chr(233) + " relaci" + chr(243) + "n")
    qm_fixes = {
        "situaci?n": "situaci" + chr(243) + "n",
        "Situaci?n": "Situaci" + chr(243) + "n",
        "dej?": "dej" + chr(243),
        "comit?": "comit" + chr(233),
        "contin?e": "contin" + chr(250) + "e",
        "encontr?": "encontr" + chr(243),
        "Afirmaci?n": "Afirmaci" + chr(243) + "n",
        "Tensi?n": "Tensi" + chr(243) + "n",
        "m?nimo": "m" + chr(237) + "nimo",
        "m?nimos": "m" + chr(237) + "nimos",
        "soluci?n": "soluci" + chr(243) + "n",
        "Prop?sito": "Prop" + chr(243) + "sito",
        "Informaci?n": "Informaci" + chr(243) + "n",
        "maduraci?n": "maduraci" + chr(243) + "n",
        "operaci?n": "operaci" + chr(243) + "n",
        "m?quina": "m" + chr(225) + "quina",
        "M?quina": "M" + chr(225) + "quina",
        "todav?a": "todav" + chr(237) + "a",
        "garantia": "garant" + chr(237) + "a",
        "tecnologico": "tecnol" + chr(243) + "gico",
        "investigacion": "investigaci" + chr(243) + "n",
        "por si sola": "por s" + chr(237) + " sola",
        "de situaci?n": "de situaci" + chr(243) + "n",
        "de maduraci?n": "de maduraci" + chr(243) + "n",
        "Disposici?n": "Disposici" + chr(243) + "n",
        "disposici?n": "disposici" + chr(243) + "n",
        "est?": "est" + chr(225),
        "tensi?n": "tensi" + chr(243) + "n",
        "Tensi?n": "Tensi" + chr(243) + "n",
        "se?ales": "se" + chr(241) + "ales",
        "Se?ales": "Se" + chr(241) + "ales",
        "t?cnica": "t" + chr(233) + "cnica",
        "T?cnica": "T" + chr(233) + "cnica",
        "Propensi?n": "Propensi" + chr(243) + "n",
        "propensi?n": "propensi" + chr(243) + "n",
        "inter?s": "inter" + chr(233) + "s",
        "Inter?s": "Inter" + chr(233) + "s",
        "autom?ticamente": "autom" + chr(225) + "ticamente",
        "qu?": "qu" + chr(233),
        "Qu?": "Qu" + chr(233),
        "cambiar?an": "cambiar" + chr(237) + "an",
        "permitir?an": "permitir" + chr(237) + "an",
        "C?mo": "C" + chr(243) + "mo",
        "Peg?": "Peg" + chr(225),
        "despu?s": "despu" + chr(233) + "s",
        "Le?": "Le" + chr(233),
        "r?pida": "r" + chr(225) + "pida",
        "Maduraci?n": "Maduraci" + chr(243) + "n",
        "instalaci?n": "instalaci" + chr(243) + "n",
        "Instalaci?n": "Instalaci" + chr(243) + "n",
        "distingu?": "distingu" + chr(237),
        "hip?tesis": "hip" + chr(243) + "tesis",
        "Hip?tesis": "Hip" + chr(243) + "tesis",
        "condici?n": "condici" + chr(243) + "n",
        "Condici?n": "Condici" + chr(243) + "n",
        "recorr?": "recorr" + chr(233),
        "busc?": "busc" + chr(225),
        "conserv?": "conserv" + chr(225),
        "propon?": "propon" + chr(233),
        "investigaci?n": "investigaci" + chr(243) + "n",
        "preparaci?n": "preparaci" + chr(243) + "n",
        "decisi?n": "decisi" + chr(243) + "n",
        "Decisi?n": "Decisi" + chr(243) + "n",
        "f?rtil": "f" + chr(233) + "rtil",
        "F?rtil": "F" + chr(233) + "rtil",
        "se?as": "se" + chr(241) + "as",
        "Se?as": "Se" + chr(241) + "as",
        "c?lculo": "c" + chr(225) + "lculo",
        "C?lculo": "C" + chr(225) + "lculo",
        "garant?a": "garant" + chr(237) + "a",
        "Garant?a": "Garant" + chr(237) + "a",
        "instrucci?n": "instrucci" + chr(243) + "n",
        "Instrucci?n": "Instrucci" + chr(243) + "n",
    }
    for old_qm, new_qm in qm_fixes.items():
        text = _replace_fix(text, old_qm, new_qm)
    extra_qm_fixes = {
        "cu?n": "cu" + chr(225) + "n",
        "t?cnico": "t" + chr(233) + "cnico",
        "t?cnica": "t" + chr(233) + "cnica",
        "implementaci?n": "implementaci" + chr(243) + "n",
        "?ndice": chr(237) + "ndice",
        "bit?cora": "bit" + chr(225) + "cora",
        "conversaci?n": "conversaci" + chr(243) + "n",
        "epistemol?gica": "epistemol" + chr(243) + "gica",
        "Epistemol?gica": "Epistemol" + chr(243) + "gica",
        "clasificaci?n": "clasificaci" + chr(243) + "n",
        "s? mismos": "s" + chr(237) + " mismos",
        "versi?n": "versi" + chr(243) + "n",
        "gen?ricos": "gen" + chr(233) + "ricos",
        "recibi?": "recibi" + chr(243),
        "anonimizaci?n": "anonimizaci" + chr(243) + "n",
        "Anonimizaci?n": "Anonimizaci" + chr(243) + "n",
        "bitacora": "bit" + chr(225) + "cora",
        "Bitacora": "Bit" + chr(225) + "cora",
        "seccion": "secci" + chr(243) + "n",
        "Seccion": "Secci" + chr(243) + "n",
        "minimo": "m" + chr(237) + "nimo",
        "minimos": "m" + chr(237) + "nimos",
        "Minimo": "M" + chr(237) + "nimo",
        "Minimos": "M" + chr(237) + "nimos",
        "condiciones": "condiciones",
        "Condiciones": "Condiciones",
        "condici" + chr(243) + "nes": "condiciones",
        "Condici" + chr(243) + "nes": "Condiciones",
        "condicion": "condici" + chr(243) + "n",
        "Condicion": "Condici" + chr(243) + "n",
        "informacion": "informaci" + chr(243) + "n",
        "Informacion": "Informaci" + chr(243) + "n",
        "disposicion": "disposici" + chr(243) + "n",
        "Disposicion": "Disposici" + chr(243) + "n",
        "estan": "est" + chr(225) + "n",
        "Esta semana": "Esta semana",
        "est" + chr(225) + " semana": "esta semana",
        "indicaria": "indicar" + chr(237) + "a",
        "indicarias": "indicar" + chr(237) + "as",
        "indicaria": "indicar" + chr(237) + "a",
        "indicari": "indicar" + chr(237),
        "indicaran": "indicar" + chr(237) + "an",
        "indicarios": "indicar" + chr(237) + "os",
        "indicaria": "indicar" + chr(237) + "a",
        "indicaran": "indicar" + chr(237) + "an",
        "cambio de estado": "cambi" + chr(243) + " de estado",
        "vinculo": "v" + chr(237) + "nculo",
        "vinculos": "v" + chr(237) + "nculos",
        "Vinculo": "V" + chr(237) + "nculo",
        "Vinculos": "V" + chr(237) + "nculos",
        "relaci" + chr(243) + "nal": "relacional",
        "Relaci" + chr(243) + "nal": "Relacional",
    }
    for old_extra, new_extra in extra_qm_fixes.items():
        text = _replace_fix(text, old_extra, new_extra)
    text = text.replace("conclusi" + chr(243) + "nes", "conclusiones")
    text = text.replace("condici" + chr(243) + "nes", "condiciones")
    text = text.replace("Condici" + chr(243) + "nes", "Condiciones")
    text = text.replace("relaci" + chr(243) + "nes", "relaciones")
    text = text.replace("condici" + chr(243) + "na", "condiciona")
    text = text.replace("Condici" + chr(243) + "na", "Condiciona")
    text = text.replace("Relaci" + chr(243) + "nes", "Relaciones")
    text = text.replace("Conclusions", "Conclusiones")
    text = text.replace("Eval" + chr(250) + "ar", "Evaluar")
    text = text.replace("eval" + chr(250) + "ar", "evaluar")
    text = text.replace("Eval" + chr(250) + "ado", "Evaluado")
    text = text.replace("eval" + chr(250) + "ado", "evaluado")
    text = text.replace("inter" + chr(233) + "ses", "intereses")
    text = text.replace("Inter" + chr(233) + "ses", "Intereses")
    return repair_question_marks(text)
