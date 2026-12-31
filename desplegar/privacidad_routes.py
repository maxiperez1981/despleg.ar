"""Página de privacidad, descarga de datos propios y borrado de cuenta."""
import json
import os

from flask import Response, flash, redirect, render_template, request, session, url_for

from . import accounts, mis_datos

PROVEEDORES = {"openai": ("OpenAI", "Estados Unidos"), "gemini": ("Google (Gemini)", "sin región fija"),
               "claude": ("Anthropic", "Estados Unidos"), "local": ("un servidor de modelos propio", "")}


def register_privacy_routes(app, login_required, viewer, pg_enabled, path_for, configured_providers):

    @app.get("/privacidad")
    def privacy_page():
        return render_template("privacidad.html",
                               contacto=os.getenv("PRIVACY_CONTACT", "").strip(),
                               responsable=os.getenv("PRIVACY_RESPONSIBLE", "").strip(),
                               proveedores=[PROVEEDORES[p] for p in configured_providers() if p in PROVEEDORES],
                               borrada=request.args.get("cuenta") == "borrada")

    @app.get("/cuenta/mis-datos.json")
    @login_required
    def account_data():
        if not pg_enabled():
            return "La descarga necesita la base de datos.", 503
        body = json.dumps(mis_datos.exportar(viewer()["id"]), ensure_ascii=False, indent=2, default=str)
        return Response(body, mimetype="application/json; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=mis-datos-despleg.json",
                                 "Cache-Control": "no-store"})

    @app.post("/cuenta/borrar")
    @login_required
    def account_delete():
        if not pg_enabled():
            return "El borrado necesita la base de datos.", 503
        user = viewer()
        try:
            if request.form.get("confirmar", "").strip().upper() != "BORRAR":
                raise ValueError("Para borrar tu cuenta escribí BORRAR.")
            ip = request.headers.get("X-Real-IP", request.remote_addr)
            if accounts.login_blocked(ip, user["username"]):
                raise ValueError("Demasiados intentos. Esperá 15 minutos.")
            if not accounts.authenticate(user["username"], request.form.get("actual", "")):
                accounts.login_failed(ip, user["username"])
                raise ValueError("La contraseña actual no coincide.")
            situaciones = mis_datos.borrar_cuenta(user["id"])
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("account_page"))
        for sid in situaciones:  # copias en archivo anteriores a la base de datos
            path_for(sid).unlink(missing_ok=True)
        session.clear()
        return redirect(url_for("privacy_page", cuenta="borrada"))
