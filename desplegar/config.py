import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None

BASE = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(BASE / ".env")

DATA = BASE / "data"
DATA.mkdir(exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
POSTGRES_REQUIRED = os.getenv("POSTGRES_REQUIRED", "0") == "1"

FLASK_SECRET_KEY = os.getenv("FLASK_SECRET_KEY") or os.getenv("SECRET_KEY") or "desplegar-dev"
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
IS_PRODUCTION = os.getenv("FLASK_ENV") == "production" or os.getenv("DESPLEGAR_ENV") == "production"
if IS_PRODUCTION and (FLASK_SECRET_KEY == "desplegar-dev" or ADMIN_PASSWORD == "admin123"):
    raise RuntimeError(
        "DESPLEGAR_ENV/FLASK_ENV=production pero FLASK_SECRET_KEY y/o ADMIN_PASSWORD siguen "
        "en su valor por defecto de desarrollo. Definilos en el entorno antes de arrancar."
    )

NODE_TYPES = ["persona", "institucion", "organizacion", "lugar", "herramienta", "regla", "documento", "recurso_concreto", "recurso_financiero", "proceso", "modelo", "estado_comercial", "riesgo", "acontecimiento", "ambiguo"]
CONNECTION_TYPES = ["depende_de", "favorece", "limita", "contradice", "necesita", "evalua", "motiva", "condiciona", "advierte_sobre", "investiga", "valida", "asiste_actualmente_a", "considera_como_alternativa", "esta_cerca_de", "recomienda", "pueden_convertirse_en", "puede_generar", "confirma", "alimenta", "integra", "reduce", "puede_intercambiarse_con", "cambio_por", "oculta", "habilita", "debilita", "refuerza", "consulta_material", "cuenta_con", "puede_solicitar_reunion", "aporta_referencia", "expresa_deseo", "gestiona_decision", "atraviesa_plano", "podria_vincularse_con"]
STATES = ["estable", "emergente", "debilitandose", "incierto", "bloqueado", "en_transformacion", "potencialmente_relevante"]
INTERPRETIVE_LAYERS = ["economica", "educativa", "laboral", "poder", "genero_machismo", "vincular", "emocional", "legal", "temporal_maduracion", "operativa", "simbolica"]
LAYER_VIEW_TYPES = ["economica", "educativa", "laboral", "vincular", "infraestructura", "bienestar", "contrato", "poder", "genero_machismo", "maduracion", "inteligencia_artificial", "tecnologica", "operativa", "simbolica", "temporal"]
PROVIDERS = ["openai", "claude", "local", "gemini"]
FORCE_CATALOG = {
    "economica": "Plano economico: identifica costos, recursos disponibles, restricciones materiales, pagos, presupuestos y sostenibilidad. Explicita que interes propio podria cuidar esa corriente y que condiciones la harian utilizable.",
    "educativa": "Plano educativo/institucional: identifica fuerzas de aprendizaje, integracion, propuesta pedagogica, trayectoria escolar, admision, comunidad educativa y acompanamiento. Distingue deseo relatado, informacion institucional verificada, condiciones de adaptacion y movimiento minimo reversible.",
    "laboral": "Plano laboral/productivo: identifica fuerzas vinculadas con trabajo, capacidad, energia, entregas, tiempos y costo de oportunidad. Distingue corriente externa, interes propio y movimiento minimo.",
    "vincular": "Plano vincular: identifica fuerzas en familia, socios, clientes, aliados o redes de apoyo. Lee que vinculos se pueden cuidar, activar o no forzar.",
    "infraestructura": "Plano infraestructura: identifica fuerzas en conectividad, servicios, transporte, electricidad, proveedores, espacio o soporte material. Separa lo controlable de lo que solo puede investigarse o aprovecharse.",
    "bienestar": "Plano bienestar/cuerpo: identifica fuerzas de cansancio, deseo, angustia, salud, tranquilidad, presion subjetiva y calidad cotidiana. No las convierte en nodos: las lee como corrientes que orientan o desgastan.",
    "contrato": "Plano contrato/reglas: identifica fuerzas normativas, acuerdos, requisitos, criterios de admision, permisos, garantias y obligaciones. Lee que regla puede proteger, limitar o abrir ocasion.",
    "legal": "Plano patrimonial/legal: identifica propiedad del terreno o inmueble, escritura, subdivisión, PH, permisos de obra, herencia, sucesión, acuerdos familiares, quién financia mejoras sobre bienes ajenos, independencia de accesos y servicios, y qué riesgo futuro queda abierto si no se documenta. No lo reduzcas a contrato: mirá la relación entre inversión, titularidad, familia y protección futura.",
    "poder": "Plano poder: identifica fuerzas de asimetria, presion, dependencia, autoridad informal, margen de negociacion y capacidad de esperar.",
    "genero_machismo": "Plano genero/poder: identifica fuerzas como feminismo, Ley Micaela, sensibilidad social ante asimetrias, machismo o autoridad naturalizada. Lee el interes propio: trato justo, equilibrio y reduccion de abuso.",
    "maduracion": "Plano maduracion: identifica si una fuerza esta madura, parada, desplegandose o si conviene esperar activamente y observar indicios.",
    "inteligencia_artificial": "Plano tecnologico/IA: identifica fuerzas como inteligencia artificial, automatizacion, informacion accesible e investigacion asistida. Lee el interes propio: ventaja competitiva, mejor investigacion, produccion o venta.",
    "tecnologica": "Plano tecnologico: identifica fuerzas tecnologicas disponibles o emergentes, especialmente IA, automatizacion, datos y herramientas. Lee como aprovecharlas sin confundir recurso auxiliar con condicion necesaria.",
    "operativa": "Plano operativo/material: identifica fuerzas de implementacion concreta: espacio, equipamiento, servicios, seguridad, tiempos, costos de adecuacion y continuidad de la operacion.",
    "simbolica": "Plano simbolico/reputacional: identifica fuerzas de confianza, promesa al cliente, reputacion, posicionamiento y efectos de imagen que pueden abrir o cerrar margen.",
}
# Rótulos de pantalla, correlativos. Se calculan al mostrar: lo guardado conserva el proveedor y el modelo.
PROVIDER_LABELS = {"openai": "IA 1", "claude": "IA 2", "gemini": "IA 3", "local": "IA 4"}
INTEGRATOR_PROVIDER = "openai"
PROMPT_VERSION = "rizoma-mvp-2026-08-01"
DOCTRINE = (
    "despleg.ar trabaja desde potencial de situacion: no parte de un objetivo fijo ni de una lista de pros y contras. "
    "Primero evalua la situacion viva: actores concretos, condiciones, indicios, fuerzas en renovacion, relaciones y datos faltantes. "
    "Una capa es un plano estrategico de lectura, no un nodo ni un tema suelto: dentro de cada plano hay una fuerza en movimiento, manifestaciones concretas, un interes propio, condiciones para aprovecharla y movimientos minimos posibles. "
    "Luego ayuda a desarrollar el potencial: crear condiciones, investigar, avivar o atenuar fuerzas, encontrar recursos disponibles y conexiones aprovechables. "
    "Finalmente orienta el aprovechamiento: actuar minimo, esperar maduracion, confirmar datos o intervenir de manera indirecta, sin forzar, sin alto costo y sin cerrar antes de tiempo. "
    "Los intereses no son una etapa aislada: atraviesan toda la lectura como beneficio posible, conveniencia o recurso que la situacion permite descubrir."
)
