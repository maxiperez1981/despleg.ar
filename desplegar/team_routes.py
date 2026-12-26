"""Rutas de cuentas y de equipo."""
import hashlib
from functools import wraps

from flask import Response, abort, flash, redirect, render_template, request, session, url_for

from . import accounts, teams
from .config import ADMIN_PASSWORD


def case_statements(s):
    """Lo que una persona puede traer de una situación propia. Lo generado por IA queda rotulado como tal.

    De una situación armada con un contexto común solo se ofrecen los aportes que la persona sumó después:
    el relato inicial, el mapa y las preguntas derivan de lo que compartieron otras.
    """
    derived = bool((s.get("metadata") or {}).get("equipo"))
    found = []
    for e in s.get("entries", []):
        allowed = {"cambio"} if derived else {"relato_inicial", "cambio"}
        if e.get("entry_type") in allowed and (e.get("raw_text") or "").strip():
            found.append({"texto": e["raw_text"].strip()[:2000], "categoria": "declaracion_persona"})
    if not derived:
        names = {n.get("id"): n.get("label") for n in s.get("nodes", [])}
        for c in s.get("connections", []):
            source, target = names.get(c.get("source_node_id")), names.get(c.get("target_node_id"))
            if source and target:
                found.append({"texto": f"{source} → {target}: {c.get('description') or c.get('relation_type') or ''}"[:2000],
                              "categoria": "inferencia_ia"})
        for q in s.get("suggested_questions", []):
            text = q if isinstance(q, str) else (q.get("question") or q.get("text") or "")
            if text.strip():
                found.append({"texto": ("Pregunta sugerida por IA: " + text.strip())[:2000], "categoria": "inferencia_ia"})
    for item in found:
        item["key"] = hashlib.sha256(item["texto"].encode("utf-8")).hexdigest()[:16]
    return found[:80]


def register_team_routes(app, login_required, viewer, pg_enabled, list_situations, load_situation, make_situation, save_situation):

    def needs_accounts(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not pg_enabled():
                return "Las cuentas y los equipos necesitan la base de datos.", 503
            return fn(*args, **kwargs)
        return login_required(wrapper)

    def admin_only(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if viewer()["role"] != "admin":
                abort(404)
            return fn(*args, **kwargs)
        return needs_accounts(wrapper)

    def attempt(action, back, ok=None):
        try:
            action()
            if ok:
                flash(ok, "ok")
        except ValueError as exc:
            flash(str(exc), "error")
        return redirect(back)

    def form(name):
        return request.form.get(name, "")

    # --- cuentas ---
    @app.get("/usuarios")
    @admin_only
    def users_page():
        return render_template("users.html", users=accounts.list_users(), minimum=accounts.MIN_PASSWORD,
                               default_password=ADMIN_PASSWORD == "admin123")

    @app.post("/usuarios")
    @admin_only
    def users_create():
        return attempt(lambda: accounts.create_user(form("username"), form("password")), url_for("users_page"), "Cuenta creada.")

    @app.post("/usuarios/<uid>/estado")
    @admin_only
    def users_state(uid):
        return attempt(lambda: accounts.set_active(uid, form("activo") == "1"), url_for("users_page"), "Cuenta actualizada.")

    @app.post("/usuarios/<uid>/clave")
    @admin_only
    def users_password(uid):
        def reset():
            accounts.set_password(uid, form("password"))
            accounts.record_password_reset(uid, viewer()["id"])
        return attempt(reset, url_for("users_page"), "Contraseña cambiada. Se cerraron sus sesiones.")

    @app.route("/cuenta", methods=["GET", "POST"])
    @needs_accounts
    def account_page():
        user = viewer()
        if request.method == "POST":
            def change():
                ip = request.headers.get("X-Real-IP", request.remote_addr)
                if accounts.login_blocked(ip, user["username"]):
                    raise ValueError("Demasiados intentos. Esperá 15 minutos.")
                if not accounts.authenticate(user["username"], form("actual")):
                    accounts.login_failed(ip, user["username"])
                    raise ValueError("La contraseña actual no coincide.")
                accounts.set_password(user["id"], form("nueva"))
                session["session_version"] = accounts.get_user(user["id"])["session_version"]
            return attempt(change, url_for("account_page"), "Contraseña cambiada.")
        return render_template("account.html", minimum=accounts.MIN_PASSWORD)

    # --- equipos ---
    def team_page(eid):
        return url_for("team_view", eid=eid)

    @app.get("/equipos")
    @needs_accounts
    def team_list():
        return render_template("teams.html", teams=teams.list_teams(viewer()["id"]))

    @app.post("/equipos")
    @needs_accounts
    def team_create():
        try:
            eid = teams.create_team(viewer()["id"], form("nombre"), form("tema"))
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(url_for("team_list"))
        return redirect(team_page(eid))

    @app.get("/equipos/<eid>")
    @needs_accounts
    def team_view(eid):
        uid = viewer()["id"]
        state = teams.view_state(eid, uid)
        own_cases = list_situations()
        source = request.args.get("traer", "")
        statements = []
        if state["my_framing"] and source and any(c.get("id") == source for c in own_cases):
            statements = case_statements(load_situation(source))
        return render_template("team.html", st=state, t=teams, own_cases=own_cases, source=source, statements=statements)

    @app.post("/equipos/<eid>/miembros")
    @needs_accounts
    def team_add_member(eid):
        return attempt(lambda: teams.add_member(eid, viewer()["id"], form("username")), team_page(eid))

    @app.post("/equipos/<eid>/miembros/<uid>/quitar")
    @needs_accounts
    def team_remove_member(eid, uid):
        return attempt(lambda: teams.remove_member(eid, viewer()["id"], uid), team_page(eid))

    @app.post("/equipos/<eid>/encuadre")
    @needs_accounts
    def team_framing(eid):
        return attempt(lambda: teams.publish_framing(eid, viewer()["id"], form("encuadre"), form("amplitud"), form("porque")),
                       team_page(eid), "Encuadre guardado.")

    @app.post("/equipos/<eid>/amplitud")
    @needs_accounts
    def team_scope(eid):
        return attempt(lambda: teams.set_agreed_scope(eid, viewer()["id"], form("acordada")), team_page(eid))

    @app.post("/equipos/<eid>/aportes")
    @needs_accounts
    def team_item(eid):
        return attempt(lambda: teams.add_item(eid, viewer()["id"], form("texto"), form("categoria"), form("fuente"), form("visibilidad")),
                       team_page(eid) + "#base", "Aporte compartido.")

    @app.post("/equipos/<eid>/traer")
    @needs_accounts
    def team_import(eid):
        sid = form("caso")
        if not any(c.get("id") == sid for c in list_situations()):
            abort(404)

        def bring():
            available = case_statements(load_situation(sid))
            selected = set(request.form.getlist("item"))
            chosen = [x for x in available if x["key"] in selected]
            if not chosen:
                raise ValueError("No marcaste nada para compartir.")
            teams.add_items_from_case(eid, viewer()["id"], chosen, form("visibilidad"))
        return attempt(bring, team_page(eid) + "#base", "Se compartió lo que marcaste.")

    @app.post("/equipos/<eid>/aportes/<aid>/visibilidad")
    @needs_accounts
    def team_visibility(eid, aid):
        return attempt(lambda: teams.change_visibility(eid, viewer()["id"], aid, form("visibilidad")), team_page(eid) + "#base")

    @app.post("/equipos/<eid>/aportes/<aid>/postura")
    @needs_accounts
    def team_position(eid, aid):
        return attempt(lambda: teams.set_position(eid, viewer()["id"], aid, form("postura"), form("nota")), team_page(eid) + "#base")

    @app.post("/equipos/<eid>/lectura")
    @needs_accounts
    def team_reading(eid):
        return attempt(lambda: teams.save_reading(eid, viewer()["id"], form("interpretacion"), form("descartado"), form("incierto")),
                       team_page(eid) + "#lecturas", "Lectura guardada.")

    @app.get("/equipos/<eid>/contexto.md")
    @needs_accounts
    def team_export(eid):
        try:
            body = teams.common_context(eid, viewer()["id"])
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(team_page(eid))
        return Response(body, mimetype="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=contexto-comun.md"})

    @app.post("/equipos/<eid>/mi-situacion")
    @needs_accounts
    def team_own_case(eid):
        uid = viewer()["id"]
        try:
            body, disputed = teams.private_case_context(eid, uid)
        except ValueError as exc:
            flash(str(exc), "error")
            return redirect(team_page(eid))
        s = make_situation(body, "Equipo")
        s["owner_id"] = uid
        s["metadata"]["equipo"] = eid
        s["metadata"]["desacuerdos"] = disputed
        s["title"] = ("Equipo: " + teams.view_state(eid, uid)["team"]["nombre"])[:90]
        save_situation(s)
        teams.link_case(eid, uid, s["id"])
        return redirect(url_for("view", sid=s["id"]))

    @app.post("/equipos/<eid>/borrar")
    @needs_accounts
    def team_delete(eid):
        if form("confirmar").strip().upper() != "BORRAR":
            flash("Para borrar el equipo escribí BORRAR.", "error")
            return redirect(team_page(eid))
        return attempt(lambda: teams.delete_team(eid, viewer()["id"]), url_for("team_list"), "Equipo borrado.")
