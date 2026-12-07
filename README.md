# pdf-to-md-bdc

Conversor modular en Python (`pdf_to_md`) para transformar documentos PDF heterogéneos en archivos Markdown limpios con *front matter* YAML determinista, optimizado para ejecución **CPU-only** en **Google Colab** sobre **Google Drive** y consumo en pipelines IA/LLM (NotebookLM, Claude, Antigravity, RAG).

## Características

- **Motor desacoplado (`PdfPlumberExtractor`):** extracción página por página con detección de tablas sin duplicar texto en el cuerpo e inferencia de encabezados por tamaño de fuente.
- **Limpieza determinista:** unión de saltos huérfanos y palabras cortadas, eliminación de numeración de página aislada y cabeceras/pies repetitivos en documentos de 3+ páginas.
- **Ingesta dual sobre un núcleo único:**
  - **Modo lote (`batch`):** escaneo recursivo por carpetas, inferencia automática de categoría e idempotencia por `sha256` (`manifest.json`).
  - **Modo individual (`drag_and_drop`):** carga interactiva desde Colab con formulario `#@param`, respaldo opcional del PDF y descarga opcional del `.md`.
- **Tolerancia a fallos:** PDFs escaneados sin texto (`no_text_layer`) no generan `.md` vacíos y archivos corruptos quedan registrados sin detener el lote.

## Estructura en Google Drive

```text
/MyDrive/BDC_Markdown/
├── 01_input_pdfs/
│   ├── estudio/
│   ├── itsm_itam/
│   └── general/
├── 02_output_md/
├── 03_control/
│   ├── manifest.json
│   └── execution.log
└── 04_uploads_backup/
```

## Uso en Google Colab

Abrí `Colab Notebooks/run_colab.ipynb` en Google Drive y ejecutá las celdas en orden:

1. Montar Google Drive y definir rutas base.
2. Clonar/actualizar este repositorio (`https://github.com/ignaciorevainera/pdf-to-md-bdc.git`) e instalar el paquete.
3. **Opción A:** ejecutar el procesamiento por lotes sobre `01_input_pdfs/`.
4. **Opción B:** subir uno o varios PDFs individuales con categoría, tags, respaldo y descarga opcional.
5. Desconectar el runtime (`runtime.unassign()`).

## Uso local y pruebas

```bash
pip install -e ".[dev]"
pytest -v
```

### CLI

```bash
python -m pdf_to_md.pipeline --input-dir ./01_input_pdfs --output-dir ./02_output_md --state-dir ./03_control
python -m pdf_to_md.pipeline --input-file ./archivo.pdf --output-dir ./02_output_md --state-dir ./03_control --category estudio --tags redes,apuntes
```

### Interfaz Web (Gradio)

Instalación y ejecución local:

```bash
pip install -e ".[ui]"
pdf-to-md-ui
# o bien:
python -m pdf_to_md.web_ui
```

En Google Colab, usá la celda opcional al final de `notebooks/run_colab.ipynb` para instalar `.[ui]` y lanzar la interfaz con enlace público (`--share`):

```bash
python -m pdf_to_md.web_ui --share
```
