"""La demostración es estática, no llama a ningún proveedor y funciona en celular y computadora."""
import functools
import html
import http.server
import json
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
DEMO = RAIZ / "demo"
PUB = DEMO / "publico"


def test_published_files_match_their_sources(tmp_path):
    copia = tmp_path / "demo"
    shutil.copytree(DEMO, copia, ignore=shutil.ignore_patterns("publico"))
    subprocess.run([sys.executable, str(copia / "construir.py")], check=True, capture_output=True)
    for f in (copia / "publico").iterdir():
        assert f.read_bytes() == (PUB / f.name).read_bytes(), f.name


def test_the_demo_cannot_send_anything():
    codigo = (PUB / "demo.js").read_text(encoding="utf-8")
    for prohibido in ("fetch(", "XMLHttpRequest", "sendBeacon", "WebSocket", "EventSource", "localStorage",
                      "document.cookie", "innerHTML", "importScripts", "new Image"):
        assert prohibido not in codigo, prohibido
    pagina = (PUB / "index.html").read_text(encoding="utf-8")
    assert "connect-src 'none'" in pagina and "form-action 'none'" in pagina and "noindex" in pagina
    assert "<form" not in pagina
    assert re.findall(r'(?:src|href)="(http[^"]+)"', pagina) == []


def test_only_fictitious_data_and_no_account_data():
    datos = (PUB / "datos.js").read_text(encoding="utf-8")
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w+", datos)
    assert not re.search(r'"(sids|usuarios|equipo|creada_por|autor_id|situation_id)":', datos)


def test_texts_live_apart_from_the_code():
    codigo = (PUB / "demo.js").read_text(encoding="utf-8")
    textos = json.loads((DEMO / "textos.es.json").read_text(encoding="utf-8"))
    assert textos["cartel"] == "Demostración con un caso ficticio" and textos["cartel"] not in codigo
    assert "Alondra" not in codigo and "desarrollo de" not in codigo


class _Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.mark.skipif(not shutil.which("chromium-browser"), reason="necesita Chromium")
@pytest.mark.parametrize("ancho", [360, 390, 1280])
def test_walk_through_in_a_real_browser(tmp_path, ancho):
    shutil.copytree(PUB, tmp_path / "demo")
    shutil.copy(RAIZ / "tests" / "demo_recorrido.js", tmp_path / "recorrido.js")
    (tmp_path / "prueba.html").write_text(
        '<!doctype html><meta charset="utf-8"><iframe id="marco" style="height:800px;border:0"></iframe>'
        '<pre id="res"></pre><script src="/recorrido.js"></script>', encoding="utf-8")
    servidor = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_Silencioso, directory=str(tmp_path)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        dom = subprocess.run(
            ["chromium-browser", "--headless", "--no-sandbox", "--disable-gpu", f"--user-data-dir={tmp_path}/perfil",
             "--window-size=1400,900", "--virtual-time-budget=8000", "--dump-dom",
             f"http://127.0.0.1:{servidor.server_port}/prueba.html?ancho={ancho}"],
            capture_output=True, text=True, timeout=90).stdout
    finally:
        servidor.shutdown()
    res = json.loads(html.unescape(re.search(r'<pre id="res">(.*?)</pre>', dom, re.S).group(1)))
    assert res["errores"] == [] and res["desbordes"] == []
    assert len(set(res["pasos"])) == 9
    assert res["cartel"] == "Demostración con un caso ficticio"
    assert "despleg.ar, un desarrollo de Maximiliano Pérez" in res["pie"]
    assert res["enlaces"] == ["https://doi.org/10.5281/zenodo.23988812"]
    assert res["visibles_despues"] == res["ocultas_antes"] + 3  # las amplitudes ajenas, recién después
    assert res["inyectado"] == 0 and res["propio"]
    assert res["sin_publicar"] == res["lecturas_antes"] and res["lecturas_despues"] == res["lecturas_antes"] + 3
    assert res["apagadas"] == 3 and res["ia_apagadas"] == 0 and res["ia_encendidas"] == res["rotulos"] > 0
    assert res["revisado"] and res["decision"]
    assert res["guardado"] == 1 and res["tras_reiniciar"] == 0 and res["cookies"] == "" and res["local"] == 0
    assert set(res["recursos"]) == {"/demo/demo.css", "/demo/datos.js", "/demo/demo.js"}
