"""Armado de paquetes de contexto exportable."""


def context_power_pack(ctx):
    questions = []
    for step in ctx.get("ai_process", []):
        q = step.get("priority_question") or step.get("handoff")
        if q and q not in questions:
            questions.append(q)
    movements = ctx.get("movements") or []
    thresholds = ctx.get("thresholds") or []
    return {
        "use_mode": "Usar este archivo como contexto expandido, no como prompt aislado.",
        "doctrine": (
            "Trabajar desde Potencial de Situacion: evaluar la situacion, "
            "desarrollar el potencial y leer beneficios/intereses. Una capa "
            "es un plano estrategico: fuerza en movimiento, manifestaciones, "
            "interes, condiciones y aprovechamiento posible. Observar renovacion, "
            "iniciativa en la situacion, factores facilitadores, transformacion "
            "silenciosa, wu wei, ocasion, sesgo e intervencion minima."
        ),
        "conceptual_frame": [
            "Potencial de Situacion aporta el metodo practico: evaluar la situacion, desarrollar el potencial y leer beneficios/intereses antes de cerrar una decision.",
            "Francois Jullien aporta la matriz teorica: eficacia situada, propension, transformaciones silenciosas y critica a imponer un plan abstracto sobre una situacion viva.",
            "La lectura no promete decidir mejor de manera automatica: promete mejorar la calidad de busqueda, hacer visible lo no mirado y preparar condiciones para actuar, esperar o investigar.",
            "La IA se usa como herramienta de ampliacion, contraste e investigacion; el juicio final sigue en la persona y en la maduracion de la situacion.",
        ],
        "site_method": [
            "Evaluar la situacion: actores y relaciones concretas, sin confundir nodos con capas.",
            "Leer cada capa como plano estrategico: plano, fuerza, manifestaciones, interes, condiciones y aprovechamiento.",
            "Desarrollar el potencial: crear condiciones, avivar o atenuar fuerzas y evitar forzar.",
            "Leer beneficios e intereses: reconocer que interes se satisface y que beneficio nuevo aparece.",
            "Revisar costo, riesgo, exposicion y facilidad antes de intervenir.",
            "Preguntar si conviene actuar, esperar activamente, investigar o preparar condiciones.",
        ],
        "ai_workflow": [
            "Reconstruir el mapa minimo de actores, recursos, riesgos, procesos y condiciones.",
            "Recorrer caminos ya detectados y buscar caminos alternativos entre planos, fuerzas y nodos concretos.",
            "Conservar desacuerdos entre recorridos de IA en vez de aplanarlos.",
            "Separar evidencia, supuesto, hipotesis, condicion y pregunta abierta.",
            "Proponer movimientos minimos que generen informacion nueva y permitan aprovechar una fuerza sin intentar dominarla.",
        ],
        "priority_questions": questions[:10],
        "movements_to_try": movements[:8],
        "thresholds_to_watch": thresholds[:8],
    }
