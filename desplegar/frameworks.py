"""Framework registry for despleg.ar analysis readings."""

from copy import deepcopy

from .config import FORCE_CATALOG, LAYER_VIEW_TYPES, NODE_TYPES, CONNECTION_TYPES, STATES, DOCTRINE, PROMPT_VERSION

DEFAULT_FRAMEWORK_ID = "potential_situation"

POTENTIAL_SITUATION_FRAMEWORK = {
    "id": DEFAULT_FRAMEWORK_ID,
    "name": "Potencial de Situación",
    "version": "ancient-chinese-strategy-2026-08-05",
    "description": (
        "Lectura de la situación como disposición viva: actores, fuerzas, condiciones, "
        "maduración, aprovechamiento y próximo movimiento mínimo."
    ),
    "prompt_version": PROMPT_VERSION,
    "doctrine": DOCTRINE,
    "concepts": [
        "disposición",
        "potencial",
        "fuerza",
        "maduración",
        "aprovechamiento",
        "movimiento mínimo",
        "no forzar",
    ],
    "orientation_contrast": {
        "title": "Dos modos de leer la situación",
        "summary": (
            "El contraste no agrega otra teoría: vuelve visible el cambio de mirada. "
            "La lectura occidental tiende a fijar objetivos y actuar desde el sujeto; "
            "Potencial de Situación mira la propensión, los indicios y las condiciones que permiten secundar lo que madura."
        ),
        "columns": [
            {
                "label": "Lectura occidental",
                "items": [
                    "Modelo racional y realidad modelizable",
                    "La situación se fija como problema a resolver",
                    "La iniciativa está en el sujeto",
                    "Objetivos concretos, medios y fines",
                    "Plan, intervención directa y control",
                    "Asumir riesgo, costo y esfuerzo",
                    "Modificar la realidad para que suceda lo previsto",
                ],
            },
            {
                "label": "Lectura oriental / potencial",
                "items": [
                    "La realidad cambia y la situación se renueva",
                    "La iniciativa está en la situación",
                    "Percepción global de fuerzas, energías e indicios",
                    "Intereses, beneficios y propensión",
                    "Crear condiciones, secundar y favorecer el despliegue",
                    "Pasos pequeños, menor resistencia y menor costo",
                    "Transformación silenciosa: actuar cuando el momento madura",
                ],
            },
        ],
        "questions": [
            "¿Estoy intentando imponer un plan o leyendo qué fuerzas ya están operando?",
            "¿Qué indicios muestran que la situación madura hacia algún lado?",
            "¿Qué movimiento mínimo crea condiciones sin forzar la escena?",
        ],
    },    "layer_types": LAYER_VIEW_TYPES,
    "force_catalog": FORCE_CATALOG,
    "actor_categories": NODE_TYPES,
    "relation_types": CONNECTION_TYPES,
    "states": STATES,
    "ai_roles": [
        "extracción del mapa base",
        "lectura de plano",
        "expansión de plano",
        "revisión crítica",
        "integración",
        "decantación",
    ],
    "decantation_criteria": [
        "distinguir información suficiente de expansión redundante",
        "conservar contradicciones abiertas",
        "proponer un movimiento mínimo cuando el contexto está maduro",
    ],
}

KAHNEMAN_TVERSKY_FRAMEWORK = {
    "id": "kahneman_tversky",
    "name": "Kahneman y Tversky",
    "version": "heuristics-biases-2026-08-05",
    "description": (
        "Lectura de una situación desde juicio bajo incertidumbre, heurísticas, sesgos, "
        "marcos de decisión, pérdidas/ganancias y calidad de evidencia."
    ),
    "prompt_version": "kahneman-tversky-mvp-2026-08-05",
    "doctrine": (
        "despleg.ar trabaja esta lectura desde Kahneman y Tversky: no decide por la persona ni mezcla teorías. "
        "Analiza cómo se está formando el juicio bajo incertidumbre: qué datos son realmente observados, qué supuestos se completan por heurística, "
        "qué pérdidas o ganancias pesan más, qué marco de referencia ordena la decisión, qué sesgos podrían distorsionar la lectura y qué evidencia falta. "
        "Las IA cumplen roles complementarios dentro de este mismo marco: detectar heurísticas, revisar evidencia, contrastar encuadres, identificar riesgos de sobreconfianza "
        "y decantar si conviene seguir investigando o realizar una prueba mínima que produzca información."
    ),
    "concepts": [
        "heurística de disponibilidad",
        "anclaje",
        "representatividad",
        "aversión a la pérdida",
        "framing",
        "sobreconfianza",
        "base rates",
        "calidad de evidencia",
    ],
    "layer_types": [
        "encuadre_decision",
        "evidencia_disponible",
        "heuristicas_sesgos",
        "perdidas_ganancias",
        "incertidumbre_base",
        "opciones_comparables",
        "contraste_externo",
        "decantacion_decisional",
    ],
    "force_catalog": {
        "encuadre_decision": "Plano de encuadre: identifica cómo está formulada la decisión, qué alternativa aparece como referencia, qué se considera éxito/fracaso y qué queda fuera del marco.",
        "evidencia_disponible": "Plano de evidencia: separa relato, datos observados, documentos, evidencia externa, testimonios y ausencia de información.",
        "heuristicas_sesgos": "Plano de heurísticas y sesgos: revisa disponibilidad, anclajes, representatividad, exceso de confianza, efecto halo y conclusiones rápidas.",
        "perdidas_ganancias": "Plano de pérdidas y ganancias: identifica qué pérdidas pesan más que beneficios equivalentes, qué costo emocional/material domina y qué riesgo se exagera o minimiza.",
        "incertidumbre_base": "Plano de incertidumbre/base rates: pregunta por frecuencias, casos comparables, tasas base, antecedentes y probabilidades no observadas.",
        "opciones_comparables": "Plano de opciones comparables: ordena alternativas con criterios consistentes para evitar comparar una opción idealizada con otra real.",
        "contraste_externo": "Plano de contraste externo: define qué fuente independiente podría corregir intuiciones, anclajes o información sesgada.",
        "decantacion_decisional": "Plano de decantación decisional: determina si falta evidencia relevante, si hay sesgo dominante o si una prueba mínima puede mejorar el juicio.",
    },
    "actor_categories": NODE_TYPES,
    "relation_types": CONNECTION_TYPES,
    "states": STATES,
    "ai_roles": [
        "detectar encuadre",
        "separar evidencia de supuesto",
        "identificar heurísticas",
        "revisar pérdidas y ganancias",
        "buscar contraste externo",
        "decantar juicio",
    ],
    "decantation_criteria": [
        "detectar si una heurística domina la interpretación",
        "distinguir evidencia suficiente de intuición no contrastada",
        "proponer una prueba mínima que mejore la calidad del juicio",
    ],
}

SYSTEMIC_THINKING_FRAMEWORK = {
    "id": "systemic_thinking",
    "name": "Pensamiento sistémico",
    "version": "feedback-loops-2026-08-05",
    "description": (
        "Lectura de la situación como sistema de relaciones, bucles de retroalimentación, "
        "demoras, límites, patrones y puntos de apalancamiento."
    ),
    "prompt_version": "systemic-thinking-mvp-2026-08-05",
    "doctrine": (
        "despleg.ar trabaja esta lectura desde pensamiento sistémico: no busca culpables ni soluciones lineales. "
        "Lee patrones recurrentes, relaciones circulares, bucles de refuerzo o balance, demoras entre acción y efecto, límites del sistema, "
        "actores acoplados y puntos de apalancamiento. Todas las IA operan dentro de este marco y deben evitar mezclar categorías de otros modelos. "
        "La decantación pregunta si el sistema ya muestra un patrón suficientemente claro y qué intervención mínima permitiría aprender sin desestabilizarlo."
    ),
    "concepts": [
        "bucle de refuerzo",
        "bucle de balance",
        "demora",
        "límite del sistema",
        "patrón",
        "apalancamiento",
        "efecto no intencional",
        "frontera del sistema",
    ],
    "layer_types": [
        "frontera_sistema",
        "actores_acoplados",
        "bucles_refuerzo",
        "bucles_balance",
        "demoras",
        "patrones_recurrentes",
        "efectos_no_intencionales",
        "apalancamiento_sistemico",
    ],
    "force_catalog": {
        "frontera_sistema": "Plano de frontera del sistema: define qué entra y qué queda fuera de la situación para no analizar de más ni de menos.",
        "actores_acoplados": "Plano de actores acoplados: identifica actores, instituciones o recursos que se afectan mutuamente.",
        "bucles_refuerzo": "Plano de bucles de refuerzo: busca dinámicas que se amplifican a sí mismas, para bien o para mal.",
        "bucles_balance": "Plano de bucles de balance: busca mecanismos que estabilizan, frenan o compensan cambios.",
        "demoras": "Plano de demoras: identifica efectos que aparecen tarde y pueden llevar a interpretar mal la situación.",
        "patrones_recurrentes": "Plano de patrones: mira repeticiones en lugar de eventos aislados.",
        "efectos_no_intencionales": "Plano de efectos no intencionales: anticipa consecuencias laterales de una intervención.",
        "apalancamiento_sistemico": "Plano de apalancamiento: busca intervenciones pequeñas que cambien relaciones o información del sistema.",
    },
    "actor_categories": NODE_TYPES,
    "relation_types": CONNECTION_TYPES,
    "states": STATES,
    "ai_roles": [
        "delimitar sistema",
        "detectar bucles",
        "identificar demoras",
        "leer patrones",
        "buscar efectos no intencionales",
        "decantar apalancamiento",
    ],
    "decantation_criteria": [
        "determinar si el patrón sistémico está suficientemente claro",
        "detectar bucles que faltan confirmar",
        "proponer una intervención mínima de aprendizaje sistémico",
    ],
}

ACTOR_NETWORK_FRAMEWORK = {
    "id": "actor_network",
    "name": "Actor-red / Mediaciones",
    "version": "mediations-traceability-2026-08-05",
    "description": (
        "Lectura de la situación como red heterogénea de actores humanos, instituciones, "
        "documentos, tecnologías y mediaciones que desplazan o traducen intereses."
    ),
    "prompt_version": "actor-network-mvp-2026-08-05",
    "doctrine": (
        "despleg.ar trabaja esta lectura desde actor-red y mediaciones: no separa de entrada lo humano, "
        "lo institucional, lo documental y lo técnico como planos aislados. Lee cómo cada actante participa "
        "en la situación, qué mediaciones conectan actores entre planos, qué intereses son traducidos por documentos, "
        "herramientas o instituciones, quién habla por quién, qué controversias siguen abiertas y qué inscripciones "
        "vuelven más estable una interpretación. Todas las IA deben mantener trazabilidad de agencia: indicar qué actor, "
        "objeto, documento o herramienta produce, transporta, modifica o bloquea información dentro de la red."
    ),
    "concepts": [
        "actante",
        "mediación",
        "traducción de intereses",
        "inscripción",
        "portavoz",
        "controversia",
        "caja negra",
        "trazabilidad de agencia",
    ],
    "layer_types": [
        "actantes_red",
        "mediaciones",
        "traducciones_interes",
        "inscripciones_documentales",
        "controversias_abiertas",
        "portavoces_representaciones",
        "cajas_negras",
        "estabilizacion_red",
    ],
    "force_catalog": {
        "actantes_red": "Plano de actantes: identifica personas, instituciones, documentos, herramientas, lugares y sistemas que hacen diferencia en la situación.",
        "mediaciones": "Plano de mediaciones: muestra qué conexiones transforman la acción o la información entre actores y planos.",
        "traducciones_interes": "Plano de traducciones de interés: revisa cómo el interés de un actor se reformula al pasar por otro actor, documento, herramienta o institución.",
        "inscripciones_documentales": "Plano de inscripciones: distingue folletos, informes, registros, formularios, mensajes y otros soportes que estabilizan versiones de la situación.",
        "controversias_abiertas": "Plano de controversias: enumera desacuerdos, ambigüedades o preguntas donde la red todavía no logró estabilizar una lectura.",
        "portavoces_representaciones": "Plano de portavoces: pregunta quién habla por cada actor afectado, por las instituciones involucradas o por la evidencia disponible, y quién queda sin voz en la situación.",
        "cajas_negras": "Plano de cajas negras: detecta elementos tratados como confiables o cerrados sin revisar cómo producen su autoridad.",
        "estabilizacion_red": "Plano de estabilización: evalúa qué relaciones, datos o acuerdos permitirían que la situación sea más recorrible sin clausurarla prematuramente.",
    },
    "actor_categories": NODE_TYPES,
    "relation_types": CONNECTION_TYPES,
    "states": STATES,
    "ai_roles": [
        "mapear actantes",
        "detectar mediaciones",
        "seguir traducciones de interés",
        "revisar inscripciones documentales",
        "abrir controversias",
        "decantar estabilización",
    ],
    "decantation_criteria": [
        "detectar actores o mediaciones aisladas que deberían conectarse transversalmente",
        "distinguir portavoz, documento, dato y actor afectado",
        "proponer una inscripción mínima que haga más trazable la red",
    ],
}
FRAMEWORKS = {
    DEFAULT_FRAMEWORK_ID: POTENTIAL_SITUATION_FRAMEWORK,
    KAHNEMAN_TVERSKY_FRAMEWORK["id"]: KAHNEMAN_TVERSKY_FRAMEWORK,
    SYSTEMIC_THINKING_FRAMEWORK["id"]: SYSTEMIC_THINKING_FRAMEWORK,
    ACTOR_NETWORK_FRAMEWORK["id"]: ACTOR_NETWORK_FRAMEWORK,
}


def get_framework(framework_id=None):
    return deepcopy(FRAMEWORKS.get(framework_id or DEFAULT_FRAMEWORK_ID) or POTENTIAL_SITUATION_FRAMEWORK)


def framework_options():
    return [
        {
            "id": fw["id"],
            "name": fw["name"],
            "version": fw["version"],
            "description": fw["description"],
        }
        for fw in FRAMEWORKS.values()
    ]



