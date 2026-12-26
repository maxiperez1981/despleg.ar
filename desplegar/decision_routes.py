"""Rutas de la decisión del equipo y su reconstrucción."""
from functools import wraps

from flask import flash, redirect, render_template, request, url_for

from . import decision as dx


def register_decision_routes(app, login_required, viewer, pg_enabled):
    def con_base(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not pg_enabled():
                return "Esta función necesita la base de datos.", 503
            return fn(*args, **kwargs)
        return login_required(wrapper)

    def form(name):
        return request.form.get(name, "")

    def yo():
        return viewer()["id"]

    def pagina(eid):
        return url_for("decision_equipo", eid=eid)

    def hacer(eid, accion, ok):
        try:
            accion()
            flash(ok, "ok")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(pagina(eid))

    @app.get("/equipos/<eid>/decision")
    @con_base
    def decision_equipo(eid):
        return render_template("decision.html", d=dx.vista(yo(), eid), salidas=dx.SALIDAS, tipos_nota=dx.TIPOS_NOTA, yo=yo())

    @app.post("/equipos/<eid>/decision/funcion")
    @con_base
    def decision_funcion(eid):
        encender = form("accion") == "encender"
        return hacer(eid, lambda: dx.habilitar(yo(), eid, encender),
                     "Encendida para el equipo." if encender else "Apagada. Lo registrado se conserva y deja de verse.")

    @app.post("/equipos/<eid>/decision/registrar")
    @con_base
    def decision_registrar(eid):
        campos = [form(n) for n in ("salida", "que", "porque", "descartado", "abierto", "responsable", "volver_el")]
        return hacer(eid, lambda: dx.registrar(yo(), eid, *campos), "Quedó registrado.")

    @app.post("/equipos/<eid>/decision/nota")
    @con_base
    def decision_nota(eid):
        return hacer(eid, lambda: dx.anotar(yo(), eid, form("tipo"), form("texto")), "Nota guardada.")

    @app.post("/equipos/<eid>/decision/reconstruccion/abrir")
    @con_base
    def decision_abrir(eid):
        return hacer(eid, lambda: dx.abrir_reconstruccion(yo(), eid, bool(form("avisado"))),
                     "Reconstrucción abierta. La decisión queda oculta para quienes participan hasta que se cierre.")

    @app.post("/equipos/<eid>/decision/reconstruccion/entregar")
    @con_base
    def decision_entregar(eid):
        return hacer(eid, lambda: dx.entregar(yo(), eid, form("porque"), form("descartado"), form("desacuerdo")),
                     "Guardado.")

    @app.post("/equipos/<eid>/decision/reconstruccion/cerrar")
    @con_base
    def decision_cerrar(eid):
        return hacer(eid, lambda: dx.cerrar_reconstruccion(yo(), eid), "Reconstrucción cerrada.")
