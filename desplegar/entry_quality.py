"""Calidad de entradas y control semántico de las salidas."""
from .context_views import normalize_layer_name
from .graph_model import contains_grounded_keyword, grounded_situation_text
from copy import deepcopy
from desplegar.plane_payload import normalize_plane_payload
from desplegar.reviews import active_reviews
from desplegar.utils import repair_text, title_of
import json
import re


CONVERSATIONAL_ENTRY_PATTERNS = [
    r"^que me podes decir\??$",
    r"^qué me pod[eé]s decir\??$",
    r"^que opinas\??$",
    r"^qué opin[aá]s\??$",
    r"^como lo ves\??$",
    r"^c[oó]mo lo ves\??$",
    r"^dale$",
    r"^sigamos$",
    r"^seguimos\??$",
    r"^ayudame\??$",
    r"^(?:pero\s+)?no\s+me\s+contest[aá]s\??$",
    r"^(?:pero\s+)?no\s+me\s+respondes\??$",
]


QUALITY_STOPWORDS = {
    "para", "como", "esta", "este", "esto", "desde", "entre", "sobre", "hacia",
    "donde", "cuando", "porque", "pero", "tambien", "tener", "tiene", "puede",
    "podria", "situacion", "persona", "plano", "fuerza", "interes", "condicion",
    "condiciones", "movimiento", "recurso", "recursos", "datos", "dato", "actual",
}


QUALITY_DOMAIN_TERMS = {
    "educativa": {"escuela", "colegio", "docente", "directivo", "vacante", "pedagogica", "ciclo lectivo"},
    "legal": {"escritura", "subdivision", "titularidad", "herencia", "sucesion", "permiso de obra", "inmueble"},
    "economica": {"presupuesto", "financiar", "financiacion", "cuota", "banco", "inversion", "flujo de caja"},
    "laboral": {"empleador", "oficina", "jornada laboral", "puesto de trabajo", "cliente laboral"},
    "tecnologica": {"software", "automatizacion", "inteligencia artificial", "base de datos", "algoritmo"},
}


PLANE_SUGGESTION_RULES = [
    ("legal", ["terreno", "casa familiar", "casa de los padres", "propiedad", "escritura", "subdivision", "subdivisión", "ph", "herencia", "herederos", "sucesion", "sucesión", "titularidad", "permiso de obra", "inmueble"], "Aparecen inmueble, terreno, titularidad, permisos o herencia."),
    ("economica", ["plata", "dinero", "costo", "cuota", "presupuesto", "financiar", "financiacion", "financiación", "banco", "ingreso", "alquiler", "inversion", "inversión"], "Aparecen costos, financiamiento, presupuesto o inversión."),
    ("operativa", ["obra", "construccion", "construcción", "materiales", "albañil", "arquitecto", "plazo", "etapas", "servicios", "electricidad", "agua", "gas", "acceso"], "Aparecen condiciones de implementación, obra, servicios o tiempos."),
    ("vincular", ["madre", "padre", "familia", "pareja", "mujer", "hijo", "hermano", "vecino", "socio", "acuerdo familiar"], "Aparecen vínculos familiares o actores cercanos que sostienen o condicionan la situación."),
    ("genero_machismo", ["mujer", "mama soltera", "mamá soltera", "machismo", "genero", "género", "obra de construccion", "obra de construcción", "varon", "varón"], "Aparece una posible asimetría de género o trato diferencial."),
    ("bienestar", ["cansancio", "angustia", "miedo", "ansiedad", "salud", "tranquilidad", "estres", "estrés", "bienestar"], "Aparecen señales de bienestar, cuidado, carga emocional o salud."),
    ("educativa", ["escuela", "colegio", "docente", "directivo", "vacante", "admision", "admisión", "pedagogica", "pedagógica", "grupo", "ciclo lectivo"], "Aparecen instituciones educativas, trayectorias o adaptación escolar."),
    ("laboral", ["trabajo", "horario", "jefe", "cliente", "negocio", "oficina", "traslado", "servicio", "productivo"], "Aparecen trabajo, clientes, tiempos laborales o producción."),
    ("infraestructura", ["internet", "wifi", "conectividad", "transporte", "zona", "proveedor", "electricidad", "luz", "agua", "gas"], "Aparecen servicios, conectividad, transporte o soporte material."),
    ("poder", ["depende", "autoridad", "presion", "presión", "dueño", "dueña", "permiso", "negociar", "asimetria", "asimetría"], "Aparecen dependencia, autoridad, permisos o margen de negociación."),
    ("tecnologica", ["ia", "inteligencia artificial", "automatizacion", "automatización", "software", "sistema", "datos", "app"], "Aparecen herramientas tecnológicas, datos o automatización."),
    ("simbolica", ["reputacion", "reputación", "imagen", "confianza", "promesa", "marca", "prestigio"], "Aparecen confianza, imagen, reputación o valor simbólico."),
]


def normalized_entry_text(text):
    text = repair_text(text or "").strip().lower()
    text = re.sub(r"[¿¡]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


def is_conversational_entry(text):
    normalized = normalized_entry_text(text)
    if not normalized:
        return False
    if len(normalized.split()) > 8:
        return False
    return any(re.match(pattern, normalized) for pattern in CONVERSATIONAL_ENTRY_PATTERNS)


def is_sparse_context_entry(text):
    normalized = normalized_entry_text(text)
    if not normalized or is_conversational_entry(normalized):
        return False
    words = normalized.split()
    return len(words) <= 7 and not any(ch in normalized for ch in ":;\n")


def sparse_context_object(text):
    normalized = normalized_entry_text(text)
    patterns = [
        r"\bcomprar\s+(?:un|una|el|la)?\s*(.+)$",
        r"\bcambiar\s+(?:un|una|el|la)?\s*(.+)$",
        r"\belegir\s+(?:un|una|el|la)?\s*(.+)$",
        r"\bevaluar\s+(?:un|una|el|la)?\s*(.+)$",
        r"\bbrindar\s+(.+)$",
        r"\bdar\s+(.+)$",
        r"\bofrecer\s+(.+)$",
        r"\bdictar\s+(.+)$",
        r"\borganizar\s+(.+)$",
    ]
    for pattern in patterns:
        match = re.search(pattern, normalized)
        if match:
            value = re.sub(r"[^a-záéíóúñ0-9 ]", "", match.group(1)).strip()
            if value:
                return value[:1].upper() + value[1:80]
    return "Objeto o alternativa mencionada"


def sparse_context_reading(text):
    obj = sparse_context_object(text)
    return {
        "title": title_of(text),
        "nodes": [
            {"label": "Persona interesada", "node_type": "persona", "description": "Persona que expresa una intención inicial, todavía con poco contexto.", "state": "emergente", "confidence": 0.6},
            {"label": obj, "node_type": "recurso_concreto", "description": "Elemento mencionado por la persona como foco inicial de la situación.", "state": "emergente", "confidence": 0.55},
        ],
        "connections": [
            {"source_label": "Persona interesada", "target_label": obj, "relation_type": "podria_vincularse_con", "description": "La única relación disponible es la intención inicial expresada por la persona; todavía faltan condiciones, datos y criterios.", "state": "emergente", "confidence": 0.55, "epistemic_category": "declaracion_persona", "trace_reason": "Surge literalmente del relato mínimo de la persona."},
        ],
        "layer_views": [
            {
                "layer": "potencial_incipiente",
                "plane": "potencial incipiente",
                "label": "Potencial incipiente",
                "force": "intención inicial todavía sin condiciones verificadas",
                "manifestations": ["La persona nombra una intención, pero no aporta presupuesto, criterios, alternativas, restricciones ni datos externos."],
                "interest": "No cerrar la lectura ni completar con supuestos; transformar la intención en preguntas concretas.",
                "conditions_to_develop": ["Motivo de la intención", "Criterios de evaluación", "Recursos disponibles", "Restricciones reales", "Información verificable"],
                "leverage": "Hacer una o dos preguntas de contexto antes de proponer movimientos.",
                "research_focus": "Distinguir deseo inicial, condiciones reales y datos faltantes.",
                "research_questions": ["¿Para qué querés avanzar con esto?", "¿Qué límites o condiciones ya sabés que existen?", "¿Qué dato concreto habría que confirmar primero?"],
                "ai_tools": ["Ordenar preguntas iniciales sin inventar datos", "Separar intención, supuesto y dato faltante"],
                "node_reinterpretations": [],
                "relation_reinterpretations": [],
                "possible_new_actors": [],
                "reading_currents": [
                    {"name": "Evidencia y supuestos", "focus": "No convertir faltantes en hechos.", "finding": "Solo hay una intención declarada.", "tension": "La IA puede completar demasiado pronto si no espera más contexto."},
                    {"name": "Potencial y movimiento", "focus": "Abrir preguntas mínimas.", "finding": "El próximo paso es comprender condiciones, no recomendar acción.", "tension": "Deseo inicial versus falta de información."},
                ],
                "cross_layer_links": [],
                "tensions_between_readings": ["La situación todavía no ofrece suficiente base para desplegar actores, costos o trámites concretos."],
            }
        ],
        "questions": ["¿Para qué querés avanzar con esto?", "¿Qué condiciones, límites o datos ya conocés?"],
        "change_summary": "La entrada expresa una intención inicial, pero todavía no alcanza para construir un contexto robusto.",
    }


def fallback_graph(text):
    t = title_of(text)
    return {
        "title": t,
        "nodes": [
            {"label": "Persona que cuenta la situación", "node_type": "persona", "description": text[:500], "state": "emergente", "confidence": 0.35},
        ],
        "connections": [],
        "questions": ["Que cambio reciente podria modificar esta lectura?", "Es momento de actuar, preparar condiciones o seguir observando?"],
        "change_summary": "Primer contorno de la situacion.",
    }


def _quality_tokens(value):
    text = repair_text(str(value or "")).lower()
    return {
        token for token in re.findall(r"[a-záéíóúñü0-9]+", text, flags=re.I)
        if len(token) >= 4 and token not in QUALITY_STOPWORDS
    }


def _semantic_ground_text(s, current_entry=None):
    parts = [grounded_situation_text(s, current_entry), s.get("reference_person") or ""]
    for review in active_reviews(s):
        parts.append(review.get('note') or '')
        if review.get('verdict') != 'incorrecto':
            parts.append(review.get('statement') or '')
    for node in s.get("nodes", []):
        if isinstance(node, dict):
            parts.extend([node.get("label") or "", node.get("description") or ""])
    return repair_text(" ".join(parts)).lower()


def _supported_quality_layers(s, ground_text, expected_layer=None):
    supported = {"maduracion", "potencial_incipiente"}
    if expected_layer:
        supported.add(normalize_layer_name(expected_layer))
    for pref in s.get("plane_preferences", []):
        if isinstance(pref, dict) and pref.get("selected"):
            supported.add(normalize_layer_name(pref.get("layer")))
    for layer, terms in QUALITY_DOMAIN_TERMS.items():
        if any(contains_grounded_keyword(ground_text, term) for term in terms):
            supported.add(layer)
    for layer, terms, _reason in PLANE_SUGGESTION_RULES:
        if any(contains_grounded_keyword(ground_text, term) for term in terms):
            supported.add(layer)
    return {layer for layer in supported if layer}


def _unsupported_domain_hits(text, ground_text, supported_layers):
    hits = []
    candidate = repair_text(text or "").lower()
    for layer, terms in QUALITY_DOMAIN_TERMS.items():
        if layer in supported_layers:
            continue
        for term in terms:
            if contains_grounded_keyword(candidate, term) and not contains_grounded_keyword(ground_text, term):
                hits.append(f"{layer}:{term}")
                break
    return hits


def semantic_quality_gate(s, reading, current_entry=None, expected_layer=None, lens_type="lectura"):
    """Sanitiza una salida de IA antes de incorporarla a la situación."""
    if not isinstance(reading, dict):
        return {}, {"accepted": False, "rejected": True, "reasons": ["salida_no_estructurada"]}

    reading = normalize_plane_payload(reading, normalize_layer_name)
    cleaned = deepcopy(reading)
    ground_text = _semantic_ground_text(s, current_entry)
    ground_tokens = _quality_tokens(ground_text)
    expected = normalize_layer_name(expected_layer) if expected_layer else ""
    supported_layers = _supported_quality_layers(s, ground_text, expected)
    reasons = []
    rejected_nodes = rejected_connections = rejected_views = 0

    incoming_nodes = reading.get("nodes") or []
    kept_nodes = []
    for node in incoming_nodes if isinstance(incoming_nodes, list) else []:
        if not isinstance(node, dict):
            rejected_nodes += 1
            continue
        label = str(node.get("label") or node.get("text") or "").strip()
        description = str(node.get("description") or "").strip()
        overlap = _quality_tokens(f"{label} {description}") & ground_tokens
        foreign = _unsupported_domain_hits(f"{label} {description}", ground_text, supported_layers)
        if not label or not overlap or foreign:
            rejected_nodes += 1
            reasons.append("nodo_sin_anclaje" if not overlap else "nodo_fuera_de_contexto")
            continue
        kept_nodes.append(node)
    cleaned["nodes"] = kept_nodes

    known_labels = {
        repair_text(str(n.get("label") or "")).lower()
        for n in list(s.get("nodes", [])) + kept_nodes if isinstance(n, dict)
    }
    incoming_connections = reading.get("connections") or []
    kept_connections = []
    for connection in incoming_connections if isinstance(incoming_connections, list) else []:
        if not isinstance(connection, dict):
            rejected_connections += 1
            continue
        source = repair_text(str(connection.get("source_label") or "")).lower()
        target = repair_text(str(connection.get("target_label") or "")).lower()
        description = str(connection.get("description") or "").strip()
        category = str(connection.get("epistemic_category") or connection.get("category") or "").lower()
        trace = str(connection.get("trace_reason") or connection.get("evidence_source") or "").strip()
        endpoints_ok = bool(connection.get("source_node_id") and connection.get("target_node_id")) or (source in known_labels and target in known_labels)
        evidence_without_source = category in {"dato_documentado", "evidencia_externa"} and len(trace) < 12
        foreign = _unsupported_domain_hits(description, ground_text, supported_layers)
        if not endpoints_ok or len(description) < 18 or evidence_without_source or foreign:
            rejected_connections += 1
            if evidence_without_source:
                reasons.append("evidencia_sin_fuente")
            elif foreign:
                reasons.append("conexion_fuera_de_contexto")
            else:
                reasons.append("conexion_inconsistente")
            continue
        kept_connections.append(connection)
    cleaned["connections"] = kept_connections

    incoming_views = reading.get("layer_views") or reading.get("capas") or []
    kept_views = []
    for view in incoming_views if isinstance(incoming_views, list) else []:
        if not isinstance(view, dict):
            rejected_views += 1
            continue
        layer = normalize_layer_name(view.get("layer") or view.get("capa") or "")
        manifestations = view.get("manifestations") or view.get("manifestaciones") or []
        conditions = view.get("conditions_to_develop") or view.get("condiciones") or view.get("conditions") or []
        has_core = bool(
            str(view.get("force") or view.get("fuerza") or "").strip()
            and (manifestations or conditions)
            and str(view.get("interest") or view.get("interes") or "").strip()
            and str(view.get("leverage") or view.get("aprovechamiento") or view.get("research_focus") or "").strip()
        )
        foreign = _unsupported_domain_hits(json.dumps(view, ensure_ascii=False), ground_text, supported_layers)
        wrong_layer = bool(expected and layer != expected)
        unsupported_layer = bool(layer and layer not in supported_layers and not layer.startswith("custom_"))
        if not layer or not has_core or wrong_layer or unsupported_layer or foreign:
            rejected_views += 1
            if wrong_layer:
                reasons.append("plano_distinto_al_solicitado")
            elif unsupported_layer or foreign:
                reasons.append("plano_fuera_de_contexto")
            else:
                reasons.append("plano_incompleto")
            continue
        kept_views.append(view)
    cleaned["layer_views"] = kept_views
    cleaned.pop("capas", None)

    original_had_views = bool(incoming_views)
    requires_view = lens_type.startswith("capa_") or lens_type.startswith("expansion_capa_")
    rejected = bool((requires_view and not kept_views) or (original_had_views and not kept_views and not kept_nodes))
    report = {
        "accepted": not rejected,
        "rejected": rejected,
        "reasons": sorted(set(reasons)),
        "kept": {"nodes": len(kept_nodes), "connections": len(kept_connections), "planes": len(kept_views)},
        "discarded": {"nodes": rejected_nodes, "connections": rejected_connections, "planes": rejected_views},
    }
    cleaned["_quality_gate"] = report
    return cleaned, report
