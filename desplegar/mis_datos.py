"""Derechos de cada persona sobre su cuenta: llevarse sus datos y borrarlos."""
import secrets
from datetime import datetime, timezone

from .accounts import ADMIN_ID, cursor

_MIAS = "(select id from casos where coalesce(user_id, 'admin')=%(uid)s)"

# Solo lo propio: nada que haya escrito otra persona.
_CONSULTAS = {
    "cuenta": "select username, role, created_at, last_login_at from usuarios where id=%(uid)s",
    "situaciones": "select id, title, estado, created_at, updated_at, raw_json from casos where coalesce(user_id, 'admin')=%(uid)s order by created_at",
    "equipos": "select e.id, e.nombre, e.tema, m.rol, m.joined_at from equipo_miembros m join equipos e on e.id=m.equipo_id where m.user_id=%(uid)s order by m.joined_at",
    "encuadres": "select * from equipo_encuadres where user_id=%(uid)s",
    "aportes": "select id, equipo_id, texto, categoria, fuente, visibilidad, created_at, retirado_at from equipo_aportes where user_id=%(uid)s order by created_at",
    "posturas": "select aporte_id, postura, nota, updated_at from equipo_posturas where user_id=%(uid)s",
    "lecturas": "select * from equipo_lecturas where user_id=%(uid)s",
    "decisiones_que_registraste": "select equipo_id, version, salida, que, porque, descartado, abierto, volver_el, created_at from equipo_decisiones where registrada_por=%(uid)s",
    "notas_en_decisiones": "select equipo_id, version, tipo, texto, created_at from equipo_decision_notas where user_id=%(uid)s",
    "reconstrucciones": "select ronda_id, porque, descartado, desacuerdo, created_at from equipo_rebuild_respuestas where user_id=%(uid)s",
    "registro_de_equipos": "select equipo_id, detalle, created_at from equipo_registro where actor_id=%(uid)s order by id",
    "funciones_de_ia_a_las_que_sumaste_lo_tuyo": "select equipo_id, funcion, created_at from ia_consentimiento where user_id=%(uid)s",
    "conexiones_activadas": "select * from conexion_casos where caso_id in " + _MIAS,
    "conexiones_compartidas": "select * from conexion_equipo where caso_id in " + _MIAS,
    "conexiones_elementos": "select * from conexion_elementos where caso_id in " + _MIAS,
    "conexiones_afirmaciones": "select * from conexion_afirmaciones where caso_id in " + _MIAS,
    "conexiones_que_creaste": "select * from conexiones where creada_por=%(uid)s",
    "revisiones_de_conexiones": "select * from conexion_revisiones where user_id=%(uid)s",
    "revisiones_de_vinculos": "select * from vinculo_revisiones where user_id=%(uid)s",
    "documentos_de_marco": "select * from marco_documentos where cargado_por=%(uid)s",
    "secciones_de_marco": "select s.* from marco_secciones s join marco_documentos d on d.id=s.documento_id where d.cargado_por=%(uid)s order by s.documento_id, s.n",
    "hallazgos_de_marco": "select * from marco_hallazgos where creada_por=%(uid)s",
    "revisiones_de_marco": "select * from marco_revisiones where user_id=%(uid)s",
}


def exportar(uid):
    data = {"generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "aviso": "Incluye lo que está guardado a tu nombre. Las lecturas y relaciones de las situaciones las generó una IA."}
    with cursor() as cur:
        for name, sql in _CONSULTAS.items():
            cur.execute(sql, {"uid": uid})
            data[name] = [dict(r) for r in cur.fetchall()]
    return data


def borrar_cuenta(uid):
    """Elimina lo que la persona escribió y deja la cuenta sin nombre ni acceso. Devuelve sus situaciones.

    La fila queda, anónima, para no romper el historial de equipo de otras personas.
    """
    from . import teams
    if uid == ADMIN_ID:
        raise ValueError("La cuenta de administración no se puede borrar desde acá.")
    anonimo = f"(cuenta borrada {secrets.token_hex(3)})"
    with cursor() as cur:
        cur.execute("select username from usuarios where id=%s for update", (uid,))
        row = cur.fetchone()
        if not row:
            raise ValueError("La cuenta no existe.")
        nombre = row["username"]
        cur.execute("select m.equipo_id, m.rol, e.nombre, "
                    "(select count(*) from equipo_miembros o where o.equipo_id=m.equipo_id and o.user_id<>m.user_id) as otras "
                    "from equipo_miembros m join equipos e on e.id=m.equipo_id where m.user_id=%s order by m.equipo_id", (uid,))
        membresias = [dict(r) for r in cur.fetchall()]
        coordina = [m["nombre"] for m in membresias if m["rol"] == "coordinacion" and m["otras"]]
        if coordina:
            raise ValueError("Coordinás " + ", ".join(f"«{n}»" for n in coordina) +
                             ", con otras personas. Borrá antes ese equipo desde su página.")
        for m in membresias:
            eid = m["equipo_id"]
            teams.bloquear_ia(cur, eid)
            if m["otras"]:
                teams.sacar_del_equipo(cur, eid, uid)
                teams._log(cur, eid, uid, "borró su cuenta; se eliminaron sus aportes, encuadre y lectura")
            else:
                cur.execute("delete from equipos where id=%s", (eid,))
        cur.execute("select id from casos where user_id=%s", (uid,))
        situaciones = [r["id"] for r in cur.fetchall()]
        for table, column in (("conexion_revisiones", "user_id"), ("vinculo_revisiones", "user_id"),
                              ("marco_revisiones", "user_id"), ("ia_consentimiento", "user_id"),
                              ("conexiones", "creada_por"), ("conexion_registro", "user_id"),
                              ("conexion_pedidos", "user_id"), ("marco_activaciones", "user_id"),
                              ("marco_hallazgos", "creada_por"), ("marco_documentos", "cargado_por"),
                              ("marco_registro", "user_id"), ("rate_limit", "user_id"),
                              ("equipo_decision_notas", "user_id"), ("equipo_rebuild_respuestas", "user_id"),
                              ("casos", "user_id")):
            cur.execute(f"delete from {table} where {column}=%s", (uid,))
        # El nombre también figura escrito en el registro de cada equipo.
        for frase in ("sumó a ", "restableció la contraseña de "):
            cur.execute("update equipo_registro set detalle=%s where detalle=%s", (frase + anonimo, frase + nombre))
        cur.execute("update equipo_registro set detalle=%s || substr(detalle, %s) where left(detalle, %s)=%s",
                    (f"quitó a {anonimo};", len(f"quitó a {nombre};") + 1, len(f"quitó a {nombre};"), f"quitó a {nombre};"))
        cur.execute("update usuarios set username=%s, email=null, password_hash='', is_active=false, "
                    "last_login_at=null, session_version=session_version+1 where id=%s", (anonimo, uid))
    return situaciones
