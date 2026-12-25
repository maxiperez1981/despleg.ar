# Terceros

Las bibliotecas no van incluidas en este repositorio: `pip` las descarga al instalar.
Las licencias salen de los metadatos de cada paquete instalado el día de la prueba.

## Pedidas en requirements.txt

| Biblioteca | Versión probada | Licencia |
|---|---|---|
| anthropic | 0.49.0 | MIT |
| Flask | 3.0.3 | BSD |
| google-genai | 1.47.0 | Apache-2.0 |
| gunicorn | 23.0.0 | MIT |
| openai | 1.88.0 | Apache-2.0 |
| pdfminer.six | 20251230 | MIT |
| psycopg2-binary | 2.9.12 | LGPL con excepciones |
| python-docx | 1.1.2 | MIT |
| python-dotenv | 1.0.1 | BSD (3 cláusulas) |
| Werkzeug | 3.1.8 | BSD-3-Clause |

## Instaladas como dependencias

| Biblioteca | Versión probada | Licencia |
|---|---|---|
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| blinker | 1.9.0 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| distro | 1.9.0 | Apache-2.0 |
| google-auth | 2.63.7 | Apache-2.0 |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.22 | BSD-3-Clause |
| itsdangerous | 2.2.0 | BSD |
| Jinja2 | 3.1.6 | BSD |
| jiter | 0.21.0 | MIT |
| lxml | 6.2.1 | BSD-3-Clause |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pyasn1 | 0.6.5 | BSD-2-Clause |
| pyasn1_modules | 0.4.2 | BSD |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| requests | 2.34.2 | Apache-2.0 |
| sniffio | 1.3.1 | MIT o Apache-2.0 |
| tenacity | 9.1.4 | Apache-2.0 |
| tqdm | 4.70.2 | MPL-2.0 AND MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.1 | MIT |
| websockets | 15.0.1 | BSD (3 cláusulas) |

Para las pruebas se usa además pytest (MIT).

## Archivos del repositorio

- `static/`, `templates/` y `demo/`: no se encontraron bibliotecas, tipografías, íconos ni
  imágenes de terceros, ni cargas desde CDN. Las hojas de estilo nombran tipografías del
  sistema (Inter, Georgia, Segoe UI) sin incluirlas.
- `demo/ejemplos.json` y `demo/publico/datos.js` contienen textos generados por modelos de
  OpenAI, Anthropic y Google sobre un caso ficticio.
