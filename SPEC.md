# Diseño Técnico: Conversor Modular de PDF a Markdown (`pdf-to-md-bdc`)

## 1. Propósito y Contexto (*Intent & Why*)

Construir un paquete modular en Python (`pdf_to_md`), versionado en GitHub (repositorio público) y ejecutable en **Google Colab (CPU estándar)** sobre **Google Drive**, que convierta documentos PDF heterogéneos (apuntes de estudio, manuales técnicos, procedimientos de *Inventory Asset* / *Service Management*, bibliografía) en archivos Markdown (`.md`) limpios con *front matter* YAML determinista.

**Consumidor principal:** herramientas de IA / LLM (NotebookLM, Claude, Antigravity, pipelines RAG). Esto determina las prioridades de calidad:
- Orden de lectura fiel y encabezados jerárquicos reales (`#`, `##`, `###`) para buen *chunking*.
- Tablas Markdown bien formadas sin duplicar su texto en el cuerpo del documento.
- Eliminación determinista de ruido (cabeceras/pies repetitivos, números de página aislados, saltos de línea rotos).
- No contaminar la base de conocimiento (`02_output_md/`) con archivos `.md` vacíos provenientes de PDFs escaneados.

---

## 2. Objetivos, No-Objetivos y Anti-Objetivos

### Objetivos (*Goals*)
- Un único motor de procesamiento compartido por dos modos de ingesta:
  1. **Modo Lote (`batch`):** escaneo recursivo de `/MyDrive/BDC_Markdown/01_input_pdfs/`, inferencia automática de categoría, replicación de subcarpetas y control de idempotencia vía SHA-256 (`manifest.json`).
  2. **Modo Individual (`drag_and_drop`):** carga interactiva desde Google Colab (Celda 4 con formulario nativo `#@param` + `google.colab.files.upload()`) para uno o varios PDFs puntuales con categoría/tags opcionales, respaldo opcional del PDF en Drive y descarga opcional del `.md`.
- Extracción agnóstica al dominio detrás de una interfaz de adaptador (`PDFExtractor`) implementada con `pdfplumber`.
- Tolerancia a fallos: PDFs corruptos, ilegibles o escaneados sin texto no interrumpen un lote; quedan registrados en `manifest.json` y `execution.log`.
- Suite de pruebas automatizadas con `pytest` ejecutable 100% offline y sin GPU.
- Puesta en marcha completa:
  - Repositorio local en `C:\Users\Ignacio Revainera\.gemini\antigravity\scratch\pdf-to-md-bdc`.
  - Repositorio público en GitHub (`pdf-to-md-bdc`).
  - Estructura inicial en Google Drive (`/MyDrive/BDC_Markdown/...`).
  - Actualización y renombrado del notebook existente en Drive (`Colab Notebooks/Untitled0.ipynb` → `run_colab.ipynb`).

### No-Objetivos (*Non-Goals*)
- OCR sobre PDFs escaneados (fuera de alcance en esta versión).
- Modelos pesados de visión/layout en CPU o GPU (Docling, Marker, etc.).
- Extracción de imágenes embebidas o generación de descripciones con LLMs/APIs externas.
- Alojar servicios web locales o remotos.
- Versionar PDFs reales, `.md` generados o logs dentro de Git.

### Anti-Objetivos (*Anti-Goals*)
- Duplicar texto de tablas fuera de los bloques Markdown de tabla.
- Generar archivos `.md` vacíos o *stubs* para PDFs escaneados sin capa de texto.
- Poner lógica de extracción, limpieza o estado dentro de las celdas de `run_colab.ipynb`.
- Exigir tokens/Colab Secrets para descargar código genérico en Colab.
- Sobrescribir silenciosamente un documento distinto cuando hay colisión de nombre.

---

## 3. Restricciones (*Constraints*)

- **Costo cero y ecosistema Google:** solo Google Antigravity, Google Colab (CPU estándar), Google Drive y GitHub público.
- **Licencias permisivas:** dependencias compatibles con uso personal y laboral (MIT/BSD/Apache; evitar licencias copyleft estrictas como AGPL/`PyMuPDF`).
- **Compatibilidad de Python:** código compatible con Python 3.10+ (Colab usa 3.11/3.12; máquina local tiene Python 3.14.6).
- **Desacoplamiento:** toda la lógica de negocio y el flujo de carga viven en `src/pdf_to_md/`; el notebook es un orquestador ligero de 5 celdas.

---

## 4. Enfoques Evaluados (*Approaches*)

### 4.1 Motor de extracción (`extractor.py`)
| Opción | Trade-offs | Decisión |
| :--- | :--- | :--- |
| **`pdfplumber` por página detrás de adaptador (MIT)** | Liviano en CPU; `find_tables()` con exclusión por *bounding box* evita duplicar texto y mantiene orden vertical exacto; tamaños de fuente permiten inferir `#`/`##`/`###`; mide `page_count` y `has_text_layer` en una sola pasada. | **Elegida** |
| `markitdown` + `pdfplumber` | `markitdown` (`pdfminer`) devuelve un string plano sin coordenadas ni títulos fiables; inyectar tablas de `pdfplumber` encima rompe el orden o duplica contenido. | Descartada |
| `docling` (MIT) | Máxima fidelidad en PDFs complejos/multi-columna, pero descarga modelos pesados en cada sesión efímera de Colab y es lento en CPU estándar. | Descartada |

### 4.2 Sincronización de código hacia Colab
| Opción | Trade-offs | Decisión |
| :--- | :--- | :--- |
| **Repo público en GitHub** | `git clone`/`git pull` directo sin PAT ni Colab Secrets; el paquete es genérico y nunca guarda datos del usuario. | **Elegida** |
| Repo privado + Colab Secrets | Obliga a gestionar PAT y Secrets en Colab sin beneficio práctico para un conversor genérico. | Descartada |
| Código alojado en Google Drive | Cero tokens, pero complica el flujo Git y exige copiar cambios a Drive manualmente. | Descartada |

### 4.3 Interfaz de carga individual en Colab (`colab_ui.py` + Celda 4)
| Opción | Trade-offs | Decisión |
| :--- | :--- | :--- |
| **Colab Form (`#@param`) en Celda 4 + `launch_uploader(...)` invocando `google.colab.files.upload()` directo** | Mantiene 5 celdas, UI nativa limpia en Colab, soporta múltiples PDFs pesados sin deadlock (`files.upload()` dentro de `Button.on_click` cuelga Colab) y elimina `ipywidgets` como dependencia. | **Elegida** |
| `ipywidgets` en 2 celdas (6 celdas) | Mantiene `ipywidgets` + `files.upload()`, pero añade una celda extra y una dependencia innecesaria. | Descartada |
| `ipywidgets.FileUpload` / HTML-JS bridge | `FileUpload` falla/congela con PDFs >15 MB y difiere entre v7/v8; puente JS/base64 agrega fragilidad. | Descartada |

---

## 5. Diseño Detallado

### 5.1 Estructura del Repositorio (`pdf-to-md-bdc`)
```text
pdf-to-md-bdc/
├── pyproject.toml           # Metadatos, dependencias runtime (pdfplumber, PyYAML) y dev (pytest)
├── requirements.txt         # Dependencias runtime con versiones compatibles
├── .gitignore               # Excluye .venv, __pycache__, *.pdf reales, *.md generados, logs
├── README.md                # Uso rápido local y en Colab
├── SPEC.md                  # Especificación final de referencia
├── src/
│   └── pdf_to_md/
│       ├── __init__.py
│       ├── config.py        # Dataclasses de configuración, rutas por defecto y umbrales deterministas
│       ├── extractor.py     # Protocolo PDFExtractor + PdfPlumberExtractor por página
│       ├── cleaner.py       # Reglas deterministas de normalización Markdown
│       ├── metadata.py      # Cálculo SHA-256, inferencia de título y generador YAML Front Matter
│       ├── state.py         # Persistencia atómica en manifest.json y logger en execution.log
│       ├── pipeline.py      # Orquestador core (lote e individual) + CLI (python -m pdf_to_md.pipeline)
│       └── colab_ui.py      # Orquestador de carga puntual en Colab (files.upload/download + backup + resumen)
├── tests/
│   ├── conftest.py          # Fixtures PDF sintéticos (texto+títulos, tabla, multi-página, sin texto, corrupto)
│   ├── test_extractor.py
│   ├── test_cleaner.py
│   ├── test_metadata.py
│   ├── test_state.py
│   ├── test_pipeline.py
│   └── test_colab_ui.py
└── notebooks/
    └── run_colab.ipynb      # Orquestador ligero (5 celdas) sincronizado con Drive
```

### 5.2 Estructura Persistente en Google Drive
```text
/MyDrive/BDC_Markdown/
├── 01_input_pdfs/           # Entrada para modo lote (escaneo recursivo)
│   ├── estudio/
│   ├── itsm_itam/
│   └── general/
├── 02_output_md/            # Salida Markdown organizada por categoría/subcarpeta
├── 03_control/
│   ├── manifest.json        # Historial trazable por sha256
│   └── execution.log        # Registro de corridas, omisiones y advertencias
└── 04_uploads_backup/       # [Decisión técnica] Respaldo opcional de PDFs subidos por modo individual (aislado del lote)
```

### 5.3 Contratos por Módulo

#### `extractor.py`
- Protocolo `PDFExtractor` con `extract(pdf_path: Path) -> ExtractionResult`.
- `ExtractionResult`: `markdown_body: str`, `page_count: int`, `has_text_layer: bool`, `inferred_title: str | None`, `warnings: list[str]`.
- `PdfPlumberExtractor`:
  1. Abre con `pdfplumber.open(pdf_path)`; ante PDF corrupto/cifrado/ilegible lanza `PDFExtractionError`.
  2. Por página: detecta tablas con `page.find_tables()` (`top_y`, `bbox`, `rows`) y extrae líneas de texto filtrando caracteres que caen dentro de cualquier `bbox` de tabla (cero duplicación).
  3. Calcula el tamaño de fuente mediano del cuerpo en todo el documento (sobre texto fuera de tablas) para clasificar encabezados `#`, `##`, `###` en líneas cortas con tamaño superior a los umbrales configurados.
  4. Con `page_count >= 3`, detecta líneas repetitivas de cabecera/pie (primeras/últimas líneas presentes en ≥ 60% de las páginas tras normalizar dígitos) y las descarta.
  5. Intercala bloques de texto y tablas Markdown (`| col | ... |`) en orden vertical por coordenada `top`.
  6. `has_text_layer`: `True` si el texto extraído (cuerpo + celdas de tabla) tiene al menos `min_text_chars` (default `20`) caracteres no vacíos; si no, `False`.

#### `cleaner.py`
- Reglas deterministas sobre el Markdown extraído:
  - Normaliza espacios Unicode (`\u00a0`), tabs redundantes y espacios al final de línea.
  - Elimina líneas aisladas de numeración de página (ej. `3`, `- 3 -`, `Página 3 de 14`, `Page 3 / 14`).
  - Une palabras cortadas con guion al final de línea dentro de párrafos.
  - Une cortes de línea huérfanos dentro de párrafos preservando bloques Markdown (`#`, listas `-`/`*`/`1.`, `>`, tablas `|`, bloques de código, separadores).
  - Colapsa ≥ 3 saltos de línea a un único renglón en blanco (`\n\n`) con salto final único.

#### `metadata.py`
- `compute_sha256(path: Path) -> str` (lectura en bloques).
- Front matter serializado con `yaml.safe_dump(..., sort_keys=False, allow_unicode=True)`, siempre parseable por `yaml.safe_load`:
  ```yaml
  ---
  title: "Nombre inferido del documento o del archivo"
  source_file: "apuntes_redes_unidad3.pdf"
  relative_path: "estudio/apuntes_redes_unidad3.pdf"
  category: "estudio"
  tags: []
  ingest_mode: "batch" # "batch" | "drag_and_drop"
  sha256: "e3b0c44298fc1c149afbf4c8996fb924..."
  page_count: 14
  has_text_layer: true
  processed_at: "2026-11-29T12:00:00Z"
  ---
  ```
- `title`: primer encabezado `#` significativo; fallback al nombre del archivo sin extensión humanizado.

#### `state.py`
- Persiste `manifest.json` en `state_dir` con escritura atómica (archivo temporal + `os.replace`) y escribe `state_dir/execution.log`.
- Cada entrada indexada por `sha256` guarda: `status` (`"success" | "no_text_layer" | "error"`), `source_file`, `relative_path`, `output_path`, `category`, `tags`, `ingest_mode`, `processed_at`, `error`.
- **Reglas de idempotencia [Decisiones técnicas]:**
  - `status == "success"` y **el archivo `output_path` aún existe en disco** (y no `--force`): omitir procesamiento y loguear omisión. Si el `.md` fue borrado manualmente, regenerarlo automáticamente.
  - `status == "no_text_layer"` (y no `--force`): omitir procesamiento (sin crear `.md`) y loguear omisión.
  - `status == "error"`: reintentar en corridas futuras; si vuelve a fallar, actualizar registro de error y continuar el lote.
  - `--force`: reprocesa independientemente del estado en `manifest.json` y actualiza la entrada.

#### `pipeline.py`
- Core compartido `process_single_pdf(...)` retornado como `ProcessResult(status, source_path, output_path, sha256, message)` usado por lote, CLI individual y `colab_ui.py`.
- **Categorías y rutas:**
  - **Modo `batch` (`--input-dir`):** escaneo recursivo ordenado de `*.pdf` (case-insensitive).
    - Con subcarpeta (`estudio/redes/u3.pdf`): `category = "estudio"`, `relative_path = "estudio/redes/u3.pdf"`, salida `<output_dir>/estudio/redes/u3.md`.
    - En raíz (`manual.pdf`): `category = "general"`, `relative_path = "manual.pdf"`, salida `<output_dir>/general/manual.md`.
  - **Modo `drag_and_drop` (`--input-file` o `colab_ui.py`):**
    - `category` explícita (default `"general"`), `relative_path = "<category>/<filename>"`, salida base `<output_dir>/<category>/<stem>.md`.
- **Resolución de colisiones de nombre [Decisión técnica]:**
  - Tanto en `batch` como en `drag_and_drop`, si `<target>.md` ya existe y su `sha256` en front matter/manifest difiere del actual:
    - Si es una actualización in-place del mismo archivo (mismo `relative_path` en `batch`), sobrescribe `<target>.md`.
    - Si corresponde a un origen distinto (incluyendo cuando `--force` está activo), escribe `<stem>_<sha256[:6]>.md` para nunca pisar otro documento por accidente.
- **PDFs escaneados (`has_text_layer == False`):** no crea `.md`, registra `status: "no_text_layer"` en `manifest.json` y advertencia en `execution.log`.
- **CLI (`python -m pdf_to_md.pipeline`):**
  - Lote: `--input-dir <dir> --output-dir <dir> --state-dir <dir> [--force]`
  - Individual: `--input-file <pdf> --output-dir <dir> --state-dir <dir> [--category <nombre>] [--tags t1,t2] [--force]`

#### `colab_ui.py`
- `launch_uploader(output_dir, state_dir, *, category="general", tags=(), backup_pdf_dir=None, save_backup=False, auto_download=False, force=False, uploader=None, downloader=None) -> list[ProcessResult]`
- Ejecuta directamente `google.colab.files.upload()` (o `uploader` inyectado en tests), filtra archivos `.pdf`, los guarda temporalmente y corre `process_single_pdf(..., ingest_mode="drag_and_drop")`.
- Si `save_backup=True` y `backup_pdf_dir` está definido: guarda el PDF en `<backup_pdf_dir>/<category>/<filename>` (usando sufijo `<stem>_<sha256[:6]>.pdf` si ya existe otro PDF distinto con igual nombre).
- Si `auto_download=True`: descarga cada `.md` generado (e igualmente descarga el `.md` existente si el archivo se omitió por idempotencia y existe en disco).
- Imprime un resumen claro por archivo (`convertido` / `omitido (idempotente)` / `omitido (sin texto)` / `error`).

#### `notebooks/run_colab.ipynb` (5 celdas)
1. **Setup Drive y rutas:** monta Google Drive y define rutas de `/content/drive/MyDrive/BDC_Markdown/` + URL del repo público en GitHub.
2. **Sync código:** `git clone` o `git pull` del repo público + `pip install -q -e .`.
3. **Opción A — Lote (`batch`):** ejecuta `!python -m pdf_to_md.pipeline --input-dir ... --output-dir ... --state-dir ...` (con parámetro `#@param` para `force`).
4. **Opción B — Carga individual (`drag_and_drop`):** formulario Colab `#@param` (`category`, `tags`, `save_backup`, `auto_download`, `force`) que invoca `pdf_to_md.colab_ui.launch_uploader(...)`.
5. **Liberar recursos:** `from google.colab import runtime; runtime.unassign()`.

---

## 6. Criterios de Aceptación

- `pytest` pasa al 100% offline y sin GPU cubriendo extracción, limpieza, YAML válido (`yaml.safe_load`), inferencia de categoría, lote idempotente (2da corrida = 0 procesados), regeneración tras borrado manual de `.md`, modo individual, colisiones, PDFs escaneados sin `.md`, PDFs corruptos y `colab_ui.py`.
- Todos los `.md` generados empiezan con YAML válido parseable por `yaml.safe_load`.
- `notebooks/run_colab.ipynb` no contiene lógica de parseo ni limpieza, y queda sincronizado en Drive como `Colab Notebooks/run_colab.ipynb`.
- Repo público creado y pusheado en GitHub, y estructura `/MyDrive/BDC_Markdown/` creada en Drive.

---

## 7. Decisiones delegadas al implementador (*Left to the Builder*)

- Ajuste fino de expresiones regulares de limpieza y umbrales por defecto en `config.py`.
- Mecanismo de generación de PDFs sintéticos para los tests (escritor PDF puro en Python o dependencia dev permisiva como `fpdf2`).
- Contenido del `README.md` y formato exacto de los mensajes de log.
