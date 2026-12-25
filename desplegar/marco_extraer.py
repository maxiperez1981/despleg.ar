"""Lee un PDF o un Word en un proceso aparte, con memoria y tiempo acotados.

Un archivo hostil puede agotar la memoria o intentar que el lector de PDF cargue código desde una ruta
elegida por el archivo (CVE-2025-64512). Acá solo muere este proceso, no la aplicación.

Uso: python marco_extraer.py .pdf|.docx < archivo > texto
"""
import io
import re
import sys
import zipfile

MEMORIA = 768 * 1024 * 1024
SEGUNDOS = 20
MAX_DESCOMPRIMIDO = 40 * 1024 * 1024


def limitar():
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORIA, MEMORIA))
    resource.setrlimit(resource.RLIMIT_CPU, (SEGUNDOS, SEGUNDOS))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))  # no puede escribir archivos


def blindar_pdfminer():
    """Los mapas de caracteres solo se cargan por nombre simple, nunca por una ruta."""
    from pdfminer import cmapdb
    original = cmapdb.CMapDB._load_data.__func__

    def seguro(cls, name):
        if not re.fullmatch(r"[A-Za-z0-9+_-][A-Za-z0-9+._-]*", str(name).replace("\0", "")):
            raise cls.CMapNotFound(name)
        return original(cls, name)

    cmapdb.CMapDB._load_data = classmethod(seguro)


def pdf(datos):
    blindar_pdfminer()
    from pdfminer.high_level import extract_text
    return extract_text(io.BytesIO(datos), maxpages=200)


def docx(datos):
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_DESCOMPRIMIDO:
            raise ValueError("demasiado grande al descomprimir")
    from docx import Document
    documento = Document(io.BytesIO(datos))
    lineas = []
    for p in documento.paragraphs:
        estilo = (p._p.style or "").lower()  # id del estilo: resolver el nombre por párrafo es muy lento
        marca = "## " if estilo.startswith(("heading", "ttulo", "título", "titulo")) else ""
        lineas.append(marca + p.text)
    for tabla in documento.tables:
        lineas += [" | ".join(c.text for c in fila.cells) for fila in tabla.rows]
    return "\n".join(lineas)


def main():
    limitar()
    texto = {".pdf": pdf, ".docx": docx}[sys.argv[1]](sys.stdin.buffer.read())
    sys.stdout.buffer.write(texto[:2_000_000].encode("utf-8", "replace"))


if __name__ == "__main__":
    main()
