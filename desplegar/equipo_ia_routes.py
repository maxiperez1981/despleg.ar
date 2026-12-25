"""Rutas de las funciones de IA del equipo."""
from functools import wraps

from flask import flash, redirect, render_template, request, url_for

from . import vinculos as vx
from .conexiones_routes import REVISIONES


def register_team_ai_routes(app, login_required, viewer, pg_enabled, llamar_ia, proveedores, modelo_de):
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

    def hacer(action, back, ok=None):
        try:
            resultado = action()
            mensaje = ok(resultado) if callable(ok) else ok
            if mensaje:
                flash(mensaje, "ok")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(back)

    def pagina(eid):
        return url_for("vinculos_equipo", eid=eid)

    @app.get("/equipos/<eid>/vinculos")
    @con_base
    def vinculos_equipo(eid):
        return render_template("vinculos.html", v=vx.vista(yo(), eid), tipos=vx.TIPOS, revisiones=REVISIONES,
                               proveedores=proveedores(), yo=yo())

    @app.post("/equipos/<eid>/vinculos/funcion")
    @con_base
    def vinculos_funcion(eid):
        encender = form("accion") == "encender"
        if encender and not form("confirmo"):
            flash("Para encender, marcá que viste quién va a ver las propuestas y qué se envía.", "error")
            return redirect(pagina(eid))
        return hacer(lambda: vx.habilitar(yo(), eid, encender), pagina(eid),
                     "Encendido para el equipo. Cada persona decide si participa." if encender else
                     "Apagado. Lo que otra persona ya haya descargado o copiado no se borra.")

    @app.post("/equipos/<eid>/vinculos/participar")
    @con_base
    def vinculos_participar(eid):
        entra = form("accion") == "entrar"
        if entra and not form("confirmo"):
            flash("Para participar, marcá que viste quién lo va a ver y qué se envía.", "error")
            return redirect(pagina(eid))
        return hacer(lambda: vx.participar(yo(), eid, entra), pagina(eid),
                     "Tus aportes y lectura participan." if entra else
                     "Dejaste de participar y se borraron las propuestas que usaban lo tuyo. Lo que otra persona ya "
                     "haya copiado no se borra.")

    @app.post("/equipos/<eid>/vinculos/proponer")
    @con_base
    def vinculos_proponer(eid):
        disponibles = proveedores()
        proveedor = form("proveedor") if form("proveedor") in disponibles else disponibles[0]

        def mensaje(resultado):
            nuevas, omitidos = resultado
            texto = f"La IA propuso {nuevas} vínculo(s) nuevos. No cuentan hasta que alguien los revise." if nuevas \
                else "La IA no propuso vínculos nuevos."
            return texto + (f" Por tamaño quedaron {omitidos} textos sin enviar." if omitidos else "")

        return hacer(lambda: vx.proponer(yo(), eid, llamar_ia, proveedor, modelo_de(proveedor)), pagina(eid), mensaje)

    @app.post("/equipos/<eid>/vinculos/<vid>/revisar")
    @con_base
    def vinculos_revisar(eid, vid):
        return hacer(lambda: vx.revisar(yo(), eid, vid, form("veredicto"), form("nota")), pagina(eid) + "#" + vid,
                     "Revisión guardada.")

    @app.post("/equipos/<eid>/vinculos/<vid>/borrar")
    @con_base
    def vinculos_borrar(eid, vid):
        return hacer(lambda: vx.borrar(yo(), eid, vid), pagina(eid),
                     "Propuesta borrada. Lo que otra persona ya haya copiado no se borra.")
