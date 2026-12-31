# Desplegar

Constructor de contexto para situaciones vivas. Es un desarrollo personal de su autor.

**Es un prototipo.** No tiene validación con usuarios. Leé la sección [Límites](#límites)
antes de instalarlo.

## Responsabilidad sobre los datos

Quien descarga, instala o usa este programa por su cuenta, sea una persona o una institución, es
responsable de su instalación, de los datos personales que trate y de cumplir las normas de su país. El
autor no opera esas instalaciones, no accede a sus datos ni responde por ellas.

El autor solo opera el sitio web [despleg.ar](https://despleg.ar), y los
datos de ese sitio se tratan según su [aviso de privacidad](https://despleg.ar/privacidad).

El servicio del sitio web despleg.ar se ofrece hoy en América Latina. Todavía no se ofrece en la Unión
Europea, el resto de Europa ni Estados Unidos. El código es abierto y se puede descargar desde cualquier
lugar.

## Para qué sirve

Ayuda a construir el contexto de una situación a partir de un relato abierto, y a revisarlo
cuando cambia: actores, relaciones, fuerzas, preguntas y movimientos posibles, leídos desde
distintos planos. Las lecturas las proponen modelos de IA y necesitan revisión humana. La
herramienta no decide ni acuerda por nadie: en un equipo, puede registrar la decisión que toman
las personas.

Incluye:

- situaciones con lecturas por plano e integración, mapa y exportación;
- cuentas individuales y espacio de equipo con lecturas independientes;
- registro opcional de la decisión del equipo (por qué, qué se descartó, desacuerdos a la vista,
  quién responde y cuándo volver) y reconstrucción posterior, cada persona por separado y sin IA;
- funciones opcionales, apagadas por defecto: conexiones entre situaciones (propias y de
  equipo), vínculos entre aportes de distintas personas y documentos de marco institucional;
- página de privacidad (`/privacidad`), rótulo de contenido generado por IA, descarga de los
  datos propios y borrado de la cuenta;
- una demostración estática con un caso ficticio (`demo/publico/`), que no llama a ningún
  proveedor.

## Requisitos

- Python 3.12
- PostgreSQL 15
- Al menos una clave de OpenAI, Anthropic o Google, o un motor compatible con Ollama.
  El dictado por audio usa OpenAI.

Se desarrolló y se probó en Linux. No se probó en Windows ni en macOS.

## Instalación

```bash
git clone https://github.com/maxiperez1981/despleg.ar.git desplegar
cd desplegar
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

createdb desplegar
cp .env.example .env    # y completalo
```

Las tablas se crean solas en el primer arranque. `postgres_schema.sql` queda como referencia.

Para probarlo en tu máquina, poné `DESPLEGAR_ENV=development` en `.env` (sin eso la cookie de
sesión exige HTTPS y no vas a poder ingresar por `http://`) y arrancá así:

```bash
gunicorn app:app --bind 127.0.0.1:6130
```

En un servidor: `DESPLEGAR_ENV=production`, gunicorn escuchando solo en `127.0.0.1` y un proxy
con HTTPS delante (por ejemplo nginx), que envíe la cabecera `X-Real-IP`. Con varios procesos:

```bash
gunicorn app:app --bind 127.0.0.1:6130 --workers 2 --threads 4 --timeout 240
```

**No uses `python app.py` en un equipo accesible desde la red.** Escucha en todas las
interfaces y, si `DESPLEGAR_ENV` no es `production`, deja encendido el depurador de Flask.

## Variables

| Variable | Para qué |
|---|---|
| `DESPLEGAR_ENV` | `production` exige cookie segura y rechaza las claves por defecto del código |
| `FLASK_SECRET_KEY` | firma de las sesiones |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | cuenta de administración |
| `DATABASE_URL`, `POSTGRES_REQUIRED` | conexión a PostgreSQL |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | proveedor OpenAI |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | proveedor Anthropic |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | proveedor Google |
| `OLLAMA_BASE_URL`, `OLLAMA_TIMEOUT` | motor propio compatible con Ollama |
| `OLLAMA_API_KEY`, `OLLAMA_MODEL` | reservadas; hoy sin efecto |
| `DISABLED_AI_PROVIDERS` | proveedores apagados, separados por coma |
| `AI_DAILY_CALL_LIMIT`, `AI_DAILY_TRANSCRIPTION_LIMIT` | topes diarios por cuenta |
| `PRIVACY_RESPONSIBLE` | responsable del tratamiento que muestra la página de privacidad |
| `PRIVACY_CONTACT` | correo de contacto que muestra la página de privacidad |
| `PORT` | de referencia; el puerto real se define al arrancar gunicorn |

## Pruebas

```bash
pip install -r requirements-dev.txt
createdb desplegar_test
DATABASE_URL=postgresql://user:password@127.0.0.1:5432/desplegar_test pytest
```

- Las pruebas de base de datos se saltean si el nombre de la base no termina en `_test`.
  **Borran y crean datos: nunca apuntes a una base real.**
- La prueba de recorrido de la demostración se saltea si no hay un ejecutable
  `chromium-browser`.
- No llaman a ningún proveedor de IA. Para que no tomen claves reales, corré las pruebas en una
  copia sin archivo `.env`.

## Límites

Sobre el producto:

- Es un prototipo. No hubo validación con usuarios ni evaluación de la calidad de las lecturas.
- Las respuestas de los modelos pueden ser falsas, incompletas o sesgadas.
- La interfaz está solo en castellano.

Sobre privacidad:

- Lo que se escribe y se analiza **se envía a los proveedores de IA configurados**, bajo sus
  condiciones.
- La base guarda el contenido sin cifrar. Quien administra el servidor o la base puede leerlo.
- Antes de enviar texto a un proveedor se ocultan correos, teléfonos y documentos de Argentina y
  España reconocibles por su formato. No es anonimización: nombres, direcciones y demás detalles
  se envían tal cual, igual que el audio dictado.
- Cada persona puede descargar sus datos y borrar su cuenta. No hay borrado automático ni un
  plazo de retención para las copias de seguridad.
- No cargues datos personales, de salud, información reservada ni situaciones identificables.
- Quien instala su propia copia responde por los datos que se carguen en ella. Antes de usarla,
  completá `PRIVACY_RESPONSIBLE` y `PRIVACY_CONTACT` y revisá
  `templates/privacidad.html`: los plazos de registros y copias que describe son los del sitio original. La página no indica base legal; revisala con alguien que sepa de protección de datos.

Sobre autenticación:

- Las cuentas las crea la administración; no hay registro propio ni recuperación de contraseña
  por correo.
- No hay segundo factor ni ingreso con un proveedor externo.
- La administración puede restablecer la contraseña de cualquier cuenta y, por lo tanto, entrar
  como esa persona.
- La contraseña de administración se define en el entorno; no se le exige un largo mínimo y el
  valor de ejemplo `change-me` no se rechaza.
- El límite de intentos de ingreso confía en la cabecera `X-Real-IP` cuando la conexión llega
  desde `127.0.0.1`: depende de que el proxy la fije.
- La aplicación no envía `Content-Security-Policy` ni `Strict-Transport-Security`.

Sobre claves:

- Las claves de los proveedores van en texto plano en `.env` o en el entorno. No hay gestor de
  secretos ni rotación. Protegé el archivo (`chmod 600`).
- Los topes diarios son por cuenta y no reemplazan un límite de gasto en cada proveedor.
- Si el código no encuentra `FLASK_SECRET_KEY` o `ADMIN_PASSWORD` y `DESPLEGAR_ENV` no es
  `production`, usa valores por defecto conocidos.

Para avisar de una falla: [SECURITY.md](SECURITY.md).

## Licencia

- **Código y pruebas:** [MIT](LICENSE).
- **Textos** (documentación, página de presentación y demostración):
  [CC BY 4.0](LICENSE-TEXTOS.md).

Las bibliotecas de terceros están en [TERCEROS.md](TERCEROS.md).
