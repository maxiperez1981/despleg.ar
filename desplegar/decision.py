"""La decisión del equipo, cómo siguió y su reconstrucción («Rebuild» de equipo). Sin IA y apagado de entrada.

Reglas que sostiene este módulo:
- Decide quien coordina en nombre del equipo, y queda escrito quién responde y cuándo volver.
- Los desacuerdos registrados como «difiere» se copian solos: no se editan ni se sacan a mano.
- Nada se borra al corregir: cada corrección es una versión nueva y las anteriores se conservan.
- Se ve después de publicar la lectura propia.
- En una reconstrucción, cada persona escribe sin ver el registro ni lo ajeno. Sin nota ni puntaje.
- Nada de esto se envía a ningún proveedor.
"""
from datetime import date

from psycopg2.extras import Json

from . import teams
from .accounts import cursor

SALIDAS = {"decidir": "Decidimos", "verificar": "Verificar antes de decidir", "no_decidir": "No decidir todavía"}
TIPOS_NOTA = {"objecion": "Objeción", "seguimiento": "Cómo siguió"}


def _habilitada(cur, eid):
    cur.execute("select habilitada from equipo_decision_funcion where equipo_id=%s", (eid,))
    fila = cur.fetchone()
    return bool(fila and fila["habilitada"])


def _miembros(cur, eid):
    cur.execute("select m.user_id, m.rol, u.username, u.is_active from equipo_miembros m join usuarios u "
                "on u.id=m.user_id where m.equipo_id=%s order by m.joined_at, u.username", (eid,))
    return [dict(r) for r in cur.fetchall()]


def _con_lectura(cur, eid):
    cur.execute("select user_id from equipo_lecturas where equipo_id=%s", (eid,))
    return {r["user_id"] for r in cur.fetchall()}


def _ronda_abierta(cur, eid):
    cur.execute("select * from equipo_rebuild where equipo_id=%s and cerrada_en is null", (eid,))
    fila = cur.fetchone()
    return dict(fila) if fila else None


def _actual(cur, eid):
    cur.execute("select * from equipo_decisiones where equipo_id=%s order by version desc limit 1", (eid,))
    fila = cur.fetchone()
    return dict(fila) if fila else None


def _exigir_encendida(cur, eid, uid):
    teams.bloquear_ia(cur, eid)  # pone en fila, por equipo, lo que se guarda y lo que se borra
    rol = teams._role(cur, eid, uid)
    if not _habilitada(cur, eid):
        raise ValueError("La decisión y la reconstrucción están apagadas para este equipo.")
    return rol


def _exigir_a_la_vista(cur, eid, uid):
    """Para escribir sobre la decisión hay que poder verla: lectura propia publicada y no estar reconstruyendo."""
    ronda = _ronda_abierta(cur, eid)
    if ronda and uid in ronda["participantes"]:
        raise ValueError("Hay una reconstrucción abierta: la decisión vuelve a verse cuando se cierre.")
    if uid not in _con_lectura(cur, eid):
        raise ValueError("Primero publicá tu lectura.")


def habilitar(uid, eid, encender):
    with cursor() as cur:
        teams.bloquear_ia(cur, eid)
        teams._require_coordinator(cur, eid, uid)
        if _habilitada(cur, eid) == bool(encender):
            return
        cur.execute("insert into equipo_decision_funcion(equipo_id, habilitada) values (%s,%s) on conflict "
                    "(equipo_id) do update set habilitada=excluded.habilitada", (eid, bool(encender)))
        teams._log(cur, eid, uid, f"{'encendió' if encender else 'apagó'} la decisión y la reconstrucción para el equipo")


def registrar(uid, eid, salida, que, porque, descartado, abierto, responsable, volver_el):
    if salida not in SALIDAS:
        raise ValueError("Elegí si decidieron, van a verificar antes o no deciden todavía.")
    que = teams._text(que, 2000, "Escribí qué se resolvió.", one_line=False)
    porque = teams._text(porque, 4000, "Escribí por qué.", one_line=False)
    descartado = teams._text(descartado, 3000, one_line=False)
    abierto = teams._text(abierto, 3000, one_line=False)
    try:
        fecha = date.fromisoformat((volver_el or "").strip())
    except ValueError:
        raise ValueError("Poné la fecha en la que van a volver a mirarlo.")
    if fecha < date.today():
        raise ValueError("La fecha para volver no puede ser anterior a hoy.")
    with cursor() as cur:
        if _exigir_encendida(cur, eid, uid) != "coordinacion":
            raise ValueError("Esa acción corresponde a la coordinación del equipo.")
        if _ronda_abierta(cur, eid):
            raise ValueError("Cerrá la reconstrucción antes de cambiar el registro.")
        _exigir_a_la_vista(cur, eid, uid)
        miembros = [m for m in _miembros(cur, eid) if m["is_active"]]
        if responsable not in {m["user_id"] for m in miembros}:
            raise ValueError("Elegí quién responde por la decisión.")
        cur.execute("select p.aporte_id, p.user_id, p.nota from equipo_posturas p join equipo_aportes a on a.id=p.aporte_id "
                    "where a.equipo_id=%s and a.retirado_at is null and p.postura='difiere' order by a.created_at, p.updated_at",
                    (eid,))
        desacuerdos = [dict(r) for r in cur.fetchall()]
        anterior = _actual(cur, eid)
        version = anterior["version"] + 1 if anterior else 1
        lecturas = len(_con_lectura(cur, eid) & {m["user_id"] for m in miembros})
        cur.execute("insert into equipo_decisiones(equipo_id, version, registrada_por, salida, que, porque, descartado, "
                    "abierto, responsable_id, volver_el, desacuerdos, lecturas, integrantes) "
                    "values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (eid, version, uid, salida, que, porque, descartado, abierto, responsable, fecha, Json(desacuerdos),
                     lecturas, len(miembros)))
        teams._log(cur, eid, uid, f"registró la decisión (versión {version})" if version == 1
                   else f"corrigió el registro de la decisión (versión {version})")


def anotar(uid, eid, tipo, texto):
    if tipo not in TIPOS_NOTA:
        raise ValueError("Elegí si es una objeción o cómo siguió.")
    texto = teams._text(texto, 2000, "La nota está vacía.", one_line=False)
    with cursor() as cur:
        _exigir_encendida(cur, eid, uid)
        _exigir_a_la_vista(cur, eid, uid)
        actual = _actual(cur, eid)
        if not actual:
            raise ValueError("Todavía no hay una decisión registrada.")
        cur.execute("insert into equipo_decision_notas(equipo_id, user_id, version, tipo, texto) values (%s,%s,%s,%s,%s)",
                    (eid, uid, actual["version"], tipo, texto))
        teams._log(cur, eid, uid, "registró una objeción a la decisión" if tipo == "objecion" else "anotó cómo siguió la decisión")


def abrir_reconstruccion(uid, eid, avisado):
    if not avisado:
        raise ValueError("Antes de abrirla, avisá al equipo y marcá la casilla.")
    with cursor() as cur:
        if _exigir_encendida(cur, eid, uid) != "coordinacion":
            raise ValueError("Esa acción corresponde a la coordinación del equipo.")
        actual = _actual(cur, eid)
        if not actual:
            raise ValueError("Todavía no hay una decisión registrada.")
        if _ronda_abierta(cur, eid):
            raise ValueError("Ya hay una reconstrucción abierta.")
        lecturas = _con_lectura(cur, eid)
        participantes = [m["user_id"] for m in _miembros(cur, eid) if m["is_active"] and m["user_id"] in lecturas]
        if len(participantes) < 2:
            raise ValueError("Hacen falta al menos dos personas que hayan visto la decisión.")
        cur.execute("insert into equipo_rebuild(equipo_id, version, participantes) values (%s,%s,%s)",
                    (eid, actual["version"], Json(participantes)))
        teams._log(cur, eid, uid, "abrió una reconstrucción de la decisión")


def _cerrar_si_estan(cur, ronda, eid):
    cur.execute("select user_id from equipo_rebuild_respuestas where ronda_id=%s", (ronda["id"],))
    entregadas = {r["user_id"] for r in cur.fetchall()}
    activos = {m["user_id"] for m in _miembros(cur, eid) if m["is_active"]}
    if set(ronda["participantes"]) & activos <= entregadas:
        cur.execute("update equipo_rebuild set cerrada_en=now() where id=%s", (ronda["id"],))


def entregar(uid, eid, porque, descartado, desacuerdo):
    porque = teams._text(porque, 3000, "Escribí por qué recordás que se resolvió así. «No me acuerdo» también sirve.",
                         one_line=False)
    descartado = teams._text(descartado, 2000, one_line=False)
    desacuerdo = teams._text(desacuerdo, 2000, one_line=False)
    with cursor() as cur:
        _exigir_encendida(cur, eid, uid)
        ronda = _ronda_abierta(cur, eid)
        if not ronda or uid not in ronda["participantes"]:
            raise ValueError("No hay una reconstrucción abierta para vos.")
        cur.execute("insert into equipo_rebuild_respuestas(ronda_id, user_id, porque, descartado, desacuerdo) "
                    "values (%s,%s,%s,%s,%s) on conflict (ronda_id, user_id) do update set porque=excluded.porque, "
                    "descartado=excluded.descartado, desacuerdo=excluded.desacuerdo",
                    (ronda["id"], uid, porque, descartado, desacuerdo))
        teams._log(cur, eid, uid, "entregó su reconstrucción")
        _cerrar_si_estan(cur, ronda, eid)


def cerrar_reconstruccion(uid, eid):
    with cursor() as cur:
        if _exigir_encendida(cur, eid, uid) != "coordinacion":
            raise ValueError("Esa acción corresponde a la coordinación del equipo.")
        ronda = _ronda_abierta(cur, eid)
        if not ronda:
            raise ValueError("No hay una reconstrucción abierta.")
        cur.execute("update equipo_rebuild set cerrada_en=now() where id=%s", (ronda["id"],))
        teams._log(cur, eid, uid, "cerró la reconstrucción")


def _resolver_desacuerdos(cur, eid, uid, rol, desacuerdos, nombres):
    """El texto del aporte se toma en el momento: si se retiró o restringió, queda el hecho y no el contenido."""
    salida = []
    for d in desacuerdos:
        if d["user_id"] not in nombres:
            salida.append({"oculto": "un aporte, marcado por alguien que ya no está en el equipo"})
            continue
        cur.execute("select user_id, texto, visibilidad, retirado_at from equipo_aportes where id=%s and equipo_id=%s",
                    (d["aporte_id"], eid))
        aporte = cur.fetchone()
        if not aporte or aporte["retirado_at"]:
            salida.append({"oculto": "un aporte que se retiró"})
        elif aporte["visibilidad"] != "equipo" and aporte["user_id"] != uid and rol != "coordinacion":
            salida.append({"oculto": "un aporte que hoy está restringido a la coordinación"})
        else:
            salida.append({"oculto": "", "afirmacion": aporte["texto"], "nota": d["nota"],
                           "autor": nombres.get(aporte["user_id"], "integrante anterior"), "objeta": nombres[d["user_id"]]})
    return salida


def vista(uid, eid):
    """Lo que esta persona puede ver ahora, y nada más."""
    with cursor() as cur:
        rol = teams._role(cur, eid, uid)
        miembros = _miembros(cur, eid)
        nombres = {m["user_id"]: m["username"] for m in miembros}
        estado = {"rol": rol, "miembros": [m for m in miembros if m["is_active"]],
                  "habilitada": _habilitada(cur, eid), "modo": "apagada", "hoy": date.today().isoformat()}
        cur.execute("select id, nombre, tema from equipos where id=%s", (eid,))
        estado["equipo"] = dict(cur.fetchone())
        if not estado["habilitada"]:
            return estado
        ronda = _ronda_abierta(cur, eid)
        if ronda and uid in ronda["participantes"]:
            cur.execute("select * from equipo_rebuild_respuestas where ronda_id=%s", (ronda["id"],))
            respuestas = {r["user_id"]: dict(r) for r in cur.fetchall()}
            estado.update(modo="reconstruyendo", mia=respuestas.get(uid), entregadas=len(respuestas),
                          total=len([p for p in ronda["participantes"] if p in nombres]))
            return estado
        actual = _actual(cur, eid)
        if uid not in _con_lectura(cur, eid):
            estado.update(modo="sin_lectura", hay_decision=bool(actual))
            return estado
        estado.update(modo="a_la_vista", abierta=bool(ronda), decision=None, versiones=[], notas=[], rondas=[],
                      lecturas=len(_con_lectura(cur, eid)))
        cur.execute("select * from equipo_decisiones where equipo_id=%s order by version desc", (eid,))
        versiones = [dict(r) for r in cur.fetchall()]
        for v in versiones:
            v["responsable"] = nombres.get(v["responsable_id"], "integrante anterior")
            v["autor"] = nombres.get(v["registrada_por"], "integrante anterior")
            v["desacuerdos"] = _resolver_desacuerdos(cur, eid, uid, rol, v["desacuerdos"], nombres)
        if not versiones:
            return estado
        estado["decision"], estado["versiones"] = versiones[0], versiones[1:]
        estado["toca_volver"] = versiones[0]["volver_el"] <= date.today()
        cur.execute("select * from equipo_decision_notas where equipo_id=%s order by id", (eid,))
        estado["notas"] = [dict(r, autor=nombres.get(r["user_id"], "integrante anterior")) for r in cur.fetchall()]
        por_version = {v["version"]: v for v in versiones}
        cur.execute("select * from equipo_rebuild where equipo_id=%s and cerrada_en is not null order by id desc", (eid,))
        for r in [dict(x) for x in cur.fetchall()]:
            cur.execute("select * from equipo_rebuild_respuestas where ronda_id=%s order by created_at", (r["id"],))
            respuestas = [dict(x, autor=nombres[x["user_id"]]) for x in cur.fetchall() if x["user_id"] in nombres]
            if respuestas:
                estado["rondas"].append({"cerrada_en": r["cerrada_en"], "registro": por_version[r["version"]],
                                         "respuestas": respuestas,
                                         "total": len([p for p in r["participantes"] if p in nombres])})
        return estado


def quitar_aporte(cur, eid, aid):
    """Al retirar un aporte queda que hubo un desacuerdo, pero se elimina lo que se escribió sobre él."""
    cur.execute("select id, desacuerdos from equipo_decisiones where equipo_id=%s", (eid,))
    for fila in cur.fetchall():
        if any(d["aporte_id"] == aid and d["nota"] for d in fila["desacuerdos"]):
            limpio = [dict(d, nota="") if d["aporte_id"] == aid else d for d in fila["desacuerdos"]]
            cur.execute("update equipo_decisiones set desacuerdos=%s where id=%s", (Json(limpio), fila["id"]))


def quitar_persona(cur, eid, uid):
    """Al quitar a alguien se eliminan sus palabras. Que hubo un desacuerdo queda, sin nombre ni texto."""
    cur.execute("delete from equipo_decision_notas where equipo_id=%s and user_id=%s", (eid, uid))
    cur.execute("delete from equipo_rebuild_respuestas where user_id=%s and ronda_id in "
                "(select id from equipo_rebuild where equipo_id=%s)", (uid, eid))
    cur.execute("select id from equipo_aportes where equipo_id=%s and user_id=%s", (eid, uid))
    suyos = {r["id"] for r in cur.fetchall()}
    cur.execute("select id, desacuerdos from equipo_decisiones where equipo_id=%s", (eid,))
    for fila in cur.fetchall():
        limpio = [dict(d, user_id="", nota="") if d["user_id"] == uid else
                  dict(d, nota="") if d["aporte_id"] in suyos else d for d in fila["desacuerdos"]]
        if limpio != fila["desacuerdos"]:
            cur.execute("update equipo_decisiones set desacuerdos=%s where id=%s", (Json(limpio), fila["id"]))
