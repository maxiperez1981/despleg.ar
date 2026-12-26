"""Esquema relacional de PostgreSQL para despleg.ar."""
PG_SCHEMA = r"""
create table if not exists usuarios (
  id text primary key,
  email text unique,
  username text unique not null,
  password_hash text not null,
  role text not null default 'user',
  created_at timestamptz not null default now(),
  last_login_at timestamptz,
  is_active boolean not null default true
);

alter table usuarios add column if not exists session_version integer not null default 0;

create table if not exists casos (
  id text primary key,
  user_id text references usuarios(id),
  title text not null,
  relato_original text not null default '',
  relato_anonimizado text,
  estado text not null default 'viva',
  indice_madurez integer not null default 0,
  maturity_label text,
  metadata jsonb not null default '{}'::jsonb,
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table casos add column if not exists revision bigint not null default 0;

create table if not exists frameworks (
  id text primary key,
  name text not null,
  version text not null,
  description text,
  configuration jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(id, version)
);

create table if not exists analysis_readings (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  framework_id text not null,
  framework_version text not null,
  title text,
  status text not null default 'no_iniciada',
  prompt_version text,
  maturation_state text,
  minimum_next_step text,
  decantation jsonb not null default '{}'::jsonb,
  traceability jsonb not null default '{}'::jsonb,
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists anonimization_maps (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  original_value text not null,
  replacement_value text not null,
  entity_type text not null,
  confidence numeric,
  source text not null default 'local',
  created_at timestamptz not null default now(),
  unique(caso_id, original_value, replacement_value)
);

create table if not exists entradas (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  raw_text text not null,
  anonymized_text text,
  assistant_text text,
  change_summary text,
  entry_type text not null,
  extracted_changes jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists actores (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  label text not null,
  actor_type text not null,
  description text,
  anonymized_label text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists nodos_mapa (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  actor_id text references actores(id),
  label text not null,
  node_type text not null,
  content text,
  state text,
  motor_ia_origen text,
  source_entry_id text,
  visible boolean not null default true,
  confidence numeric,
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists conexiones_mapa (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  source_node_id text not null references nodos_mapa(id) on delete cascade,
  target_node_id text not null references nodos_mapa(id) on delete cascade,
  relation_type text not null,
  description text,
  state text,
  confidence numeric,
  motor_ia_origen text,
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  check (source_node_id <> target_node_id)
);

create table if not exists caminos_relacionales (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  sequence integer not null,
  source_node_id text references nodos_mapa(id) on delete cascade,
  target_node_id text references nodos_mapa(id) on delete cascade,
  via_node_ids jsonb not null default '[]'::jsonb,
  relation_chain text not null,
  path_text text not null,
  score numeric not null default 0,
  generated_by text not null default 'postgres',
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique(caso_id, sequence)
);

create table if not exists confluencias_relacionales (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  sequence integer not null,
  node_a_id text references nodos_mapa(id) on delete cascade,
  node_b_id text references nodos_mapa(id) on delete cascade,
  meeting_node_id text references nodos_mapa(id) on delete cascade,
  description text not null,
  score numeric not null default 0,
  generated_by text not null default 'postgres',
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique(caso_id, sequence)
);

create table if not exists ai_runs (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  entry_id text,
  provider text not null,
  lens_type text not null,
  prompt_version text not null,
  input_anonymized jsonb not null default '{}'::jsonb,
  output jsonb not null default '{}'::jsonb,
  raw_response text,
  fallback_used boolean not null default false,
  error text,
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

alter table ai_runs add column if not exists reading_id text;
alter table ai_runs add column if not exists framework_id text;
alter table ai_runs add column if not exists framework_version text;
alter table ai_runs add column if not exists model text;
alter table ai_runs add column if not exists role text;

create table if not exists posturas (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  actor_id text references actores(id),
  ai_run_id text references ai_runs(id),
  postura text not null,
  interes text,
  evidencia text,
  confidence numeric,
  created_at timestamptz not null default now()
);

create table if not exists afirmaciones (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  subject_node_id text references nodos_mapa(id),
  relation_id text references conexiones_mapa(id),
  element text,
  statement text not null,
  epistemic_category text not null check (epistemic_category in ('declaracion_persona','inferencia_ia','dato_documentado','evidencia_externa','supuesto','condicion','pregunta_abierta','evidence','assumption','hypothesis','condition','missing','unknown')),
  evidence_source text,
  confidence numeric,
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists fuerzas (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  label text not null,
  layer text,
  role text,
  direction text,
  intensity numeric,
  strengthens_if text,
  weakens_if text,
  evidence text,
  ai_run_id text references ai_runs(id),
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists movimientos_minimos (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  label text not null,
  purpose text,
  information_generated text,
  cost_score integer check (cost_score between 1 and 5),
  time_score integer check (time_score between 1 and 5),
  risk_score integer check (risk_score between 1 and 5),
  reversibility_score integer check (reversibility_score between 1 and 5),
  status text not null default 'disponible',
  evidence_generated text,
  ai_run_id text references ai_runs(id),
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table fuerzas add column if not exists reading_id text;
alter table movimientos_minimos add column if not exists reading_id text;

create table if not exists evolucion_temporal (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  entry_id text,
  stage_label text not null,
  before_text text,
  after_text text,
  consequence text,
  raw_json jsonb not null default '{}'::jsonb,
  happened_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists ai_process_steps (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  ai_run_id text references ai_runs(id),
  sequence integer not null,
  agent_label text not null,
  action text not null,
  adds text,
  handoff text,
  raw_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  unique(caso_id, sequence)
);

create table if not exists exportaciones (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  export_type text not null,
  content text not null,
  anonymized boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists rate_limit (
  id text primary key,
  user_id text references usuarios(id),
  ip_hash text,
  route text not null,
  window_start timestamptz not null default now(),
  hits integer not null default 1
);

create index if not exists idx_casos_user_updated on casos(user_id, updated_at desc);
create index if not exists idx_analysis_readings_caso on analysis_readings(caso_id, updated_at desc);
create index if not exists idx_analysis_readings_framework on analysis_readings(framework_id, framework_version);
create index if not exists idx_ai_runs_reading on ai_runs(reading_id);
create index if not exists idx_entradas_caso_created on entradas(caso_id, created_at);
create index if not exists idx_nodos_caso_type on nodos_mapa(caso_id, node_type);
create index if not exists idx_conexiones_caso_source_target on conexiones_mapa(caso_id, source_node_id, target_node_id);
create index if not exists idx_caminos_caso_score on caminos_relacionales(caso_id, score desc);
create index if not exists idx_confluencias_caso_score on confluencias_relacionales(caso_id, score desc);
create index if not exists idx_afirmaciones_caso_category on afirmaciones(caso_id, epistemic_category);
create index if not exists idx_fuerzas_caso on fuerzas(caso_id);
create index if not exists idx_movimientos_caso_status on movimientos_minimos(caso_id, status);
create index if not exists idx_ai_runs_caso_provider_lens on ai_runs(caso_id, provider, lens_type);
create index if not exists idx_rate_limit_key on rate_limit(ip_hash, route, window_start);

create table if not exists equipos (
  id text primary key,
  nombre text not null,
  tema text not null default '',
  creado_por text not null references usuarios(id),
  amplitud_acordada text not null default '',
  amplitud_acordada_en timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists equipo_miembros (
  equipo_id text not null references equipos(id) on delete cascade,
  user_id text not null references usuarios(id),
  rol text not null default 'participante' check (rol in ('coordinacion','participante')),
  caso_id text references casos(id) on delete set null,
  joined_at timestamptz not null default now(),
  primary key (equipo_id, user_id)
);

create table if not exists equipo_encuadres (
  equipo_id text not null references equipos(id) on delete cascade,
  user_id text not null references usuarios(id),
  encuadre_privado text not null default '',
  amplitud text not null check (amplitud in ('estrecho','amplio')),
  porque text not null,
  amplitud_inicial text not null,
  porque_inicial text not null,
  published_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  primary key (equipo_id, user_id)
);

create table if not exists equipo_aportes (
  id text primary key,
  equipo_id text not null references equipos(id) on delete cascade,
  user_id text not null references usuarios(id),
  texto text not null,
  categoria text not null,
  fuente text not null default '',
  visibilidad text not null default 'equipo' check (visibilidad in ('equipo','coordinacion')),
  desde_situacion boolean not null default false,
  created_at timestamptz not null default now(),
  retirado_at timestamptz
);

create table if not exists equipo_posturas (
  aporte_id text not null references equipo_aportes(id) on delete cascade,
  user_id text not null references usuarios(id),
  postura text not null check (postura in ('coincide','difiere','no_se')),
  nota text not null default '',
  updated_at timestamptz not null default now(),
  primary key (aporte_id, user_id)
);

create table if not exists equipo_lecturas (
  equipo_id text not null references equipos(id) on delete cascade,
  user_id text not null references usuarios(id),
  interpretacion text not null,
  descartado text not null default '',
  incierto text not null default '',
  interpretacion_inicial text not null,
  published_at timestamptz not null default now(),
  revisada_at timestamptz,
  revisada_tras_ver_otras boolean not null default false,
  primary key (equipo_id, user_id)
);

create table if not exists equipo_registro (
  id bigserial primary key,
  equipo_id text not null references equipos(id) on delete cascade,
  actor_id text not null references usuarios(id),
  detalle text not null,
  created_at timestamptz not null default now()
);
"""

# Conexiones entre casos: tablas nuevas, no modifican las existentes.
PG_SCHEMA += r"""
create table if not exists conexion_casos (
  caso_id text primary key references casos(id) on delete cascade,
  user_id text not null references usuarios(id),
  activa boolean not null default false,
  actualizada_en timestamptz not null default now()
);

create table if not exists conexion_equipo (
  caso_id text not null references casos(id) on delete cascade,
  equipo_id text not null references equipos(id) on delete cascade,
  user_id text not null references usuarios(id),
  visibilidad text not null check (visibilidad in ('equipo','coordinacion')),
  nombre text not null default '',
  confirmados jsonb not null default '{}'::jsonb,
  activada_en timestamptz not null default now(),
  primary key (caso_id, equipo_id)
);

create table if not exists conexion_elementos (
  caso_id text not null references casos(id) on delete cascade,
  clave text not null,
  excluido boolean not null default false,
  clase text not null default '',
  fuente text not null default '',
  primary key (caso_id, clave)
);

create table if not exists conexion_afirmaciones (
  id text primary key,
  caso_id text not null references casos(id) on delete cascade,
  texto text not null,
  clase text not null,
  fuente text not null default '',
  created_at timestamptz not null default now()
);

create table if not exists conexiones (
  id text primary key,
  equipo_id text references equipos(id) on delete cascade,
  a_caso text not null references casos(id) on delete cascade,
  a_clave text not null,
  a_huella text not null,
  b_caso text not null references casos(id) on delete cascade,
  b_clave text not null,
  b_huella text not null,
  tipo text not null check (tipo in ('coincide','difiere','repite')),
  origen text not null check (origen in ('persona','ia')),
  creada_por text not null references usuarios(id),
  proveedor text not null default '',
  created_at timestamptz not null default now()
);
create unique index if not exists idx_conexiones_par on conexiones (coalesce(equipo_id, ''), a_caso, a_clave, b_caso, b_clave);

create table if not exists conexion_revisiones (
  conexion_id text not null references conexiones(id) on delete cascade,
  user_id text not null references usuarios(id),
  veredicto text not null check (veredicto in ('correcto','incorrecto','no_se')),
  nota text not null default '',
  updated_at timestamptz not null default now(),
  primary key (conexion_id, user_id)
);

create table if not exists conexion_registro (
  id bigserial primary key,
  user_id text not null references usuarios(id),
  caso_id text not null,
  equipo_id text,
  accion text not null,
  created_at timestamptz not null default now()
);

alter table conexiones add column if not exists modelo text not null default '';

create table if not exists conexion_pedidos (
  id bigserial primary key,
  user_id text not null references usuarios(id),
  created_at timestamptz not null default now()
);
"""

# Vínculos propuestos por IA dentro del equipo y consentimiento de cada persona.
PG_SCHEMA += r"""
create table if not exists ia_funcion_equipo (
  equipo_id text not null references equipos(id) on delete cascade,
  funcion text not null check (funcion in ('vinculos','marco')),
  habilitada boolean not null default false,
  actualizada_en timestamptz not null default now(),
  primary key (equipo_id, funcion)
);

create table if not exists ia_consentimiento (
  equipo_id text not null references equipos(id) on delete cascade,
  user_id text not null references usuarios(id),
  funcion text not null check (funcion in ('vinculos','marco')),
  created_at timestamptz not null default now(),
  primary key (equipo_id, user_id, funcion)
);

create table if not exists vinculos (
  id text primary key,
  equipo_id text not null references equipos(id) on delete cascade,
  a_item text not null,
  a_user text not null references usuarios(id),
  a_huella text not null,
  b_item text not null,
  b_user text not null references usuarios(id),
  b_huella text not null,
  tipo text not null check (tipo in ('complementa','contradice','mismo')),
  proveedor text not null,
  modelo text not null default '',
  pedido_por text not null references usuarios(id),
  created_at timestamptz not null default now(),
  borrado_en timestamptz
);
create unique index if not exists idx_vinculos_par on vinculos (equipo_id, a_item, b_item);

create table if not exists vinculo_revisiones (
  vinculo_id text not null references vinculos(id) on delete cascade,
  user_id text not null references usuarios(id),
  veredicto text not null check (veredicto in ('correcto','incorrecto','no_se')),
  nota text not null default '',
  updated_at timestamptz not null default now(),
  primary key (vinculo_id, user_id)
);
"""

# Marco institucional: documentos separados de las situaciones.
PG_SCHEMA += r"""
create table if not exists marco_documentos (
  id text primary key,
  nombre text not null,
  version integer not null default 1,
  reemplaza_a text references marco_documentos(id) on delete set null,
  reemplazado boolean not null default false,
  cargado_por text not null references usuarios(id),
  cargado_en timestamptz not null default now(),
  vigencia text not null default '',
  visibilidad text not null default 'personal' check (visibilidad in ('personal','institucion')),
  no_enviar boolean not null default false
);

create table if not exists marco_secciones (
  documento_id text not null references marco_documentos(id) on delete cascade,
  n integer not null,
  titulo text not null,
  texto text not null,
  primary key (documento_id, n)
);

create table if not exists marco_activaciones (
  documento_id text not null references marco_documentos(id) on delete cascade,
  caso_id text references casos(id) on delete cascade,
  equipo_id text references equipos(id) on delete cascade,
  user_id text not null references usuarios(id),
  created_at timestamptz not null default now(),
  check ((caso_id is null) <> (equipo_id is null))
);
create unique index if not exists idx_marco_activacion on marco_activaciones (coalesce(caso_id,''), coalesce(equipo_id,''), documento_id);

create table if not exists marco_hallazgos (
  id text primary key,
  documento_id text not null references marco_documentos(id) on delete cascade,
  seccion integer not null,
  caso_id text references casos(id) on delete cascade,
  equipo_id text references equipos(id) on delete cascade,
  tipo text not null check (tipo in ('dato','tension')),
  cita text not null default '',
  item_clave text not null default '',
  item_huella text not null default '',
  origen text not null check (origen in ('persona','ia')),
  creada_por text not null references usuarios(id),
  proveedor text not null default '',
  modelo text not null default '',
  created_at timestamptz not null default now(),
  borrado_en timestamptz,
  aporte_id text,
  check ((caso_id is null) <> (equipo_id is null))
);
create unique index if not exists idx_marco_hallazgo on marco_hallazgos (coalesce(caso_id,''), coalesce(equipo_id,''), documento_id, seccion, tipo, item_clave, item_huella, md5(cita));

create table if not exists marco_registro (
  id bigserial primary key,
  user_id text not null references usuarios(id),
  documento_id text not null,
  caso_id text,
  equipo_id text,
  accion text not null,
  created_at timestamptz not null default now()
);

create table if not exists marco_revisiones (
  hallazgo_id text not null references marco_hallazgos(id) on delete cascade,
  user_id text not null references usuarios(id),
  veredicto text not null check (veredicto in ('correcto','incorrecto','no_se')),
  nota text not null default '',
  updated_at timestamptz not null default now(),
  primary key (hallazgo_id, user_id)
);
"""

# Decisión del equipo, cómo siguió y reconstrucción. Sin IA.
PG_SCHEMA += r"""
create table if not exists equipo_decision_funcion (
  equipo_id text primary key references equipos(id) on delete cascade,
  habilitada boolean not null default false
);

create table if not exists equipo_decisiones (
  id bigserial primary key,
  equipo_id text not null references equipos(id) on delete cascade,
  version integer not null,
  registrada_por text not null references usuarios(id),
  salida text not null check (salida in ('decidir','verificar','no_decidir')),
  que text not null,
  porque text not null,
  descartado text not null default '',
  abierto text not null default '',
  responsable_id text not null references usuarios(id),
  volver_el date not null,
  desacuerdos jsonb not null default '[]'::jsonb,
  lecturas integer not null,
  integrantes integer not null,
  created_at timestamptz not null default now(),
  unique (equipo_id, version)
);

create table if not exists equipo_decision_notas (
  id bigserial primary key,
  equipo_id text not null references equipos(id) on delete cascade,
  user_id text not null references usuarios(id),
  version integer not null,
  tipo text not null check (tipo in ('objecion','seguimiento')),
  texto text not null,
  created_at timestamptz not null default now()
);

create table if not exists equipo_rebuild (
  id bigserial primary key,
  equipo_id text not null references equipos(id) on delete cascade,
  version integer not null,
  participantes jsonb not null,
  abierta_en timestamptz not null default now(),
  cerrada_en timestamptz
);
create unique index if not exists idx_rebuild_abierta on equipo_rebuild (equipo_id) where cerrada_en is null;

create table if not exists equipo_rebuild_respuestas (
  ronda_id bigint not null references equipo_rebuild(id) on delete cascade,
  user_id text not null references usuarios(id),
  porque text not null,
  descartado text not null default '',
  desacuerdo text not null default '',
  created_at timestamptz not null default now(),
  primary key (ronda_id, user_id)
);
"""
