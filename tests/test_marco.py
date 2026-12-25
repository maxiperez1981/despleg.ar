"""Marco institucional, contra una base PostgreSQL de prueba. Documentos y casos ficticios."""
import io
import json
import re

import pytest

from test_teams import URL, client_for, frame, item_id, new_case, new_team, page, people, post, share  # noqa: F401

pytestmark = pytest.mark.skipif(not URL.split("?")[0].endswith("_test"), reason="necesita una base de prueba")

if URL.split("?")[0].endswith("_test"):
    import app
    from desplegar import accounts, teams
    from desplegar import marco as mx
    from desplegar import marco_texto

ART3 = "Las carreras con menos de veinte inscriptos en dos años seguidos se revisan antes de cualquier cierre."
ART4 = "Ningún plan de estudios puede modificarse durante el período de acreditación vigente."
REGLAMENTO = f"REGLAMENTO FICTICIO\n\nArtículo 3\n{ART3}\n\nArtículo 4\n{ART4}\n"
RELATO = "La coordinación quiere cambiar el plan de estudios antes de mitad de año."


def filas(sql, *args):
    with accounts.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def cargar(persona, nombre="Reglamento ficticio", visibilidad="institucion", texto=REGLAMENTO, **extra):
    r = post(persona["c"], "/marco", nombre=nombre, vigencia="desde 2025", visibilidad=visibilidad, texto=texto, **extra)
    return r.headers["Location"].rsplit("/", 1)[-1]


def activar_caso(persona, sid, did):
    post(persona["c"], f"/s/{sid}/marco/activar", documento=did)


def claves(persona, sid):
    return list(mx.vista(persona["id"], sid)["textos"])


def modelo(monkeypatch, pedidos, datos=(), tensiones=()):
    """datos: (fragmento_seccion, cita); tensiones: (fragmento_texto, fragmento_seccion)."""
    def falso(system, user, fallback, **kwargs):
        pedidos.append(user)
        documentos, textos = user.split("\n\nTEXTOS\n")

        def seccion(fragmento):
            actual = None
            for linea in documentos.splitlines():
                m = re.match(r"\[(D\d+\.\d+)\]", linea)
                actual = m.group(1) if m else actual
                if fragmento in linea:
                    return actual

        def texto(fragmento):
            return next((l.split(" ")[0] for l in textos.splitlines() if fragmento in l), "T99")

        return {"datos": [{"s": seccion(f), "cita": c} for f, c in datos],
                "tensiones": [{"t": texto(a), "s": seccion(b)} for a, b in tensiones], "_engine_ok": True}
    monkeypatch.setattr(app, "call_ai", falso)


def pedir_caso(persona, sid, enviar=None, **extra):
    return post(persona["c"], f"/s/{sid}/marco/proponer", confirmo="1",
                enviar=claves(persona, sid) if enviar is None else enviar, **extra)


# --- documentos ------------------------------------------------------------------------------

def test_formats_and_sections():
    partes = marco_texto.secciones(marco_texto.extraer("r.txt", REGLAMENTO.encode()))
    assert [t for t, _ in partes] == ["Sección 1", "Artículo 3", "Artículo 4"] and partes[1][1] == ART3
    from docx import Document
    documento = Document()
    documento.add_heading("Ingreso", level=1)
    documento.add_paragraph(ART3)
    salida = io.BytesIO()
    documento.save(salida)
    assert marco_texto.secciones(marco_texto.extraer("r.docx", salida.getvalue())) == [("Ingreso", ART3)]
    for nombre, datos in (("r.exe", b"x"), ("r.pdf", b"no es un pdf"), ("r.txt", b"   ")):
        with pytest.raises(ValueError):
            marco_texto.extraer(nombre, datos)
    largo = marco_texto.secciones("Artículo 1\n" + "palabra " * 1500)
    assert len(largo) > 1 and all(len(c) <= marco_texto.MAX_SECCION for _, c in largo)


def test_loading_a_document_puts_it_in_no_case(people):
    ana, beto, _ = people
    sid = new_case(ana, RELATO)
    did = cargar(ana)
    assert mx.vista(ana["id"], sid)["documentos"] == [] and mx.vista(ana["id"], sid)["hallazgos"] == []
    pantalla = page(ana["c"], f"/marco/{did}")
    for esperado in ("Artículo 3", "desde 2025", ana["name"], "versión 1", "no verifica"):
        assert esperado in pantalla, esperado
    activar_caso(ana, sid, did)
    assert [d["id"] for d in mx.vista(ana["id"], sid)["documentos"]] == [did]


def test_upload_a_file_and_keep_old_versions(people):
    ana, beto, _ = people
    with ana["c"].session_transaction() as s:
        s["_csrf_token"] = "t"
    r = ana["c"].post("/marco", data={"_csrf_token": "t", "nombre": "Procedimiento", "visibilidad": "personal",
                                      "archivo": (io.BytesIO(REGLAMENTO.encode()), "p.txt")},
                      content_type="multipart/form-data")
    primero = r.headers["Location"].rsplit("/", 1)[-1]
    nuevo = cargar(ana, "Procedimiento", "personal", "Artículo 1\nTexto de la segunda versión.", reemplaza=primero)
    docs = {d["id"]: d for d in mx.biblioteca(ana["id"])}
    assert docs[primero]["reemplazado"] and docs[nuevo]["version"] == 2 and not docs[nuevo]["reemplazado"]
    assert ART3 in page(ana["c"], f"/marco/{primero}")


def test_private_documents_are_private(people):
    ana, beto, _ = people
    did = cargar(ana, "Borrador interno", "personal")
    assert beto["c"].get(f"/marco/{did}").status_code == 404
    assert "Borrador interno" not in page(beto["c"], "/marco")
    sid = new_case(beto, RELATO)
    assert post(beto["c"], f"/s/{sid}/marco/activar", documento=did).status_code == 404
    post(beto["c"], f"/marco/{did}/borrar", confirmar="BORRAR")
    assert did in {d["id"] for d in mx.biblioteca(ana["id"])}


def test_another_person_cannot_use_my_case(people):
    ana, beto, _ = people
    sid = new_case(ana, RELATO)
    assert beto["c"].get(f"/s/{sid}/marco").status_code in (403, 404)
    assert post(beto["c"], f"/s/{sid}/marco/activar", documento=cargar(beto)).status_code in (403, 404)


# --- envío a proveedores ----------------------------------------------------------------------

def test_no_send_documents_never_reach_a_provider(people, monkeypatch):
    ana, _, _ = people
    sid = new_case(ana, RELATO)
    reservado = cargar(ana, "Reservado", texto="Artículo 9\nCLAUSULA-QUE-NO-SALE sobre el presupuesto interno.",
                       no_enviar="1")
    activar_caso(ana, sid, reservado)
    pedidos = []
    modelo(monkeypatch, pedidos)
    pedir_caso(ana, sid)
    assert pedidos == []  # no hay nada que se pueda enviar
    activar_caso(ana, sid, cargar(ana))
    pedir_caso(ana, sid)
    assert len(pedidos) == 1 and "CLAUSULA-QUE-NO-SALE" not in pedidos[0] and "Reservado" not in pedidos[0]
    assert "CLAUSULA-QUE-NO-SALE" in page(ana["c"], f"/marco/{reservado}")  # sigue para leer


def test_marking_no_send_applies_from_then_on(people, monkeypatch):
    ana, _, _ = people
    sid = new_case(ana, RELATO)
    did = cargar(ana)
    activar_caso(ana, sid, did)
    post(ana["c"], f"/marco/{did}/ajustes", visibilidad="institucion", no_enviar="1")
    pedidos = []
    modelo(monkeypatch, pedidos)
    pedir_caso(ana, sid)
    assert pedidos == []


def test_only_chosen_texts_are_sent_and_nothing_without_confirming(people, monkeypatch):
    ana, _, _ = people
    sid = new_case(ana, RELATO + " El presupuesto alcanza hasta septiembre.")
    activar_caso(ana, sid, cargar(ana))
    pedidos = []
    modelo(monkeypatch, pedidos)
    post(ana["c"], f"/s/{sid}/marco/proponer", enviar=claves(ana, sid))  # sin confirmar
    pedir_caso(ana, sid, enviar=[])
    assert pedidos == []
    uno = [k for k, t in mx.vista(ana["id"], sid)["textos"].items() if "presupuesto" in t["texto"]]
    pedir_caso(ana, sid, enviar=uno)
    assert "presupuesto alcanza" in pedidos[0] and "mitad de año" not in pedidos[0]


def test_what_comes_from_a_document_carries_its_reference_or_does_not_enter(people, monkeypatch):
    ana, _, _ = people
    sid = new_case(ana, RELATO)
    activar_caso(ana, sid, cargar(ana))
    modelo(monkeypatch, [], datos=[("acreditación vigente", ART4),
                                   ("acreditación vigente", "El plan puede cambiarse cuando la coordinación quiera."),
                                   ("acreditación vigente", ART3)])  # cita de otra sección
    monkeypatch.setenv("OPENAI_MODEL", "modelo-de-prueba")
    pedir_caso(ana, sid, proveedor="openai")
    h, = mx.vista(ana["id"], sid)["hallazgos"]
    assert h["tipo"] == "dato" and h["cita"] == ART4 and h["parte"]["titulo"] == "Artículo 4"
    assert h["origen"] == "ia" and h["modelo"] == "modelo-de-prueba" and h["estado"] == "propuesta"
    pantalla = page(ana["c"], f"/s/{sid}/marco")
    assert "Reglamento ficticio v1, Artículo 4" in pantalla and "Propuesta de la IA" in pantalla
    assert all(filas("select 1 from marco_secciones where documento_id=%s and n=%s", r["documento_id"], r["seccion"])
               for r in filas("select documento_id, seccion from marco_hallazgos where caso_id=%s", sid))


def test_possible_tension_is_shown_and_reviewed_without_a_ruling(people, monkeypatch):
    ana, _, _ = people
    sid = new_case(ana, RELATO)
    did = cargar(ana)
    activar_caso(ana, sid, did)
    modelo(monkeypatch, [], tensiones=[("plan de estudios", "acreditación vigente")])
    pedir_caso(ana, sid)
    h, = mx.vista(ana["id"], sid)["hallazgos"]
    pantalla = page(ana["c"], f"/s/{sid}/marco")
    for esperado in ("Posible tensión con Reglamento ficticio v1, Artículo 4", "Esto es correcto según lo que sé",
                     "Esto es incorrecto", "Todavía no lo sé", "no es un error ni un dictamen"):
        assert esperado in pantalla, esperado
    post(ana["c"], f"/s/{sid}/marco/{h['id']}/revisar", veredicto="incorrecto", nota="Habla de otro plan.")
    assert mx.vista(ana["id"], sid)["hallazgos"][0]["estado"] == "rechazada"
    post(ana["c"], f"/s/{sid}/marco/{h['id']}/borrar")
    pedir_caso(ana, sid)
    assert mx.vista(ana["id"], sid)["hallazgos"] == []  # no vuelve limpia


def test_manual_notes_work_without_any_model_and_can_be_redone(people, monkeypatch):
    ana, _, _ = people
    sid = new_case(ana, RELATO)
    did = cargar(ana, no_enviar="1")
    activar_caso(ana, sid, did)
    pedidos = []
    modelo(monkeypatch, pedidos)
    url = f"/s/{sid}/marco/anotar"
    post(ana["c"], url, tipo="dato", seccion=f"{did}:3", cita="una frase que no está en el documento")
    post(ana["c"], url, tipo="dato", seccion=f"{did}:3", cita=ART4)
    h, = mx.vista(ana["id"], sid)["hallazgos"]
    assert h["origen"] == "persona" and h["estado"] == "cuenta" and pedidos == []
    post(ana["c"], f"/s/{sid}/marco/{h['id']}/borrar")
    post(ana["c"], url, tipo="dato", seccion=f"{did}:3", cita=ART4)
    assert [x["id"] for x in mx.vista(ana["id"], sid)["hallazgos"]] == [h["id"]]


def test_deactivating_and_deleting_the_document_removes_what_came_from_it(people, monkeypatch):
    ana, _, _ = people
    sid = new_case(ana, RELATO)
    did = cargar(ana)
    activar_caso(ana, sid, did)
    modelo(monkeypatch, [], datos=[("acreditación vigente", ART4)])
    pedir_caso(ana, sid)
    post(ana["c"], f"/s/{sid}/marco/desactivar", documento=did)
    assert mx.vista(ana["id"], sid)["hallazgos"] == []
    activar_caso(ana, sid, did)
    assert len(mx.vista(ana["id"], sid)["hallazgos"]) == 1
    r = post(ana["c"], f"/marco/{did}/borrar", confirmar="BORRAR")
    assert r.status_code == 302 and filas("select 1 from marco_hallazgos where documento_id=%s", did) == []
    assert "no se borra" in page(ana["c"], "/marco")
    acciones = [r["accion"] for r in filas("select accion from marco_registro where documento_id=%s order by id", did)]
    for esperado in ("cargó", "activó", "envió", "desactivó", "borró el documento"):
        assert any(esperado in a for a in acciones), esperado


# --- equipo ------------------------------------------------------------------------------------

def equipo(people, did=None):
    ana, beto, caro = people
    eid = new_team(ana, beto, caro)
    for p in people:
        frame(p, eid, "ENCUADRE-SECRETO de " + p["id"])
    share(ana, eid, "Quiero modificar el plan de estudios este año.")
    share(beto, eid, "RESERVADO sobre el plan de estudios y el gremio.", visibility="coordinacion")
    post(ana["c"], f"/equipos/{eid}/marco/funcion", accion="encender", confirmo="1")
    if did:
        post(ana["c"], f"/equipos/{eid}/marco/activar", documento=did)
    return eid


def sumar(persona, eid):
    post(persona["c"], f"/equipos/{eid}/marco/participar", accion="entrar", confirmo="1")


def test_team_is_off_by_default_and_only_coordination_decides(people):
    ana, beto, _ = people
    eid = new_team(ana, beto)
    did = cargar(ana)
    post(ana["c"], f"/equipos/{eid}/marco/activar", documento=did)
    post(beto["c"], f"/equipos/{eid}/marco/funcion", accion="encender", confirmo="1")
    v = mx.vista(beto["id"], equipo=eid)
    assert v["encendida"] is False and v["documentos"] == []
    post(ana["c"], f"/equipos/{eid}/marco/funcion", accion="encender", confirmo="1")
    post(beto["c"], f"/equipos/{eid}/marco/activar", documento=did)
    assert mx.vista(beto["id"], equipo=eid)["documentos"] == []
    post(ana["c"], f"/equipos/{eid}/marco/activar", documento=did)
    assert len(mx.vista(beto["id"], equipo=eid)["documentos"]) == 1
    post(ana["c"], f"/equipos/{eid}/marco/funcion", accion="apagar")
    registro = " | ".join(r["detalle"] for r in teams.view_state(eid, ana["id"])["log"])
    assert "encendió la revisión" in registro and "activó el documento" in registro and "apagó la revisión" in registro


def test_team_sends_only_what_each_person_added_and_keeps_restrictions(people, monkeypatch):
    ana, beto, caro = people
    did = cargar(ana)
    eid = equipo(people, did)
    pedidos = []
    modelo(monkeypatch, pedidos, tensiones=[("Quiero modificar", "acreditación vigente"),
                                            ("RESERVADO", "acreditación vigente")])
    url = f"/equipos/{eid}/marco/proponer"
    post(ana["c"], url, confirmo="1")
    assert pedidos == []  # nadie sumó lo suyo
    sumar(ana, eid)
    post(ana["c"], url, confirmo="1")
    assert "Quiero modificar" in pedidos[-1] and "RESERVADO" not in pedidos[-1] and "ENCUADRE-SECRETO" not in pedidos[-1]
    sumar(beto, eid)
    post(ana["c"], url, confirmo="1")
    # lo restringido no se envía: una cita elegida a partir de eso lo delataría ante el resto
    assert "RESERVADO" not in pedidos[-1] and ana["name"] not in pedidos[-1]
    assert post(beto["c"], url, confirmo="1").status_code == 302 and len(pedidos) == 2  # no coordina
    # anotado a mano por la coordinación, lo restringido lo ven solo ella y su autor
    restringido = "ap:" + item_id(beto["id"], eid, "RESERVADO sobre el plan de estudios y el gremio.")
    post(ana["c"], f"/equipos/{eid}/marco/anotar", tipo="tension", seccion=f"{did}:3", item=restringido)
    assert len(mx.vista(ana["id"], equipo=eid)["hallazgos"]) == 2
    assert len(mx.vista(caro["id"], equipo=eid)["hallazgos"]) == 1
    assert "RESERVADO" not in page(caro["c"], f"/equipos/{eid}/marco")
    post(beto["c"], f"/equipos/{eid}/aportes/{restringido[3:]}/visibilidad", visibilidad="retirado")
    assert filas("select 1 from marco_hallazgos where equipo_id=%s and item_clave=%s", eid, restringido) == []


def test_confirmed_datum_enters_the_common_base_with_its_reference(people, monkeypatch):
    ana, beto, _ = people
    did = cargar(ana)
    eid = equipo(people, did)
    sumar(ana, eid)
    modelo(monkeypatch, [], datos=[("acreditación vigente", ART4)])
    post(ana["c"], f"/equipos/{eid}/marco/proponer", confirmo="1")
    h, = mx.vista(ana["id"], equipo=eid)["hallazgos"]
    post(ana["c"], f"/equipos/{eid}/marco/{h['id']}/sumar")
    assert not filas("select 1 from equipo_aportes where equipo_id=%s and texto=%s", eid, ART4)  # sin revisar no entra
    post(beto["c"], f"/equipos/{eid}/marco/{h['id']}/revisar", veredicto="correcto")
    post(ana["c"], f"/equipos/{eid}/marco/{h['id']}/sumar")
    fila, = filas("select categoria, fuente from equipo_aportes where equipo_id=%s and texto=%s", eid, ART4)
    assert fila["categoria"] == "dato_documentado" and fila["fuente"] == "Reglamento ficticio (versión 1), Artículo 4"


def test_removing_a_person_removes_their_tensions(people, monkeypatch):
    ana, beto, _ = people
    did = cargar(ana)
    eid = equipo(people, did)
    share(beto, eid, "Pido adelantar el cambio del plan de estudios.")
    sumar(beto, eid)
    modelo(monkeypatch, [], tensiones=[("adelantar", "acreditación vigente")])
    post(ana["c"], f"/equipos/{eid}/marco/proponer", confirmo="1")
    assert filas("select 1 from marco_hallazgos where equipo_id=%s", eid)
    post(ana["c"], f"/equipos/{eid}/miembros/{beto['id']}/quitar")
    assert not filas("select 1 from marco_hallazgos where equipo_id=%s", eid)


def test_marco_answer_survives_the_real_model_pipeline(people, monkeypatch):
    class Cliente:
        def __init__(self, **kwargs):
            self.responses = self

        def create(self, **kwargs):
            return type("R", (), {"output_text": json.dumps({"datos": [{"s": "D1.3", "cita": ART4}], "tensiones": []})})()

    ana, _, _ = people
    sid = new_case(ana, RELATO)
    activar_caso(ana, sid, cargar(ana))
    monkeypatch.setattr(app, "OpenAI", Cliente)
    monkeypatch.setenv("OPENAI_API_KEY", "clave-falsa")
    pedir_caso(ana, sid, proveedor="openai")
    assert [h["cita"] for h in mx.vista(ana["id"], sid)["hallazgos"]] == [ART4]
    monkeypatch.setenv("AI_DAILY_CALL_LIMIT", "1")
    assert pedir_caso(ana, sid).status_code == 429


# --- hallazgos de la revisión independiente ---------------------------------------------------

def _pdf(objetos):
    salida, posiciones = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objetos) + 1, x)
    return bytes(salida)


def _pagina(contenido, fuente=b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", extra=()):
    cuerpo = b"<< /Length %d >>\nstream\n" % len(contenido) + contenido + b"\nendstream"
    return _pdf([b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                 b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 5 0 R >> >> "
                 b"/Contents 4 0 R >>", cuerpo, fuente, *extra])


def test_a_pdf_is_read_and_cannot_load_code_from_a_path_it_chooses(tmp_path):
    assert "hola" in marco_texto.extraer("a.pdf", _pagina(b"BT /F1 12 Tf 10 700 Td (hola mundo) Tj ET"))
    import gzip
    import os
    import pickle
    marca = tmp_path / "ejecutado"

    class Trampa:
        def __reduce__(self):
            return (os.mkdir, (str(marca),))

    with gzip.open(tmp_path / "cmap.pickle.gz", "wb") as f:
        f.write(pickle.dumps(Trampa()))
    nombre = str(tmp_path / "cmap").replace("/", "#2F").encode()
    fuente = b"<< /Type /Font /Subtype /Type0 /BaseFont /X /Encoding /" + nombre + b" /DescendantFonts [6 0 R] >>"
    cid = (b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /X /CIDSystemInfo << /Registry (Adobe) "
           b"/Ordering (Identity) /Supplement 0 >> >>")
    try:
        marco_texto.extraer("a.pdf", _pagina(b"BT /F1 12 Tf 10 700 Td (hola) Tj ET", fuente, (cid,)))
    except ValueError:
        pass
    assert not marca.exists()


def test_an_oversized_file_is_refused_without_hurting_the_app():
    import zipfile
    from docx import Document
    base, salida = io.BytesIO(), io.BytesIO()
    Document().save(base)
    with zipfile.ZipFile(base) as origen, zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre in origen.namelist():
            datos = origen.read(nombre)
            if nombre == "word/document.xml":
                datos = datos.replace(b"<w:body>", b"<w:body>" + b"<w:p><w:r><w:t>a</w:t></w:r></w:p>" * 1_500_000)
            z.writestr(nombre, datos)
    with pytest.raises(ValueError):
        marco_texto.extraer("a.docx", salida.getvalue())


def test_a_quote_cannot_cut_a_sentence_to_change_its_meaning():
    seccion = ART4 + " Esta regla admite una excepción fundada.\nAclaración sin punto"
    assert marco_texto.cita_valida(ART4, seccion) == ART4
    assert marco_texto.cita_valida("plan de estudios puede modificarse durante el período de acreditación vigente.", seccion) is None
    assert marco_texto.cita_valida("Ningún plan de estudios puede modificarse", seccion) is None


def test_no_send_covers_every_version_and_the_common_base(people, monkeypatch):
    ana, beto, _ = people
    primero = cargar(ana)
    segundo = cargar(ana, texto=REGLAMENTO + "\nArtículo 5\nSe agrega un anexo.", reemplaza=primero, no_enviar="1")
    docs = {d["id"]: d for d in mx.biblioteca(ana["id"])}
    assert docs[primero]["no_enviar"] and docs[segundo]["no_enviar"]
    eid = equipo(people, primero)
    sumar(ana, eid)
    pedidos = []
    modelo(monkeypatch, pedidos)
    post(ana["c"], f"/equipos/{eid}/marco/proponer", confirmo="1")
    assert pedidos == []
    post(ana["c"], f"/equipos/{eid}/marco/anotar", tipo="dato", seccion=f"{primero}:3", cita=ART4)
    h, = mx.vista(ana["id"], equipo=eid)["hallazgos"]
    post(ana["c"], f"/equipos/{eid}/marco/{h['id']}/sumar")
    assert not filas("select 1 from equipo_aportes where equipo_id=%s and texto=%s", eid, ART4)


def test_a_quote_already_shared_stops_being_sent_when_the_document_is_marked(people, monkeypatch):
    ana, beto, _ = people
    did = cargar(ana)
    eid = equipo(people, did)
    sumar(ana, eid)
    post(ana["c"], f"/equipos/{eid}/marco/anotar", tipo="dato", seccion=f"{did}:3", cita=ART4)
    h, = mx.vista(ana["id"], equipo=eid)["hallazgos"]
    post(ana["c"], f"/equipos/{eid}/marco/{h['id']}/sumar")
    assert filas("select 1 from equipo_aportes where equipo_id=%s and texto=%s", eid, ART4)
    r = post(ana["c"], f"/marco/{did}/ajustes", visibilidad="institucion", no_enviar="1")
    assert "1 cita(s)" in page(ana["c"], r.headers["Location"])
    otro = cargar(ana, "Otro reglamento", texto="Artículo 1\nLas actas se archivan durante diez años completos.")
    post(ana["c"], f"/equipos/{eid}/marco/activar", documento=otro)
    pedidos = []
    modelo(monkeypatch, pedidos)
    post(ana["c"], f"/equipos/{eid}/marco/proponer", confirmo="1")
    assert len(pedidos) == 1 and ART4 not in pedidos[0]


def test_without_own_framing_nothing_of_others_is_shown(people):
    ana, beto, caro = people
    did = cargar(ana)
    eid = new_team(ana, beto)
    frame(ana, eid, "Encuadre de ana")
    share(ana, eid, "APORTE-DE-ANA sobre el plan de estudios vigente.")
    post(ana["c"], f"/equipos/{eid}/marco/funcion", accion="encender", confirmo="1")
    post(ana["c"], f"/equipos/{eid}/marco/activar", documento=did)
    aporte = "ap:" + item_id(ana["id"], eid, "APORTE-DE-ANA sobre el plan de estudios vigente.")
    post(ana["c"], f"/equipos/{eid}/marco/anotar", tipo="tension", seccion=f"{did}:3", item=aporte)
    assert "APORTE-DE-ANA" not in page(beto["c"], f"/equipos/{eid}/marco")
    frame(beto, eid, "Encuadre de beto")
    assert "APORTE-DE-ANA" in page(beto["c"], f"/equipos/{eid}/marco")


def test_personal_data_in_documents_is_masked_before_sending(people, monkeypatch):
    ana, _, _ = people
    sid = new_case(ana, RELATO)
    activar_caso(ana, sid, cargar(ana, texto="Artículo 1\nLas consultas se envían a mesa@ficticia.example en horario hábil."))
    pedidos = []
    modelo(monkeypatch, pedidos)
    pedir_caso(ana, sid)
    assert "ficticia.example" not in pedidos[0] and "[EMAIL-1]" in pedidos[0]


def test_deleting_a_new_version_brings_back_the_previous_one(people):
    ana, _, _ = people
    primero = cargar(ana)
    segundo = cargar(ana, texto="Artículo 1\nVersión nueva del texto.", reemplaza=primero)
    post(ana["c"], f"/marco/{segundo}/borrar", confirmar="BORRAR")
    doc, = [d for d in mx.biblioteca(ana["id"]) if d["id"] == primero]
    assert doc["reemplazado"] is False


def test_no_text_comes_preselected_to_be_sent(people):
    ana, _, _ = people
    sid = new_case(ana, RELATO)
    activar_caso(ana, sid, cargar(ana))
    pantalla = page(ana["c"], f"/s/{sid}/marco")
    assert 'name="enviar"' in pantalla and not re.search(r'name="enviar"[^>]*checked', pantalla)
