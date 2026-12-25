"""Arma la demostración estática (publico/) a partir de los textos, el caso y los ejemplos generados."""
import json
import shutil
from pathlib import Path

AQUI = Path(__file__).parent
PUB = AQUI / "publico"
NOMBRES = {"openai": "OpenAI", "claude": "Anthropic", "gemini": "Google"}
MODELOS = {"IA 1": "OpenAI gpt-4.1-mini", "IA 2": "Anthropic claude-haiku-4-5-20251001", "IA 3": "Google gemini-3.5-flash"}


def leer(nombre):
    return json.loads((AQUI / nombre).read_text(encoding="utf-8"))


def modelo(x):
    return f"{NOMBRES.get(x['proveedor'], x['proveedor'])} {x['modelo']}"


def ejemplos():
    d = leer("ejemplos.json")
    s = d["situacion"]
    roles = {r["lens"]: MODELOS.get(r["provider"], r["provider"]) for r in s["ai_roles"]}
    criterio = d["criterios"]["focus_scope"]["segun_tus_criterios"]["criterios"][0]
    conexiones = []
    for i in (0, 1):  # una sólida y una discutible, para que se note por qué hay revisión
        x = d["conexiones"][i]
        lados = [p["caso"]["elementos"][x[k + "_clave"]]["texto"] for k, p in zip("ab", x["partes"])]
        conexiones.append({"tipo": x["tipo"], "este": lados[0], "otro": lados[1], "modelo": modelo(x)})
    return {
        "fecha": d["fecha"],
        "lectura": {
            "observacion": s["integration"]["observation"],
            "actores": [n["label"] for n in s["nodes"]],
            "planos": [{"nombre": f["plane"].split(":")[0], "fuerza": f["force"]} for f in s["forces"]],
            "preguntas": s["research_questions"][:3],
            "criterio": {"nombre": criterio["criterio"], "dice": criterio["lo_que_dice_el_contexto"],
                         "falta": criterio["lo_que_falta_saber"]},
            "modelos": sorted(set(roles.values())),
        },
        "vinculos": {"total": len(d["vinculos"]), "lista": [
            dict(tipo=v["tipo"], partes=v["partes"], modelo=modelo(v)) for v in (d["vinculos"][i] for i in (0, 6, 5))]},
        "marco": {"total": len(d["marco"]), "lista": [
            {"tipo": m["tipo"], "documento": m["documento"], "seccion": m["seccion"], "cita": m["cita"],
             "seccion_texto": m["seccion_texto"], "texto": m["texto"], "modelo": modelo(m)}
            for m in (d["marco"][i] for i in (0, 4, 9, 8))]},
        "conexiones": {"total": len(d["conexiones"]), "lista": conexiones},
    }


def construir():
    PUB.mkdir(exist_ok=True)
    datos = {"t": leer("textos.es.json"), "caso": leer("caso.es.json"), "ej": ejemplos()}
    (PUB / "datos.js").write_text("window.DEMO=" + json.dumps(datos, ensure_ascii=False) + ";\n", encoding="utf-8")
    for nombre in ("index.html", "demo.js", "demo.css"):
        shutil.copyfile(AQUI / nombre, PUB / nombre)
    for f in PUB.iterdir():
        f.chmod(0o644)


if __name__ == "__main__":
    construir()
    print("publico/ listo")
