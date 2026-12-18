<div align="center">

# 📄 DGA Digital OCR
### *Caja intermedia de la digitalización documental de la DGA: OCR buscable para PDF escaneados, sin tocar sus imágenes*

[![Versión 0.1.0](https://img.shields.io/badge/Versi%C3%B3n-0.1.0-00E5FF.svg)](CHANGELOG.md)
[![CI](https://github.com/Leonthelee/DGA-Digital-OCR/actions/workflows/ci.yml/badge.svg)](https://github.com/Leonthelee/DGA-Digital-OCR/actions/workflows/ci.yml)
[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI%20%C2%B7%20Hexagonal-009688.svg?logo=fastapi&logoColor=white)](#-arquitectura-y-flujos-de-ejecución)
[![Pruebas 398](https://img.shields.io/badge/Pruebas-398%20en%20verde%20(ocr)-brightgreen.svg)](#-compilar-probar-y-verificación)
[![PDF/A-2b](https://img.shields.io/badge/Salida-PDF%2FA--2b%20%C2%B7%20veraPDF-orange.svg)](#-qué-hace-hoy)
[![SDD](https://img.shields.io/badge/M%C3%A9todo-Spec--Driven%20Development-8A2BE2.svg)](#-estándares-de-ingeniería-y-trazabilidad)
[![ISO 27001](https://img.shields.io/badge/Controles-ISO%2FIEC%2027001%3A2022%20mapeados-success.svg)](SECURITY.md)

<p align="center">
  <b>Repositorio público · en desarrollo activo (aún no apto para producción).</b><br>
  <i>Revisa cada escaneo contra el Procedimiento de Digitalización Documental de la DGA, agrega una capa de texto en español, demuestra que las imágenes de las páginas quedan idénticas byte a byte y entrega un PDF/A-2b para el Ministro de Fe.</i>
</p>

[Qué es](#-qué-es-dga-digital-ocr-y-qué-no-hace-a-propósito) • [Qué hace hoy](#-qué-hace-hoy) • [Arquitectura y flujos](#-arquitectura-y-flujos-de-ejecución) • [Estándares](#-estándares-de-ingeniería-y-trazabilidad) • [Seguridad](SECURITY.md) • [Historial](CHANGELOG.md) • [Créditos](#-créditos-y-desarrollo)

</div>

---

## 🎯 Qué es DGA Digital OCR (y qué NO hace a propósito)

El Procedimiento de Digitalización Documental de la DGA (`specs/inputs/procedimiento-digitalizacion-documental.pdf`) exige que todo documento digitalizado se pueda buscar, esté en PDF/A y sea fiel a su original en papel. Este servicio es el paso entre la **captura** del escaneo y el **control de calidad humano**:

```
captura (Oficina de Partes) → DGA DIGITAL OCR (controles + OCR + PDF/A) → control de calidad → FEA → repositorio (Alfresco)
```

- **Estado actual:** **`v0.1.0`** en evolución hacia Fase C. Los dominios `ocr` y `flows` están implementados en `main`; los dominios `vision` y `extraction` están **diseñados y aprobados** (2026-12-03), pendientes de implementación.
- **Qué no hace (a propósito):** nunca cambia una imagen de página (no endereza, no limpia, no recomprime), nunca firma, nunca aprueba el control de calidad y nunca sube al repositorio. Un PDF que ya trae firma se rechaza, porque el OCR debe ir antes de la FEA.

---

## 🖥️ Vista general de la API

| Método | Ruta | Operación | Scope (lo valida el BFF) |
| :--- | :--- | :--- | :--- |
| `POST` | `/ocr/v1/jobs` | `createOcrJob` · `202` + `jobId` | `ocr.jobs:write` |
| `GET` | `/ocr/v1/jobs/{jobId}` | `getOcrJob` · estado, motivos, hashes | `ocr.jobs:read` |
| `GET` | `/ocr/v1/jobs/{jobId}/results` | `getOcrJobResult` · PDF/A + `Repr-Digest` | `ocr.jobs:read` |

- **Contrato (fuente de verdad):** `specs/design/ocr/openapi.yaml`.
- **Swagger:** `http://localhost:8006/ocr/v1/docs`.
- **Errores:** RFC 9457 `application/problem+json`, códigos `OCR-{HTTP}-{secuencia}` (`specs/design/ocr/errors.md`).
- **Salud y métricas:** `/healthz/liveness`, `/healthz/readiness` · métricas en `/metrics`.
- **Servicios activos:** `/ocr/v1` y `/flows/v1` (contratos de nodos, versiones de flujos con cuatro ojos y manifiestos en `/flows/v1/docs`).
- **Diseñadas, aún sin servir:** `/vision/v1`, `/extraction/v1`.

---

## ⚙️ Qué hace hoy

### 1. Recibe un escaneo (`createOcrJob`)
- **Filtro en orden:** token con `sub` (401) → `multipart/form-data` (415) → límite de tamaño mientras llega el archivo (413).
- **Integridad:** el SHA-256 que declara quien envía debe coincidir con los bytes recibidos (422).
- **Antivirus primero y con cierre seguro:** ClamAV analiza el archivo antes de abrirlo. Con malware se rechaza (422); sin antivirus disponible no se procesa (503).
- **Controles del PDF:** que se pueda leer, que no esté cifrado ni firmado y que no pase el límite de páginas.
- **Idempotente:** la misma `Idempotency-Key` devuelve el mismo trabajo.

### 2. Revisa la captura (procedimiento §8)
| Control | Regla | Si falla |
| :--- | :--- | :--- |
| Resolución | Imagen principal de cada página ≥ 300 dpi, o ≥ 600 dpi con `fineDetail` | `rejected` · `resolutionBelowMinimum` |
| Modo de color | Gris de 8 bits o RGB de 24 bits (1 bit se rechaza) | `rejected` · `unsupportedColorMode` |
| Orientación | Vertical | `rejected` · `landscapePage` |

Todos los motivos se informan juntos y con sus páginas, para volver a capturar el documento una sola vez.

### 3. OCR y salida de archivo
- **OCRmyPDF + Tesseract (`spa`):** agrega una capa de texto invisible. Las páginas que ya tienen texto se conservan.
- **PDF/A-2b sin Ghostscript** (`--pdfa-backend internal`), validado de forma independiente con **veraPDF**.
- **Imágenes demostradamente intactas:** el SHA-256 de cada imagen debe ser igual antes y después.
- **Salida analizada con ClamAV.** Se devuelven los hashes de entrada y salida para los metadatos del repositorio.

### 4. Operación
- Los trabajos esperan en Postgres. `APP_OCR_MAX_RUNNING_JOBS` workers dentro del proceso los toman con `FOR UPDATE SKIP LOCKED`, con un tiempo máximo por trabajo.
- La entrada se borra al terminar el trabajo, el resultado después de `APP_OCR_RESULT_TTL_SECONDS` y los restos al arrancar.
- Los logs nunca llevan nombres de archivo, contenido ni texto reconocido.

---

## 🏛️ Arquitectura y flujos de ejecución

DGA Digital OCR sigue una **arquitectura hexagonal**:
- **`domains`:** modelos, reglas, puertos y casos de uso, sin frameworks.
- **`repositories`:** Postgres, disco, herramientas PDF y antivirus.
- **`adapters`:** HTTP.

`repositories` y `adapters` dependen de `domains` y se conectan en `container.py`. `import-linter` obliga a respetar esa dirección.

### Componentes en ejecución
```mermaid
flowchart LR
    caller["Sistema que envía<br/>(hoy: cliente de la API · planificado: n8n)"] -->|"HTTPS + JWT"| gw["KrakenD + BFF<br/>token y scopes"]
    gw --> api
    subgraph APP ["DGA Digital OCR · FastAPI"]
        api["Adaptadores HTTP /ocr/v1"]
        workers["Workers en el proceso"]
    end
    api --> pg[("Postgres<br/>registro + cola de trabajos")]
    workers --> pg
    api --> av["ClamAV · clamd"]
    workers --> av
    workers --> tools["OCRmyPDF · Tesseract spa<br/>pikepdf · veraPDF"]
    workers --> work[/"Carpeta de trabajo (tmpfs)"/]
```

### Hoy: un trabajo de OCR
```mermaid
sequenceDiagram
    autonumber
    participant C as Sistema que envía
    participant A as API /ocr/v1
    participant P as Postgres
    participant W as Worker
    participant T as Herramientas OCR
    C->>A: POST /jobs (PDF, hashSha256, Idempotency-Key)
    A->>A: filtro 401 / 415 / 413 · hash · ClamAV · controles del PDF
    A->>P: inserta trabajo (queued)
    A-->>C: 202 + jobId + Location
    W->>P: toma el siguiente trabajo (SKIP LOCKED)
    W->>W: controles de captura (dpi, color, orientación)
    alt falla un control
        W->>P: rejected + motivos y páginas
    else pasan los controles
        W->>T: OCRmyPDF → PDF/A-2b (imágenes intactas)
        W->>W: huellas iguales · veraPDF · ClamAV sobre la salida
        W->>P: completed + SHA-256 de salida (o failed + motivo)
    end
    C->>A: GET /jobs/{jobId} → estado, motivos, hashes
    C->>A: GET /jobs/{jobId}/results → PDF/A + Repr-Digest
```

### Planificado: un flujo, dos modos (diseño aprobado)
```mermaid
flowchart TD
    in(["PDF escaneado"]) --> pi["pdfInspect"] --> vl["visionLayout · YOLO<br/>manuscrito, timbres, sellos, firmas, tablas, daño"] --> mr{"modeRouter<br/>≥ 30% de páginas con escritura antigua<br/>o modo forzado por quien envía"}

    subgraph NORMALIZED ["Modo normalized"]
        n1["captureCheck"] --> n2["ocr"] --> n3["aiAnalysis · Mistral"]
    end
    subgraph OLD ["Modo oldHandwriting"]
        o1["captureCheckOld"] --> o2["ocr"] --> o3["htr · Kraken"] --> o4["aiAnalysis · Mistral"]
    end

    mr -->|"normalized"| n1
    mr -->|"oldHandwriting"| o1
    n3 --> t1
    o4 --> t1
    t1["imageFingerprint"] --> t2["pdfaValidate"] --> t3["antivirusScan"]
    t3 --> pdf["PDF/A con OCR → Alfresco (documents)"]
    t3 --> json["Registro JSON → MongoDB → validación humana"]
```
- **Contrato versionado por nodo:** cada nodo se rige por un contrato con parámetros acotados, hash del modelo y semilla.
  - Un cambio necesita la aprobación de una segunda persona.
  - Cada trabajo queda fijado a la versión de flujo vigente al crearse.
- **El texto del HTR y las propuestas de la IA van solo al JSON, nunca al PDF.** Cada propuesta de la IA debe citar textualmente su evidencia.
- **n8n** orquesta desde fuera y usa solo la API pública.

### Orquestación externa en n8n (REQ-FLOW-023)

El flujo exportado en [`orchestration/n8n/ocr-digitalization.json`](orchestration/n8n/ocr-digitalization.json) (documentado en [`orchestration/n8n/README.md`](orchestration/n8n/README.md)) ejecuta el ciclo completo usando únicamente `$env.DGA_API_BASE_URL` y la credencial `dga-api`, sin acceso directo a bases de datos ni `pinData`:

![Flujo de orquestación n8n](docs/assets/n8n-ocr-digitalization-flow.svg)

---

## 📐 Estándares de ingeniería y trazabilidad

| # / Patrón o estándar | Descripción técnica | Archivos clave | Commit |
| :--- | :--- | :--- | :--- |
| **1. Desarrollo guiado por especificaciones (SDD)** | Spec de diseño escrita y aprobada por personas → spec de implementación generada para quien implementa → código verificado contra ambas. Cada requisito `REQ-<DOM>-NNN` tiene una prueba con `@pytest.mark.req`. | `specs/design/`<br>`specs/implementation/`<br>`scripts/check_design.py`<br>`scripts/check_traceability.py` | [`ca3360d`](https://github.com/Leonthelee/DGA-Digital-OCR/commit/ca3360d)<br>[`a0784bc`](https://github.com/Leonthelee/DGA-Digital-OCR/commit/a0784bc) |
| **2. Arquitectura hexagonal con capas obligatorias** | Dominios sin frameworks ni drivers. Repositorios y adaptadores dependen de los puertos del dominio, con 10 contratos de `import-linter`. | `src/domains/ocr/`<br>`src/repositories/ocr/`<br>`src/adapters/ocr/http/`<br>`pyproject.toml` | [`289ac23`](https://github.com/Leonthelee/DGA-Digital-OCR/commit/289ac23) |
| **3. Imágenes nunca alteradas, demostrado por hash** | OCR con `--pdfa-backend internal --optimize 0 --skip-text`. El conjunto de SHA-256 de las imágenes de cada página debe ser igual en entrada y salida. | `src/repositories/ocr/ocrmypdf_engine.py`<br>`src/repositories/ocr/pikepdf_inspector.py`<br>`src/domains/ocr/services/process_next_job.py` | [`289ac23`](https://github.com/Leonthelee/DGA-Digital-OCR/commit/289ac23) |
| **4. Antivirus con cierre seguro y errores RFC 9457** | ClamAV vía `clamd` INSTREAM sobre entrada y salida. Un código permanente por causa (`OCR-{HTTP}-{secuencia}`). Responde 404 en vez de 403 para no revelar trabajos de otros. | `src/repositories/ocr/clamav_scanner.py`<br>`src/domains/ocr/errors.py`<br>`specs/design/ocr/errors.md` | [`289ac23`](https://github.com/Leonthelee/DGA-Digital-OCR/commit/289ac23) |
| **5. Cola en Postgres y reinicio seguro** | Trabajos tomados con `FOR UPDATE SKIP LOCKED`. La carpeta de trabajo se vacía antes de atender, y al reiniciar solo se marcan fallidos los trabajos de un proceso anterior. | `src/repositories/ocr/postgres_jobs.py`<br>`src/domains/ocr/services/housekeeping.py`<br>`migrations/postgres/` | [`289ac23`](https://github.com/Leonthelee/DGA-Digital-OCR/commit/289ac23) |
| **6. Contratos de nodo versionados con cuatro ojos (diseñado)** | Los contratos parametrizan tipos de nodo dentro de límites y nunca traen código. Las versiones aprobadas son inmutables y se identifican por SHA-256. Autor y aprobador deben ser distintos. | `specs/design/flows/` | [`d558bf8`](https://github.com/Leonthelee/DGA-Digital-OCR/commit/d558bf8) |
| **7. IA local con evidencia (diseñado)** | YOLO, Kraken y Mistral corren en local, fijados por hash y con temperatura 0. Una propuesta de la IA se descarta si su cita no aparece en el texto de la página. | `specs/design/vision/`<br>`specs/design/extraction/` | [`d558bf8`](https://github.com/Leonthelee/DGA-Digital-OCR/commit/d558bf8) |

---

## 🛡️ Decisiones de diseño

| Decisión | Por qué |
| :--- | :--- |
| Nunca cambiar las imágenes de las páginas | La integridad y la fidelidad del procedimiento (§6.1) priman sobre las correcciones de imagen que permite (§8). |
| Rechazar escaneos de 1 bit | El procedimiento pide gris de 8 bits para texto; el documento vuelve a captura. |
| Rechazar PDF firmados | Agregar la capa de texto reescribe el archivo e invalidaría la firma: el OCR va antes de la FEA. |
| PDF/A sin Ghostscript | La conversión PDF/A de Ghostscript puede recodificar imágenes; el backend interno de OCRmyPDF las deja pasar. |
| Trabajos asíncronos | El OCR de un escaneo largo no cabe en el tiempo máximo del gateway. |
| Juzgar solo la imagen principal de la página | Un logo o un timbre nunca debe rechazar una página. |
| El servicio solo lee `sub` | KrakenD valida el token y el BFF los scopes; el servicio asocia cada trabajo a su dueño. |
| Postgres como cola, una réplica | El dueño eligió Postgres como registro de trabajos; NATS queda para cuando se necesiten varias réplicas. |

---

## 🗂️ Estructura

```text
src/
├── domains/ocr/                 modelos, reglas de captura, puertos y casos de uso
├── repositories/ocr/            registro en Postgres, archivos de trabajo, pikepdf, OCRmyPDF, veraPDF, ClamAV
├── adapters/ocr/http/           rutas, esquemas y filtro de carga
├── infrastructure/              fuentes de datos, ejecución de procesos, ayudas HTTP y de seguridad
├── core/                        configuración, errores, logs
├── container.py · main.py       conexión de piezas, workers y ciclo de vida
migrations/postgres/             migraciones Alembic
specs/
├── inputs/                      PDF del procedimiento y conversaciones de diseño
├── design/<dominio>/            specs de diseño aprobadas (ocr, flows, vision, extraction) + CHANGELOG.md
└── implementation/<dominio>/    listas de tareas para quien implementa
tests/                           unit/, integration/, e2e/, fixtures/
Dockerfile                       targets runtime y test (Tesseract spa, Ghostscript, veraPDF)
docker-compose.yml               app 8006 · postgres 5433 · clamav 3311
```

---

## 🧪 Compilar, probar y verificación

Requisitos: Docker y [`uv`](https://docs.astral.sh/uv/).

```bash
# 1. Instalar y levantar el stack local
uv sync
uv export --no-dev --no-hashes --extra cpu -o requirements.txt
docker compose up -d --wait --build

# 2. Lint, tipos y capas
uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports

# 3. Pruebas unitarias y de integración (las de integración levantan Postgres con testcontainers)
uv run pytest tests/unit tests/integration -m "not ocr_tools"

# 4. Pruebas con los programas de OCR reales, dentro de la imagen
docker build --target test -t dga-ocr:test . && docker run --rm dga-ocr:test

# 5. De punta a punta contra el stack (también crea el esquema con Alembic)
uv run pytest tests/e2e -m e2e -q

# 6. Diseño, trazabilidad y reglas del proyecto
uv run python scripts/check_design.py --require-approved && uv run python scripts/check_traceability.py && uv run python scripts/check_rules.py

docker compose down -v
```

La CI corre los mismos controles (`.github/workflows/ci.yml`).

---

## 🚀 Próximos pasos

1. **Fase B:** specs de implementación de `flows`, `vision`, `extraction` y del cambio 3 de `ocr` (completadas).
2. **Fase C:** motor de flujos (`flows`, ya en `main`), orquestación en `orchestration/n8n/`, nodo YOLO (`vision`), nodos HTR (Kraken) e IA (Mistral) y registro en MongoDB (`extraction`).
3. Etiquetar en local (Label Studio) unas 1.500 páginas y 5.000 líneas manuscritas, y entrenar los primeros modelos.
4. **Antes de producción:**
   - decidir quién valida los scopes (hoy no hay BFF delante);
   - revisar licencias: Ghostscript y Ultralytics (AGPL) y n8n;
   - definir el sistema que envía los documentos;
   - fijar la retención con la TRD;
   - recalibrar los límites con escaneos reales.

---

## 🔒 Protección de datos

Los documentos traen datos personales: nombres, RUT y direcciones.

- **Hoy:** el servicio nunca guarda el texto reconocido fuera de los archivos temporales de cada trabajo, nunca lo escribe en logs y no tiene salida a internet.
- **Planificado:** el dominio `extraction` **guardará texto** en MongoDB, con autenticación, cifrado en reposo, acceso por rol y registro de cada lectura.

El detalle por dominio está en `specs/design/<dominio>/security.md` y el resumen en [SECURITY.md](SECURITY.md).

---

## 👥 Créditos y desarrollo

- **Autoría, arquitectura y dirección:** Daniel Elías Díaz Lepe ([@Leonthelee](https://github.com/Leonthelee))

### Trazabilidad de la asistencia de ingeniería por modelo

Cada cambio asistido queda registrado en `git log` con su línea `Co-Authored-By` y se detalla en [AUTHORS.md](AUTHORS.md):

| Modelo / Entorno | Proveedor | Rol técnico en este repositorio | Atribución en Git |
| :--- | :--- | :--- | :--- |
| **Claude Opus 5.5** *(Claude Code · líder)* | Anthropic | Specs de diseño de `ocr`, `flows`, `vision` y `extraction` a partir de la entrevista con el dueño; spec de implementación, código, stack de compose y CI de `ocr`; esta presentación. | `Claude Opus 5.5 <noreply@anthropic.com>` |
| **Claude Haiku** *(ATLAS · solo lectura)* | Anthropic | Mapeo del código y del repositorio antes de planificar; verificación independiente (ARGOS). | vía la sesión líder |
| **Claude Sonnet** *(VULCAN · implementación)* | Anthropic | Specs de implementación de la fase B. | vía la sesión líder |
| **Gemini** *(Google Antigravity · AGY, auditor externo)* | Google DeepMind | Auditoría cruzada independiente de `v0.1.0` (`ocr`) y revisión preventiva de specs, trazabilidad SDD, Docker GPU y reglas mecánicas para las fases B y C (vía buzón MCP, sin edición directa). | revisión externa vía buzón MCP (sin commit directo) |

> *Co-designed with AI coding assistants (Claude, with external cross-audit by Google Antigravity).* Ver [AUTHORS.md](AUTHORS.md).

---

## 📄 Licencia y avisos

Aún no se otorga una licencia explícita de código abierto; confirma los términos de distribución antes de reutilizarlo en producción. La estructura del servicio deriva de una plantilla interna de servicios; confirma sus términos antes de cualquier distribución.

**Dependencias principales**
- FastAPI, Pydantic, SQLAlchemy, asyncpg, Alembic y structlog (MIT/BSD).
- OCRmyPDF (MPL-2.0), Tesseract (Apache-2.0) y pikepdf (MPL-2.0).
- Ghostscript (AGPL-3.0), que OCRmyPDF usa para rasterizar.
- veraPDF (GPL-3.0/MPL-2.0).
- ClamAV (GPL-2.0), como daemon aparte.

La revisión de licencias es un seguimiento antes de producción.

Historial de versiones: [CHANGELOG.md](CHANGELOG.md).
