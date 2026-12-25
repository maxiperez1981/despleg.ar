"""Rutas del marco institucional. Las de una situación usan <sid>, así las protege guard_access."""
from functools import wraps

from flask import flash, redirect, render_template, request, url_for

from . import marco as mx
from . import marco_texto
from .conexiones_elementos import ETIQUETAS
from .conexiones_routes import REVISIONES


def register_framework_document_routes(app, login_required, viewer, pg_enabled, llamar_ia, proveedores, modelo_de):
    def con_base(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not pg_enabled():
                return "El marco institucional necesita la base de datos.", 503
            return fn(*args, **kwargs)
        return login_required(wrapper)

    def form(name):
        return request.form.get(name, "")

    def yo():
        return viewer()["id"]

    def hacer(action, back, ok=None):
        try:
            resultado = action()
            mensaje = ok(resultado) if callable(ok) else ok
            if mensaje:
                flash(mensaje, "ok")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(back)

    def contenido():
        archivo = request.files.get("archivo")
        if archivo and archivo.filename:
            return marco_texto.extraer(archivo.filename, archivo.stream.read(marco_texto.MAX_BYTES + 1))
        texto = form("texto")
        if not texto.strip():
            raise ValueError("Elegí un archivo o pegá el texto.")
        return texto

    # --- biblioteca ----------------------------------------------------------------------
    @app.get("/marco")
    @con_base
    def marco_biblioteca():
        return render_template("marco.html", documentos=mx.biblioteca(yo()), visibilidad=mx.VISIBILIDAD, yo=yo())

    @app.post("/marco")
    @con_base
    def marco_cargar():
        reemplaza = form("reemplaza") or None

        def guardar():
            return mx.cargar(yo(), form("nombre"), form("vigencia"), form("visibilidad"), bool(form("no_enviar")),
                             contenido(), reemplaza)

        try:
            did = guardar()
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("marco_documento", did=reemplaza) if reemplaza else url_for("marco_biblioteca"))
        flash("Documento cargado. No entra en ningún caso hasta que alguien lo active.", "ok")
        return redirect(url_for("marco_documento", did=did))

    @app.get("/marco/<did>")
    @con_base
    def marco_documento(did):
        return render_template("marco_doc.html", d=mx.ver(yo(), did), visibilidad=mx.VISIBILIDAD, yo=yo())

    @app.post("/marco/<did>/ajustes")
    @con_base
    def marco_ajustes(did):
        def mensaje(citas):
            return "Guardado." + (f" Ya hay {citas} cita(s) de este documento en alguna base común: no se enviarán en "
                                  "nuevos pedidos, pero quedan visibles para el equipo hasta que su autor las retire." if citas else "")

        return hacer(lambda: mx.ajustar(yo(), did, form("visibilidad"), bool(form("no_enviar"))),
                     url_for("marco_documento", did=did), mensaje)

    @app.post("/marco/<did>/borrar")
    @con_base
    def marco_borrar(did):
        if form("confirmar").strip().upper() != "BORRAR":
            flash("Para borrar el documento escribí BORRAR.", "error")
            return redirect(url_for("marco_documento", did=did))
        return hacer(lambda: mx.borrar_documento(yo(), did), url_for("marco_biblioteca"),
                     "Documento borrado. Lo que otra persona ya haya descargado o copiado no se borra.")

    # --- uso en una situación o en un equipo -----------------------------------------------
    def destino(sid, eid, ancla=""):
        return (url_for("marco_caso", sid=sid) if sid else url_for("marco_equipo", eid=eid)) + ancla

    def pagina(sid=None, eid=None):
        return render_template("marco_uso.html", v=mx.vista(yo(), sid, eid), revisiones=REVISIONES,
                               etiquetas=ETIQUETAS, proveedores=proveedores(), yo=yo())

    def activar(sid=None, eid=None):
        return hacer(lambda: mx.activar(yo(), form("documento"), sid, eid), destino(sid, eid), "Documento activado.")

    def desactivar(sid=None, eid=None):
        return hacer(lambda: mx.desactivar(yo(), form("documento"), sid, eid), destino(sid, eid),
                     "Documento desactivado. Lo que otra persona ya haya descargado o copiado no se borra.")

    def anotar(sid=None, eid=None):
        return hacer(lambda: mx.anotar_a_mano(yo(), form("tipo"), form("seccion"), sid, eid, form("item"), form("cita")),
                     destino(sid, eid), "Anotado.")

    def proponer(sid=None, eid=None):
        disponibles = proveedores()
        proveedor = form("proveedor") if form("proveedor") in disponibles else disponibles[0]
        if not form("confirmo"):
            flash("Para pedirlo, marcá que sabés qué se envía a un proveedor externo.", "error")
            return redirect(destino(sid, eid))

        def mensaje(resultado):
            nuevos, sin_secciones, sin_textos = resultado
            texto = f"La IA propuso {nuevos} punto(s) nuevos. No cuentan hasta que alguien los revise." if nuevos \
                else "La IA no propuso nada nuevo que se pudiera comprobar contra el documento."
            if sin_secciones or sin_textos:
                texto += f" Por tamaño quedaron sin enviar {sin_secciones} sección(es) y {sin_textos} texto(s)."
            return texto

        return hacer(lambda: mx.proponer(yo(), llamar_ia, proveedor, modelo_de(proveedor), sid, eid,
                                         request.form.getlist("enviar")), destino(sid, eid), mensaje)

    def revisar(hid, sid=None, eid=None):
        return hacer(lambda: mx.revisar(yo(), hid, form("veredicto"), form("nota"), sid, eid),
                     destino(sid, eid, "#" + hid), "Revisión guardada.")

    def borrar(hid, sid=None, eid=None):
        return hacer(lambda: mx.borrar_hallazgo(yo(), hid, sid, eid), destino(sid, eid), "Borrado.")

    app.add_url_rule("/s/<sid>/marco", "marco_caso", con_base(lambda sid: pagina(sid=sid)))
    app.add_url_rule("/equipos/<eid>/marco", "marco_equipo", con_base(lambda eid: pagina(eid=eid)))
    for nombre, accion in (("activar", activar), ("desactivar", desactivar), ("anotar", anotar), ("proponer", proponer)):
        # Los nombres marco_caso_proponer y marco_equipo_proponer figuran en ai_limits.AI_ENDPOINTS.
        app.add_url_rule(f"/s/<sid>/marco/{nombre}", f"marco_caso_{nombre}",
                         con_base(lambda sid, accion=accion: accion(sid=sid)), methods=["POST"])
        app.add_url_rule(f"/equipos/<eid>/marco/{nombre}", f"marco_equipo_{nombre}",
                         con_base(lambda eid, accion=accion: accion(eid=eid)), methods=["POST"])
    for nombre, accion in (("revisar", revisar), ("borrar", borrar)):
        app.add_url_rule(f"/s/<sid>/marco/<hid>/{nombre}", f"marco_caso_{nombre}",
                         con_base(lambda sid, hid, accion=accion: accion(hid, sid=sid)), methods=["POST"])
        app.add_url_rule(f"/equipos/<eid>/marco/<hid>/{nombre}", f"marco_equipo_{nombre}",
                         con_base(lambda eid, hid, accion=accion: accion(hid, eid=eid)), methods=["POST"])

    @app.post("/equipos/<eid>/marco/funcion")
    @con_base
    def marco_funcion(eid):
        encender = form("accion") == "encender"
        if encender and not form("confirmo"):
            flash("Para encender, marcá que viste quién lo va a ver y qué se envía.", "error")
            return redirect(destino(None, eid))
        return hacer(lambda: mx.habilitar(yo(), eid, encender), destino(None, eid),
                     "Encendido para el equipo." if encender else
                     "Apagado. Lo que otra persona ya haya descargado o copiado no se borra.")

    @app.post("/equipos/<eid>/marco/participar")
    @con_base
    def marco_participar(eid):
        entra = form("accion") == "entrar"
        if entra and not form("confirmo"):
            flash("Para participar, marcá que viste qué se envía.", "error")
            return redirect(destino(None, eid))
        return hacer(lambda: mx.participar(yo(), eid, entra), destino(None, eid),
                     "Tus aportes y lectura entran en la revisión." if entra else "Dejaste de participar.")

    @app.post("/equipos/<eid>/marco/<hid>/sumar")
    @con_base
    def marco_sumar(eid, hid):
        return hacer(lambda: mx.sumar_a_base(yo(), eid, hid), url_for("team_view", eid=eid) + "#base",
                     "Sumado a la base común como dato documentado.")
