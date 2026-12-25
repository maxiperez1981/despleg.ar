"""Lo común a las funciones de IA del equipo: habilitación, consentimiento y qué se puede leer.

Regla: la coordinación habilita la función para el equipo y cada persona decide si lo suyo entra.
Solo existen como material los aportes de la base común y las lecturas publicadas. Los encuadres
privados no se leen nunca desde acá.
"""
import re

from . import conexiones_elementos as ce
from . import teams

FUNCIONES = {"vinculos": "los vínculos propuestos por IA", "marco": "la revisión contra el marco institucional"}
CAMPOS_LECTURA = {"interpretacion": "Lectura publicada", "descartado": "Lectura · objetó o descartó",
                  "incierto": "Lectura · sigue incierto"}


def habilitada(cur, eid, funcion):
    cur.execute("select habilitada from ia_funcion_equipo where equipo_id=%s and funcion=%s", (eid, funcion))
    fila = cur.fetchone()
    return bool(fila and fila["habilitada"])


def consentimientos(cur, eid, funcion):
    cur.execute("select c.user_id from ia_consentimiento c join equipo_miembros m on m.equipo_id=c.equipo_id and "
                "m.user_id=c.user_id join usuarios u on u.id=c.user_id and u.is_active "
                "where c.equipo_id=%s and c.funcion=%s", (eid, funcion))
    return {r["user_id"] for r in cur.fetchall()}


def habilitar(cur, eid, uid, funcion, encender):
    teams.bloquear_ia(cur, eid)
    teams._require_coordinator(cur, eid, uid)
    if habilitada(cur, eid, funcion) == bool(encender):
        return False
    cur.execute("insert into ia_funcion_equipo(equipo_id, funcion, habilitada) values (%s,%s,%s) on conflict "
                "(equipo_id, funcion) do update set habilitada=excluded.habilitada, actualizada_en=now()",
                (eid, funcion, bool(encender)))
    teams._log(cur, eid, uid, f"{'encendió' if encender else 'apagó'} {FUNCIONES[funcion]} para el equipo")
    if not encender:  # al volver a encender, cada persona decide de nuevo
        cur.execute("delete from ia_consentimiento where equipo_id=%s and funcion=%s", (eid, funcion))
    return True


def consentir(cur, eid, uid, funcion, entra):
    teams.bloquear_ia(cur, eid)
    teams._role(cur, eid, uid)
    if entra:
        if not habilitada(cur, eid, funcion):
            raise ValueError("La coordinación todavía no habilitó esta función.")
        cur.execute("insert into ia_consentimiento(equipo_id, user_id, funcion) values (%s,%s,%s) on conflict do nothing",
                    (eid, uid, funcion))
    else:
        cur.execute("delete from ia_consentimiento where equipo_id=%s and user_id=%s and funcion=%s", (eid, uid, funcion))
    if cur.rowcount:
        teams._log(cur, eid, uid, f"{'sumó' if entra else 'retiró'} sus aportes y lectura de {FUNCIONES[funcion]}")


def miembros(cur, eid):
    """En el mismo orden y con los mismos alias («integrante N») que el contexto común."""
    cur.execute("select m.user_id, m.rol, u.username, u.is_active from equipo_miembros m join usuarios u "
                "on u.id=m.user_id where m.equipo_id=%s order by m.joined_at, u.username", (eid,))
    return [dict(r, alias=f"integrante {n}") for n, r in enumerate(cur.fetchall(), 1)]


def nombres_a_ocultar(cur, eid, lista):
    """Integrantes actuales más quienes pasaron por el equipo y ya no están."""
    cur.execute(
        "select u.username from usuarios u where u.id not in (select user_id from equipo_miembros where equipo_id=%s) "
        "and (u.id in (select user_id from equipo_aportes where equipo_id=%s) or u.id in (select actor_id from "
        "equipo_registro where equipo_id=%s) or u.username in (select substring(detalle from '^sumó a (.*)$') from "
        "equipo_registro where equipo_id=%s))", (eid, eid, eid, eid))
    return lista + [{"username": r["username"], "alias": "integrante anterior"} for r in cur.fetchall()]


def enmascarar_nombres(texto, lista):
    for m in sorted(lista, key=lambda m: -len(m["username"])):
        texto = re.sub(r"(?<!\w)" + re.escape(m["username"]) + r"(?!\w)", m["alias"], texto, flags=re.IGNORECASE)
    return texto


def material(cur, eid, lista):
    """{clave: elemento} con los aportes vigentes y las lecturas publicadas, separadas por párrafo."""
    activos = {m["user_id"] for m in lista if m["is_active"]}
    elementos = {}
    cur.execute("select h.aporte_id from marco_hallazgos h join marco_documentos d on d.id=h.documento_id "
                "where h.equipo_id=%s and d.no_enviar and h.aporte_id is not null", (eid,))
    reservados = {r["aporte_id"] for r in cur.fetchall()}
    cur.execute("select id, user_id, texto, categoria, fuente, visibilidad from equipo_aportes where equipo_id=%s "
                "and retirado_at is null order by created_at, id", (eid,))
    for a in cur.fetchall():
        if a["user_id"] in activos and a["id"] not in reservados:
            elementos["ap:" + a["id"]] = {
                "clave": "ap:" + a["id"], "user_id": a["user_id"], "texto": a["texto"], "fuente": a["fuente"],
                "clase": teams.CATEGORIAS[a["categoria"]], "visibilidad": a["visibilidad"], "detalle": ""}
    cur.execute("select user_id, interpretacion, descartado, incierto from equipo_lecturas where equipo_id=%s "
                "order by published_at, user_id", (eid,))
    for lectura in cur.fetchall():
        if lectura["user_id"] not in activos:
            continue
        for campo, rotulo in CAMPOS_LECTURA.items():
            for parrafo in (p.strip() for p in (lectura[campo] or "").split("\n")):
                if parrafo:
                    clave = f"le:{lectura['user_id']}:{campo}:{ce.huella(parrafo)[:10]}"
                    elementos[clave] = {"clave": clave, "user_id": lectura["user_id"], "texto": parrafo, "fuente": "",
                                        "clase": rotulo, "visibilidad": "equipo", "detalle": ""}
    return elementos


def lecturas_publicadas(cur, eid):
    cur.execute("select user_id from equipo_lecturas where equipo_id=%s", (eid,))
    return {r["user_id"] for r in cur.fetchall()}


def puede_ver(elemento, uid, rol, publicadas):
    """Las mismas reglas que la base común: restringido, solo autor y coordinación; lecturas, tras publicar la propia."""
    if elemento["user_id"] == uid:
        return True
    if elemento["clave"].startswith("le:") and uid not in publicadas:
        return False
    return elemento["visibilidad"] == "equipo" or rol == "coordinacion"
