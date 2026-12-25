"""Rutas de las conexiones entre casos. Las de una situación usan <sid>, así las protege guard_access."""
from functools import wraps

from flask import abort, flash, redirect, render_template, request, url_for

from . import conexiones as cx
from . import conexiones_elementos as ce

REVISIONES = {"correcto": "Esto es correcto según lo que sé", "incorrecto": "Esto es incorrecto",
              "no_se": "Todavía no lo sé"}


def register_connection_routes(app, login_required, viewer, pg_enabled, llamar_ia, proveedores, modelo_de):
    def con_base(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not pg_enabled():
                return "Las conexiones entre casos necesitan la base de datos.", 503
            return fn(*args, **kwargs)
        return login_required(wrapper)

    def form(name):
        return request.form.get(name, "")

    def hacer(action, back, ok=None):
        try:
            resultado = action()
            mensaje = ok(resultado) if callable(ok) else ok
            if mensaje:
                flash(mensaje, "ok")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(back)

    def yo():
        return viewer()["id"]

    def volver(eid):
        return url_for("conexiones_equipo", eid=eid) if eid else url_for("conexiones_mias")

    # --- una situación -----------------------------------------------------------------
    def volver_caso(sid, ancla=""):
        return url_for("conexiones_caso", sid=sid) + ancla

    @app.get("/s/<sid>/conexiones")
    @con_base
    def conexiones_caso(sid):
        return render_template("conexiones_caso.html", c=cx.vista_caso(yo(), sid), clases=ce.CLASES,
                               etiquetas=ce.ETIQUETAS)

    @app.post("/s/<sid>/conexiones/activar")
    @con_base
    def conexiones_activar(sid):
        if not form("confirmo"):
            flash("Para activar, marcá que viste quién va a ver las conexiones.", "error")
            return redirect(volver_caso(sid))
        return hacer(lambda: cx.activar(yo(), sid), volver_caso(sid), "Conexiones activadas para esta situación.")

    @app.post("/s/<sid>/conexiones/desactivar")
    @con_base
    def conexiones_desactivar(sid):
        return hacer(lambda: cx.desactivar(yo(), sid), volver_caso(sid),
                     "Conexiones desactivadas. Lo que otra persona ya haya descargado o copiado no se borra.")

    @app.post("/s/<sid>/conexiones/elementos")
    @con_base
    def conexiones_elementos(sid):
        mostrados = set(request.form.getlist("mostrado"))
        clases = {k: form("clase:" + k) for k in mostrados}
        fuentes = {k: form("fuente:" + k) for k in mostrados}
        return hacer(lambda: cx.guardar_elementos(yo(), sid, set(request.form.getlist("incluir")), clases, fuentes, mostrados),
                     volver_caso(sid, "#elementos"), "Guardado.")

    @app.post("/s/<sid>/conexiones/excluir-relato")
    @con_base
    def conexiones_excluir_relato(sid):
        return hacer(lambda: cx.excluir_relato(yo(), sid), volver_caso(sid, "#elementos"),
                     "El relato y los cambios quedaron fuera de las conexiones.")

    @app.post("/s/<sid>/conexiones/afirmaciones")
    @con_base
    def conexiones_afirmacion(sid):
        return hacer(lambda: cx.agregar_afirmacion(yo(), sid, form("texto"), form("clase"), form("fuente")),
                     volver_caso(sid, "#elementos"), "Afirmación agregada.")

    @app.post("/s/<sid>/conexiones/afirmaciones/<aid>/borrar")
    @con_base
    def conexiones_afirmacion_borrar(sid, aid):
        return hacer(lambda: cx.borrar_afirmacion(yo(), sid, aid), volver_caso(sid, "#elementos"), "Afirmación borrada.")

    @app.post("/s/<sid>/conexiones/compartir")
    @con_base
    def conexiones_compartir(sid):
        vistos = dict(v.split("|", 1) for v in request.form.getlist("visto") if "|" in v)
        return hacer(lambda: cx.compartir(yo(), sid, form("equipo"), form("visibilidad"), form("nombre"),
                                          bool(form("confirmo")), vistos, form("visibilidad_vista")),
                     volver_caso(sid, "#equipos"), "Lo marcado quedó compartido con las conexiones del equipo.")

    @app.post("/s/<sid>/conexiones/dejar")
    @con_base
    def conexiones_dejar(sid):
        return hacer(lambda: cx.dejar_de_compartir(yo(), sid, form("equipo")), volver_caso(sid, "#equipos"),
                     "Dejaste de compartirla. Lo que otra persona ya haya descargado o copiado no se borra.")

    # --- mis situaciones y equipos ----------------------------------------------------------
    def pagina(eid):
        return render_template("conexiones.html", v=cx.vista(yo(), eid), tipos=ce.TIPOS, etiquetas=ce.ETIQUETAS,
                               revisiones=REVISIONES, proveedores=proveedores(), yo=yo())

    @app.get("/conexiones")
    @con_base
    def conexiones_mias():
        return pagina(None)

    @app.get("/equipos/<eid>/conexiones")
    @con_base
    def conexiones_equipo(eid):
        return pagina(eid)

    def crear(eid):
        return hacer(lambda: cx.crear(yo(), eid, form("a"), form("b"), form("tipo")), volver(eid), "Conexión creada.")

    def revisar(eid, xid):
        return hacer(lambda: cx.revisar(yo(), eid, xid, form("veredicto"), form("nota")), volver(eid) + "#x" + xid,
                     "Revisión guardada.")

    def borrar(eid, xid):
        return hacer(lambda: cx.borrar(yo(), eid, xid), volver(eid), "Conexión borrada.")

    def proponer(eid):
        disponibles = proveedores()
        proveedor = form("proveedor") if form("proveedor") in disponibles else disponibles[0]
        if not form("confirmo"):
            flash("Para pedir propuestas, marcá que sabés que los elementos se envían a un proveedor externo.", "error")
            return redirect(volver(eid))

        def mensaje(resultado):
            nuevas, omitidos = resultado
            texto = f"La IA propuso {nuevas} conexión(es) nuevas. No cuentan hasta que las revises." if nuevas \
                else "La IA no propuso conexiones nuevas."
            return texto + (f" Por tamaño quedaron {omitidos} elementos sin enviar." if omitidos else "")

        return hacer(lambda: cx.proponer(yo(), eid, llamar_ia, proveedor, modelo_de(proveedor)), volver(eid), mensaje)

    # Los nombres de las rutas de propuestas figuran en ai_limits.AI_ENDPOINTS.
    app.add_url_rule("/conexiones", "conexiones_crear", con_base(lambda: crear(None)), methods=["POST"])
    app.add_url_rule("/conexiones/proponer", "conexiones_proponer", con_base(lambda: proponer(None)), methods=["POST"])
    app.add_url_rule("/conexiones/<xid>/revisar", "conexiones_revisar", con_base(lambda xid: revisar(None, xid)), methods=["POST"])
    app.add_url_rule("/conexiones/<xid>/borrar", "conexiones_borrar", con_base(lambda xid: borrar(None, xid)), methods=["POST"])
    app.add_url_rule("/equipos/<eid>/conexiones", "conexiones_equipo_crear", con_base(lambda eid: crear(eid)), methods=["POST"])
    app.add_url_rule("/equipos/<eid>/conexiones/proponer", "conexiones_equipo_proponer", con_base(lambda eid: proponer(eid)), methods=["POST"])
    app.add_url_rule("/equipos/<eid>/conexiones/<xid>/revisar", "conexiones_equipo_revisar", con_base(lambda eid, xid: revisar(eid, xid)), methods=["POST"])
    app.add_url_rule("/equipos/<eid>/conexiones/<xid>/borrar", "conexiones_equipo_borrar", con_base(lambda eid, xid: borrar(eid, xid)), methods=["POST"])

    @app.post("/equipos/<eid>/conexiones/restringir/<cid>")
    @con_base
    def conexiones_equipo_restringir(eid, cid):
        return hacer(lambda: cx.restringir(yo(), cid, eid), volver(eid), "Quedó visible solo para la coordinación.")
