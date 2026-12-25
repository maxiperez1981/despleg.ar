"""Lectura y división en secciones de los documentos institucionales, y control de lo que propone la IA."""
import re
import subprocess
import sys
from pathlib import Path

from .export_privacy import anonymize_export_text

LECTOR = Path(__file__).with_name("marco_extraer.py")
MAX_BYTES = 5 * 1024 * 1024
MAX_CARACTERES = 400_000
MAX_SECCION = 3000
FORMATOS = (".txt", ".md", ".docx", ".pdf")
_ENCABEZADO = re.compile(
    r"^(#{1,6}\s+\S.*|(art[íi]culo|art\.|cap[íi]tulo|t[íi]tulo|secci[óo]n|anexo)\s+(\d+[°º]?|[IVXLC]+\b|[A-Z]\b).*|\d{1,2}(\.\d{1,2})*[.)]\s+\S.{0,110})$",
    re.IGNORECASE)


def extraer(nombre_archivo, datos):
    """Texto plano del archivo. No comprueba que sea auténtico ni que esté vigente."""
    if len(datos) > MAX_BYTES:
        raise ValueError("El archivo supera los 5 MB.")
    extension = "." + nombre_archivo.rsplit(".", 1)[-1].lower() if "." in nombre_archivo else ""
    if extension not in FORMATOS:
        raise ValueError("Se aceptan archivos .txt, .md, .docx y .pdf.")
    if extension in (".pdf", ".docx"):
        # En un proceso aparte, con límites: ver marco_extraer.
        try:
            salida = subprocess.run([sys.executable, "-I", str(LECTOR), extension], input=datos, capture_output=True,
                                    timeout=30)
        except subprocess.TimeoutExpired:
            salida = None
        if salida is None or salida.returncode != 0:
            raise ValueError("No se pudo leer el archivo (puede estar dañado o ser demasiado complejo). "
                             "Probá con otro formato o pegá el texto.")
        texto = salida.stdout.decode("utf-8", "replace")
    else:
        try:
            texto = datos.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValueError("El archivo de texto tiene que estar en UTF-8.")
    if not texto.strip():
        raise ValueError("No se encontró texto. Si es un PDF escaneado, pegá el texto a mano.")
    return texto


def secciones(texto):
    """[(título, texto)] según encabezados; lo muy largo se parte y sin encabezados se agrupa por párrafos."""
    texto = texto.replace("\r\n", "\n").replace("\x0c", "\n").replace("\x00", "")
    if len(texto) > MAX_CARACTERES:
        raise ValueError("El documento es demasiado largo (más de 400.000 caracteres). Cargalo en partes.")
    bloques, titulo, lineas = [], "", []

    def cerrar():
        cuerpo = "\n".join(lineas).strip()
        if cuerpo or titulo:
            bloques.append((titulo, cuerpo or titulo))

    for linea in texto.split("\n"):
        limpia = " ".join(linea.split())
        if limpia and len(limpia) <= 160 and _ENCABEZADO.match(limpia):
            cerrar()
            titulo, lineas = limpia.lstrip("# "), []
            if re.match(r"(art[íi]culo|art\.|\d)", titulo, re.IGNORECASE) and len(titulo) > 60:
                lineas, titulo = [titulo], titulo[:60].rsplit(" ", 1)[0] + "…"
        else:
            lineas.append(linea.rstrip())
    cerrar()
    salida = []
    for titulo, cuerpo in bloques:
        partes, actual = [], ""
        for parrafo in re.split(r"\n\s*\n|\n(?=\s*[-•*])", cuerpo):
            parrafo = parrafo.strip()
            while len(parrafo) > MAX_SECCION:
                corte = parrafo.rfind(" ", 0, MAX_SECCION)
                corte = corte if corte > 0 else MAX_SECCION
                partes += [actual] if actual else []
                partes.append(parrafo[:corte])
                actual, parrafo = "", parrafo[corte:].strip()
            if actual and len(actual) + len(parrafo) + 2 > MAX_SECCION:
                partes.append(actual)
                actual = ""
            actual = f"{actual}\n\n{parrafo}" if actual else parrafo
        partes += [actual] if actual else []
        for i, parte in enumerate(partes, 1):
            nombre = titulo or f"Sección {len(salida) + 1}"
            salida.append(((nombre + (f" (parte {i})" if len(partes) > 1 else ""))[:160], parte))
    if not salida:
        raise ValueError("El documento no tiene texto.")
    return salida


def _plano(texto):
    return " ".join((texto or "").split())


def cita_valida(cita, texto_seccion):
    """La cita son oraciones completas de la sección, palabra por palabra. Un fragmento puede invertir el sentido."""
    cita = _plano(cita).strip("«»\"“” ")
    if not 20 <= len(cita) <= 600:
        return None
    unidades = [_plano(u) for u in re.split(r"(?<=[.;!?])\s+|\n\s*\n|\n(?=\s*(?:[-•*]|[a-z0-9]{1,2}[.)]))", texto_seccion or "")
                if u.strip()]
    for i in range(len(unidades)):
        junto = ""
        for unidad in unidades[i:]:
            junto = f"{junto} {unidad}".strip()
            if junto.rstrip(".;") == cita.rstrip(".;"):
                return junto
            if len(junto) > len(cita) + 2:
                break
    return None


def pedido(documentos, textos, limite_documentos=60000, limite_textos=60000, limpiar=None):
    """documentos: [(doc_id, [(n, titulo, texto)])]; textos: [(clave, rótulo, texto)].

    Devuelve (pedido, {código: (doc_id, n)}, {código: clave}, secciones_omitidas, textos_omitidos).
    """
    mapa_s, mapa_t, lineas_d, lineas_t = {}, {}, [], []
    usados, posicion = 0, 0
    total = sum(len(s) for _, s in documentos)
    while any(posicion < len(s) for _, s in documentos):
        for i, (did, secs) in enumerate(documentos, 1):
            if posicion < len(secs):
                n, titulo, texto = secs[posicion]
                bloque = anonymize_export_text(f"[D{i}.{n}] {titulo}\n{texto}")[0]
                if usados + len(bloque) <= limite_documentos:
                    usados += len(bloque)
                    mapa_s[f"D{i}.{n}"] = (did, n)
                    lineas_d.append(bloque)
        posicion += 1
    usados = 0
    for j, (clave, rotulo, texto) in enumerate(textos, 1):
        texto = anonymize_export_text(texto)[0]
        texto = limpiar(texto) if limpiar else texto
        linea = f"T{j} [{rotulo}] {' '.join(texto.split())[:6000]}"
        if usados + len(linea) <= limite_textos:
            usados += len(linea)
            mapa_t[f"T{j}"] = clave
            lineas_t.append(linea)
    cuerpo = "DOCUMENTOS\n" + "\n\n".join(lineas_d) + "\n\nTEXTOS\n" + "\n".join(lineas_t)
    return cuerpo, mapa_s, mapa_t, total - len(mapa_s), len(textos) - len(mapa_t)
