"""Qué elementos de una situación pueden conectarse. Funciones puras, sin base de datos."""
import hashlib
import re
import unicodedata

from .export_privacy import anonymize_export_text
from .reviews import visible_entries

TIPOS = {"coincide": "Coincide", "difiere": "Difiere", "repite": "Se repite"}
# Las cuatro clases que puede elegir una persona.
CLASES = {
    "declaracion_persona": "Declaración propia",
    "supuesto": "Supuesto",
    "pregunta_abierta": "Pregunta abierta",
    "dato_documentado": "Dato documentado",
}
# Lo que la aplicación puede afirmar por sí sola cuando nadie eligió una clase.
CLASES_AUTOMATICAS = {
    "inferencia_ia": "Inferencia de IA",
    "mapa_sin_origen": "Elemento del mapa (origen no registrado)",
}
ETIQUETAS = {**CLASES, **CLASES_AUTOMATICAS}
MAX_ORACIONES = 150
MIN_ORACION = 15


def huella(texto):
    return hashlib.sha256((texto or "").encode("utf-8")).hexdigest()[:16]


def huella_elemento(elemento, tipo=None):
    """Para «se repite» importa el nombre; para coincide o difiere, también la descripción."""
    detalle = "" if tipo == "repite" else elemento.get("detalle", "")
    return huella(elemento["texto"] + "\n" + detalle)


def huella_compartida(elemento):
    """Lo que el equipo ve de un elemento: si cambia cualquiera de estas partes hay que volver a confirmarlo."""
    return huella("\n".join(elemento.get(k, "") or "" for k in ("texto", "detalle", "clase", "fuente")))


def normalizar(texto):
    plano = unicodedata.normalize("NFKD", (texto or "").casefold())
    plano = "".join(c for c in plano if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", plano).split())


def oraciones(texto):
    partes = re.split(r"(?<=[.!?…])\s+|\n+", texto or "")
    return [" ".join(p.split())[:600] for p in partes if len(p.strip()) >= MIN_ORACION]


def _elemento(clave, texto, clase, origen, fuente="", detalle="", nombre=""):
    return {"clave": clave, "texto": texto, "clase": clase, "origen": origen, "fuente": fuente,
            "detalle": detalle, "nombre": nombre, "excluido": False}


def elementos_de(situacion, afirmaciones=()):
    """Elementos conectables de una situación.

    Una situación armada con el contexto común de un equipo contiene aportes de otras personas:
    de ella solo salen los cambios que sumó su autor y las afirmaciones que escribió a propósito.
    """
    derivada = bool((situacion.get("metadata") or {}).get("equipo"))
    hallados = []
    for fila in afirmaciones:
        hallados.append(_elemento("a:" + fila["id"], fila["texto"], fila["clase"], "persona", fila.get("fuente", "")))
    tipos_de_entrada = {"cambio"} if derivada else {"relato_inicial", "cambio"}
    cantidad = 0
    for entrada in visible_entries(situacion):
        if entrada.get("entry_type") not in tipos_de_entrada:
            continue
        fecha = (entrada.get("created_at") or "")[:10]
        rotulo = "Relato inicial" if entrada.get("entry_type") == "relato_inicial" else "Cambio agregado"
        for oracion in oraciones(entrada.get("raw_text")):
            if cantidad >= MAX_ORACIONES:
                break
            cantidad += 1
            hallados.append(_elemento(
                "t:" + huella(f"{entrada.get('id')}|{oracion}"), oracion,
                "pregunta_abierta" if oracion.rstrip().endswith("?") else "declaracion_persona",
                "persona", f"{rotulo} del {fecha}" if fecha else rotulo))
    if not derivada:
        for nodo in situacion.get("nodes", []):
            etiqueta = (nodo.get("label") or "").strip()
            if not etiqueta or nodo.get("visible") is False or not nodo.get("id"):
                continue
            con_origen = bool(nodo.get("source_entry_ids"))
            tipo = (nodo.get("node_type") or "ambiguo").replace("_", " ")
            hallados.append(_elemento(
                "n:" + str(nodo["id"]), etiqueta, "inferencia_ia" if con_origen else "mapa_sin_origen",
                "ia" if con_origen else "mapa", f"Mapa de la situación ({tipo})",
                (nodo.get("description") or "").strip()[:700], etiqueta))
        for pregunta in situacion.get("suggested_questions", []):
            texto = pregunta if isinstance(pregunta, str) else (pregunta.get("question") or pregunta.get("text") or "")
            texto = " ".join(texto.split())
            if texto:
                hallados.append(_elemento("q:" + huella(texto), texto, "pregunta_abierta", "ia",
                                          "Pregunta sugerida por la IA"))
                # Suelen repetirse casi iguales entre casos: participan solo si la persona las marca.
                hallados[-1]["excluido"] = True
    unicos = {}
    for item in hallados:
        unicos.setdefault(item["clave"], item)
    return list(unicos.values())


def aplicar_ajustes(elementos, ajustes):
    """ajustes: {clave: {excluido, clase, fuente}} elegidos por la persona."""
    for item in elementos:
        ajuste = ajustes.get(item["clave"])
        if not ajuste:
            continue
        item["excluido"] = bool(ajuste.get("excluido"))
        if ajuste.get("clase") in CLASES:
            item["clase"] = ajuste["clase"]
            item["clase_elegida"] = True
        if ajuste.get("fuente"):
            item["fuente"] = ajuste["fuente"]
            item["fuente_elegida"] = ajuste["fuente"]
    return elementos


def estado_conexion(origen, veredictos, desactualizada):
    """Una propuesta de la IA no cuenta hasta que una persona la confirma; un «incorrecto» la saca de la cuenta."""
    if desactualizada:
        return "desactualizada"
    if "incorrecto" in veredictos:
        return "rechazada"
    if origen == "ia" and "correcto" not in veredictos:
        return "propuesta"
    return "cuenta"


def pedido_a_la_ia(casos, limite=24000, titulo="CASO", limpiar=None, max_linea=400):
    """Arma el texto que se envía: alias en lugar de títulos y nombres de usuario.

    casos: lista de (caso_id, [elementos]). Devuelve (texto, {alias: (caso_id, clave)}, omitidos).
    El espacio se reparte por turnos para que ningún caso quede afuera.
    """
    colas = [(f"C{i}", cid, list(elementos)) for i, (cid, elementos) in enumerate(casos, 1)]
    elegidos = {alias: [] for alias, _, _ in colas}
    mapa, usados, posicion = {}, 0, 0
    total = sum(len(e) for _, _, e in colas)
    while any(posicion < len(e) for _, _, e in colas):
        for alias, cid, elementos in colas:
            if posicion >= len(elementos):
                continue
            item = elementos[posicion]
            codigo = f"{alias}.{posicion + 1}"
            texto = item["texto"] + (f" — {item['detalle']}" if item.get("detalle") else "")
            texto = anonymize_export_text(texto)[0]  # primero: reemplazar nombres antes rompería los correos
            texto = limpiar(texto) if limpiar else texto
            linea = f"{codigo} [{ETIQUETAS.get(item['clase'], item['clase'])}] {' '.join(texto.split())[:max_linea]}"
            if usados + len(linea) + 1 <= limite:
                usados += len(linea) + 1
                elegidos[alias].append(linea)
                mapa[codigo] = (cid, item["clave"])
        posicion += 1
    cuerpo = "\n\n".join(f"{titulo} {alias}\n" + "\n".join(lineas) for alias, lineas in elegidos.items())
    return cuerpo, mapa, total - len(mapa)


def validar_propuestas(resultado, mapa, maximo=12, tipos=TIPOS):
    """Solo pasan pares de elementos enviados, de casos distintos y con un tipo conocido."""
    propuestas = resultado.get("propuestas") if isinstance(resultado, dict) else None
    validas, vistas = [], set()
    for p in propuestas if isinstance(propuestas, list) else []:
        if not isinstance(p, dict):
            continue
        a, b = mapa.get(str(p.get("a", "")).strip()), mapa.get(str(p.get("b", "")).strip())
        tipo = str(p.get("tipo", "")).strip().lower()
        if not a or not b or a[0] == b[0] or tipo not in tipos:
            continue
        par = tuple(sorted([a, b]))
        if par in vistas:
            continue
        vistas.add(par)
        validas.append({"a": par[0], "b": par[1], "tipo": tipo})
    return validas[:maximo]
