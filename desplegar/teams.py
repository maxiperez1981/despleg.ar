"""Espacio de equipo: base común con visibilidad elegida y lecturas independientes.

Reglas que sostiene este módulo (diseño de la sección 19 del libro):
- El encuadre privado solo lo ve quien lo escribió.
- Nadie ve amplitudes, aportes ni lecturas ajenas antes de publicar lo propio.
- Cada persona decide qué comparte; solo su autor puede ampliar la visibilidad.
- La coordinación es visible, puede restringir un aporte y todo cambio queda registrado.
- La herramienta llega hasta la descarga del contexto común, no hasta el acuerdo.
"""
import secrets

from werkzeug.exceptions import NotFound

from .accounts import cursor
from .export_privacy import anonymize_export_text

CATEGORIAS = {
    "declaracion_persona": "Lo declaro yo",
    "dato_documentado": "Dato documentado",
    "evidencia_externa": "Evidencia externa",
    "supuesto": "Supuesto",
    "inferencia_ia": "Inferencia de IA",
    "condicion": "Condición",
    "pregunta_abierta": "Pregunta abierta",
}
CON_FUENTE = {"dato_documentado", "evidencia_externa"}
VISIBILIDAD = {"equipo": "Todo el equipo", "coordinacion": "Solo la coordinación"}
POSTURAS = {"coincide": "Coincide con lo que sé", "difiere": "Difiere de lo que sé", "no_se": "No lo sé"}
AMPLITUDES = {"estrecho": "Enfoque estrecho", "amplio": "Enfoque amplio"}


def _text(value, limit, required=None, one_line=True):
    value = (value or "").strip()
    if one_line:  # lo compartido no puede fabricar secciones ni atribuciones en el documento común
        value = " ".join(value.split())
    if required and not value:
        raise ValueError(required)
    if len(value) > limit:
        raise ValueError(f"El texto supera los {limit} caracteres.")
    return value


def _log(cur, eid, actor, detalle):
    cur.execute("insert into equipo_registro(equipo_id, actor_id, detalle) values (%s,%s,%s)", (eid, actor, detalle))


def _role(cur, eid, uid):
    cur.execute("select rol from equipo_miembros where equipo_id=%s and user_id=%s for share", (eid, uid))
    row = cur.fetchone()
    if not row:
        raise NotFound()  # quien no integra el equipo no sabe si existe
    return row["rol"]


def _require_coordinator(cur, eid, uid):
    if _role(cur, eid, uid) != "coordinacion":
        raise ValueError("Esa acción corresponde a la coordinación del equipo.")


def _has_framing(cur, eid, uid):
    cur.execute("select 1 from equipo_encuadres where equipo_id=%s and user_id=%s", (eid, uid))
    return bool(cur.fetchone())


def _require_framing(cur, eid, uid):
    _role(cur, eid, uid)
    if not _has_framing(cur, eid, uid):
        raise ValueError("Primero registrá tu encuadre.")


def create_team(uid, nombre, tema):
    nombre = _text(nombre, 120, "Poné un nombre al equipo.")
    tema = _text(tema, 600, "Escribí qué situación van a mirar.")
    eid = "e" + secrets.token_hex(8)
    with cursor() as cur:
        cur.execute("insert into equipos(id, nombre, tema, creado_por) values (%s,%s,%s,%s)", (eid, nombre, tema, uid))
        cur.execute("insert into equipo_miembros(equipo_id, user_id, rol) values (%s,%s,'coordinacion')", (eid, uid))
        _log(cur, eid, uid, "creó el equipo y quedó en la coordinación")
    return eid


def list_teams(uid):
    with cursor() as cur:
        cur.execute("select e.id, e.nombre, e.tema, m.rol from equipos e join equipo_miembros m on m.equipo_id=e.id "
                    "where m.user_id=%s order by e.created_at desc", (uid,))
        return [dict(r) for r in cur.fetchall()]


def bloquear_ia(cur, eid):
    """Pone en fila, por equipo, lo que guarda propuestas de IA y lo que las borra (retiros, salidas, altas)."""
    cur.execute("select pg_advisory_xact_lock(hashtext(%s))", ("ia:" + eid,))


def add_member(eid, actor, username):
    username = (username or "").strip()
    with cursor() as cur:
        bloquear_ia(cur, eid)
        _require_coordinator(cur, eid, actor)
        cur.execute("select id, username from usuarios where lower(username)=lower(%s) and is_active", (username,))
        user = cur.fetchone()
        if not user:
            raise ValueError("No hay una cuenta activa con ese usuario. La crea quien administra la aplicación.")
        cur.execute("insert into equipo_miembros(equipo_id, user_id) values (%s,%s) on conflict do nothing", (eid, user["id"]))
        if cur.rowcount:
            _log(cur, eid, actor, f"sumó a {user['username']}")
            cur.execute("delete from ia_consentimiento where equipo_id=%s", (eid,))
            if cur.rowcount:
                _log(cur, eid, actor, "cambió quién puede ver: cada persona tiene que volver a sumar lo suyo a las funciones de IA")


def remove_member(eid, actor, uid):
    with cursor() as cur:
        bloquear_ia(cur, eid)
        _require_coordinator(cur, eid, actor)
        if uid == actor:
            raise ValueError("La coordinación no puede quitarse a sí misma. Podés borrar el equipo.")
        cur.execute("select u.username from equipo_miembros m join usuarios u on u.id=m.user_id "
                    "where m.equipo_id=%s and m.user_id=%s for update of m", (eid, uid))
        row = cur.fetchone()
        if not row:
            raise NotFound()
        sacar_del_equipo(cur, eid, uid)
        _log(cur, eid, actor, f"quitó a {row['username']}; se eliminaron sus aportes, encuadre y lectura")


def sacar_del_equipo(cur, eid, uid):
    """Elimina lo que la persona dejó en el equipo y su pertenencia."""
    cur.execute("update equipo_aportes set texto='', fuente='', retirado_at=now() "
                "where equipo_id=%s and user_id=%s and retirado_at is null", (eid, uid))
    cur.execute("delete from equipo_posturas where user_id=%s and aporte_id in "
                "(select id from equipo_aportes where equipo_id=%s)", (uid, eid))
    from .conexiones import quitar_de_equipo
    quitar_de_equipo(cur, eid, uid)
    from .vinculos import quitar_persona
    quitar_persona(cur, eid, uid)
    from .marco import quitar_persona as quitar_del_marco
    quitar_del_marco(cur, eid, uid)
    from .decision import quitar_persona as quitar_de_decision
    quitar_de_decision(cur, eid, uid)
    for table in ("equipo_encuadres", "equipo_lecturas", "equipo_miembros"):
        cur.execute(f"delete from {table} where equipo_id=%s and user_id=%s", (eid, uid))


def publish_framing(eid, uid, encuadre, amplitud, porque):
    encuadre = _text(encuadre, 6000, "Escribí cómo ves la situación.", one_line=False)
    porque = _text(porque, 600, "Escribí por qué elegís esa amplitud.")
    if amplitud not in AMPLITUDES:
        raise ValueError("Elegí enfoque estrecho o amplio.")
    with cursor() as cur:
        _role(cur, eid, uid)
        cur.execute("select amplitud, porque from equipo_encuadres where equipo_id=%s and user_id=%s", (eid, uid))
        previous = cur.fetchone()
        cur.execute(
            "insert into equipo_encuadres(equipo_id, user_id, encuadre_privado, amplitud, porque, amplitud_inicial, porque_inicial) "
            "values (%s,%s,%s,%s,%s,%s,%s) on conflict (equipo_id, user_id) do update set "
            "encuadre_privado=excluded.encuadre_privado, amplitud=excluded.amplitud, porque=excluded.porque, updated_at=now()",
            (eid, uid, encuadre, amplitud, porque, amplitud, porque))
        if not previous:
            _log(cur, eid, uid, "puso en común su amplitud de enfoque")
        elif (previous["amplitud"], previous["porque"]) != (amplitud, porque):
            _log(cur, eid, uid, "revisó su amplitud de enfoque")


def set_agreed_scope(eid, actor, text):
    text = _text(text, 1000, "Escribí qué amplitud acordaron, o que no hubo acuerdo.")
    with cursor() as cur:
        _require_coordinator(cur, eid, actor)
        cur.execute("update equipos set amplitud_acordada=%s, amplitud_acordada_en=now() where id=%s", (text, eid))
        _log(cur, eid, actor, "registró la amplitud conversada por el equipo")


def _insert_item(cur, eid, uid, texto, categoria, fuente, visibilidad, from_case):
    texto = _text(texto, 2000, "El aporte está vacío.")
    fuente = _text(fuente, 500)
    if categoria not in CATEGORIAS or visibilidad not in VISIBILIDAD:
        raise ValueError("Elegí el tipo de afirmación y quién la va a ver.")
    if categoria in CON_FUENTE and not fuente:
        raise ValueError("Un dato documentado o una evidencia externa necesitan una fuente identificable.")
    aid = "a" + secrets.token_hex(8)
    cur.execute("insert into equipo_aportes(id, equipo_id, user_id, texto, categoria, fuente, visibilidad, desde_situacion) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s)", (aid, eid, uid, texto, categoria, fuente, visibilidad, from_case))
    _log(cur, eid, uid, f"compartió un aporte ({aid[-6:]}) con: {VISIBILIDAD[visibilidad].lower()}")
    return aid


def add_item(eid, uid, texto, categoria, fuente, visibilidad):
    with cursor() as cur:
        _require_framing(cur, eid, uid)
        return _insert_item(cur, eid, uid, texto, categoria, fuente, visibilidad, False)


def add_items_from_case(eid, uid, items, visibilidad):
    with cursor() as cur:
        _require_framing(cur, eid, uid)
        for item in items:
            _insert_item(cur, eid, uid, item["texto"][:2000], item["categoria"], "", visibilidad, True)


def change_visibility(eid, uid, aid, new):
    with cursor() as cur:
        bloquear_ia(cur, eid)
        role = _role(cur, eid, uid)
        cur.execute("select user_id, visibilidad from equipo_aportes where id=%s and equipo_id=%s and retirado_at is null "
                    "for update", (aid, eid))
        item = cur.fetchone()
        if not item or (item["user_id"] != uid and role != "coordinacion"):
            raise NotFound()
        if item["user_id"] != uid and new != "coordinacion":
            raise ValueError("Solo quien hizo el aporte puede ampliarlo o retirarlo. La coordinación puede restringirlo.")
        if new == "retirado":
            cur.execute("update equipo_aportes set texto='', fuente='', retirado_at=now() where id=%s", (aid,))
            cur.execute("delete from equipo_posturas where aporte_id=%s", (aid,))
            from .vinculos import quitar_aporte
            quitar_aporte(cur, eid, aid)
            from .marco import quitar_aporte as quitar_del_marco
            quitar_del_marco(cur, eid, aid)
            from .decision import quitar_aporte as quitar_de_decision
            quitar_de_decision(cur, eid, aid)
            _log(cur, eid, uid, f"retiró el aporte ({aid[-6:]}) y su contenido se eliminó")
        elif new in VISIBILIDAD and new != item["visibilidad"]:
            cur.execute("update equipo_aportes set visibilidad=%s where id=%s", (new, aid))
            _log(cur, eid, uid, f"cambió la visibilidad del aporte ({aid[-6:]}): "
                                f"{VISIBILIDAD[item['visibilidad']].lower()} → {VISIBILIDAD[new].lower()}")


def set_position(eid, uid, aid, postura, nota):
    nota = _text(nota, 800)
    if postura not in POSTURAS:
        raise ValueError("Elegí una postura.")
    if postura == "difiere" and not nota:
        raise ValueError("Explicá en qué difiere.")
    with cursor() as cur:
        _require_framing(cur, eid, uid)
        role = _role(cur, eid, uid)
        cur.execute("select user_id, visibilidad from equipo_aportes where id=%s and equipo_id=%s and retirado_at is null", (aid, eid))
        item = cur.fetchone()
        if not item or item["user_id"] == uid or (item["visibilidad"] != "equipo" and role != "coordinacion"):
            raise NotFound()
        cur.execute("insert into equipo_posturas(aporte_id, user_id, postura, nota) values (%s,%s,%s,%s) "
                    "on conflict (aporte_id, user_id) do update set postura=excluded.postura, nota=excluded.nota, updated_at=now()",
                    (aid, uid, postura, nota))


def save_reading(eid, uid, interpretacion, descartado, incierto):
    interpretacion = _text(interpretacion, 6000, "Escribí tu lectura.", one_line=False)
    descartado = _text(descartado, 3000, one_line=False)
    incierto = _text(incierto, 3000, one_line=False)
    with cursor() as cur:
        _require_framing(cur, eid, uid)
        cur.execute("select 1 from equipo_lecturas where equipo_id=%s and user_id=%s", (eid, uid))
        exists = bool(cur.fetchone())
        if exists:
            cur.execute("select 1 from equipo_lecturas where equipo_id=%s and user_id<>%s limit 1", (eid, uid))
            saw_others = bool(cur.fetchone())
            cur.execute("update equipo_lecturas set interpretacion=%s, descartado=%s, incierto=%s, revisada_at=now(), "
                        "revisada_tras_ver_otras = revisada_tras_ver_otras or %s where equipo_id=%s and user_id=%s",
                        (interpretacion, descartado, incierto, saw_others, eid, uid))
            _log(cur, eid, uid, "revisó su lectura")
        else:
            cur.execute("insert into equipo_lecturas(equipo_id, user_id, interpretacion, descartado, incierto, interpretacion_inicial) "
                        "values (%s,%s,%s,%s,%s,%s)", (eid, uid, interpretacion, descartado, incierto, interpretacion))
            _log(cur, eid, uid, "publicó su lectura")


def delete_team(eid, actor):
    with cursor() as cur:
        _require_coordinator(cur, eid, actor)
        cur.execute("delete from equipos where id=%s", (eid,))


def link_case(eid, uid, sid):
    with cursor() as cur:
        _role(cur, eid, uid)
        cur.execute("update equipo_miembros set caso_id=%s where equipo_id=%s and user_id=%s", (sid, eid, uid))


def view_state(eid, uid):
    """Todo lo que esta persona puede ver del equipo, y nada más."""
    with cursor() as cur:
        role = _role(cur, eid, uid)
        cur.execute("select * from equipos where id=%s", (eid,))
        team = dict(cur.fetchone())
        cur.execute("select m.user_id, m.rol, m.caso_id, u.username from equipo_miembros m join usuarios u on u.id=m.user_id "
                    "where m.equipo_id=%s order by m.joined_at, u.username", (eid,))
        members = [dict(r) for r in cur.fetchall()]
        names = {m["user_id"]: m["username"] for m in members}
        cur.execute("select * from equipo_encuadres where equipo_id=%s", (eid,))
        framings = {r["user_id"]: dict(r) for r in cur.fetchall()}
        mine = framings.get(uid)
        for m in members:
            m["publicado"] = m["user_id"] in framings
        state = {"team": team, "role": role, "members": members, "my_framing": mine,
                 "my_case": next((m["caso_id"] for m in members if m["user_id"] == uid), None),
                 "amplitudes": [], "items": [], "my_reading": None, "readings": []}
        cur.execute("select r.detalle, r.created_at, u.username from equipo_registro r join usuarios u on u.id=r.actor_id "
                    "where r.equipo_id=%s order by r.id desc limit 200", (eid,))
        state["log"] = [dict(r) for r in cur.fetchall()]
        if not mine:
            return state
        for m in members:
            f = framings.get(m["user_id"])
            if f:
                state["amplitudes"].append({
                    "username": m["username"], "amplitud": AMPLITUDES[f["amplitud"]], "porque": f["porque"],
                    "revisada": (f["amplitud"], f["porque"]) != (f["amplitud_inicial"], f["porque_inicial"]),
                    "inicial": AMPLITUDES[f["amplitud_inicial"]], "porque_inicial": f["porque_inicial"]})
        cur.execute("select * from equipo_aportes where equipo_id=%s and retirado_at is null order by created_at", (eid,))
        for row in cur.fetchall():
            if row["user_id"] != uid and row["visibilidad"] != "equipo" and role != "coordinacion":
                continue
            item = dict(row, username=names.get(row["user_id"], "integrante anterior"),
                        mine=row["user_id"] == uid, posturas=[], mi_postura=None)
            state["items"].append(item)
        visible = {i["id"]: i for i in state["items"]}
        if visible:
            cur.execute("select * from equipo_posturas where aporte_id = any(%s) order by updated_at", (list(visible),))
            for row in cur.fetchall():
                if row["user_id"] not in names:
                    continue
                position = dict(row, username=names[row["user_id"]])
                visible[row["aporte_id"]]["posturas"].append(position)
                if row["user_id"] == uid:
                    visible[row["aporte_id"]]["mi_postura"] = position
        cur.execute("select * from equipo_lecturas where equipo_id=%s order by published_at", (eid,))
        readings = [dict(r, username=names.get(r["user_id"], "?")) for r in cur.fetchall() if r["user_id"] in names]
        state["my_reading"] = next((r for r in readings if r["user_id"] == uid), None)
        if state["my_reading"]:
            state["readings"] = [r for r in readings if r["user_id"] != uid]
        state["pending_readings"] = len(members) - len(readings)
        return state


def _desacuerdos(state, who, limpiar):
    """Aportes compartidos con todo el equipo sobre los que alguien registró «difiere»."""
    salida = []
    for item in state["items"]:
        if item["visibilidad"] != "equipo":
            continue
        objeciones = [{"autor": who(p["username"]), "nota": limpiar(p["nota"])}
                      for p in item["posturas"] if p["postura"] == "difiere"]
        if objeciones:
            salida.append({"afirmacion": limpiar(item["texto"]), "autor": who(item["username"]), "objeciones": objeciones})
    return salida


def _contexto(eid, uid, pseudonyms):
    state = view_state(eid, uid)
    if not state["my_framing"]:
        raise ValueError("Primero registrá tu encuadre.")
    alias = {m["username"]: f"integrante {n}" for n, m in enumerate(state["members"], 1)}
    who = (lambda name: alias.get(name, "integrante anterior")) if pseudonyms else (lambda name: name)
    limpiar = lambda texto: texto
    if pseudonyms:  # este texto va a un proveedor externo: lo escrito también se limpia, no solo las firmas
        from . import equipo_ia
        with cursor() as cur:
            nombres = equipo_ia.nombres_a_ocultar(cur, eid, equipo_ia.miembros(cur, eid))
        limpiar = lambda texto: equipo_ia.enmascarar_nombres(texto, nombres) if texto else texto
    team = state["team"]
    lines = [f"# Contexto común del equipo: {limpiar(team['nombre'])}", "", limpiar(team["tema"]), "",
             "Aportes de varias personas. Cada línea indica quién la compartió y qué tipo de afirmación es. "
             "Que algo figure acá no significa que esté verificado ni que haya acuerdo.", ""]
    if pseudonyms:
        lines += ["«Integrante N» es solo la firma de cada aporte: no son actores de la situación.", ""]
    lines += ["## Amplitud de enfoque"]
    if team["amplitud_acordada"]:
        lines.append(f"Registrado por la coordinación: {limpiar(team['amplitud_acordada'])}")
    lines += [f"- {who(a['username'])}: {a['amplitud']}. {limpiar(a['porque'])}" for a in state["amplitudes"]]
    shared = [i for i in state["items"] if i["visibilidad"] == "equipo"]
    for key, label in CATEGORIAS.items():
        group = [i for i in shared if i["categoria"] == key]
        if not group:
            continue
        lines += ["", f"## {label}"]
        for item in group:
            lines.append(f"- {limpiar(item['texto'])} (compartido por {who(item['username'])})"
                         + (f" Fuente indicada: {limpiar(item['fuente'])}" if item["fuente"] else ""))
            for p in item["posturas"]:
                lines.append(f"  - {who(p['username'])}: {POSTURAS[p['postura']].lower()}"
                             + (f". {limpiar(p['nota'])}" if p["nota"] else ""))
    if not shared:
        lines += ["", "Todavía no hay aportes compartidos con todo el equipo."]
    disputed = _desacuerdos(state, who, limpiar)
    if pseudonyms and disputed:
        lines += ["", "## Desacuerdos marcados, sin resolver",
                  "No des por cierta ninguna de las posiciones ni armes un promedio."]
        for d in disputed:
            lines.append(f"- «{d['afirmacion']}» ({d['autor']}). " + "; ".join(
                f"{o['autor']} dice que difiere" + (f": {o['nota']}" if o["nota"] else "") for o in d["objeciones"]))
    return "\n".join(lines) + "\n", disputed


def common_context(eid, uid, pseudonyms=False):
    """Contexto común en Markdown: solo lo compartido con todo el equipo, sin encuadres privados ni lecturas."""
    body = _contexto(eid, uid, pseudonyms)[0]
    return anonymize_export_text(body)[0] if pseudonyms else body


def private_case_context(eid, uid):
    """(texto, desacuerdos) para armar la situación privada: sin nombres, correos, teléfonos, DNI ni CUIT."""
    body, disputed = _contexto(eid, uid, True)
    ocultar = lambda texto: anonymize_export_text(texto)[0]
    for d in disputed:
        d["afirmacion"] = ocultar(d["afirmacion"])
        for o in d["objeciones"]:
            o["nota"] = ocultar(o["nota"])
    return ocultar(body), disputed
