# Historial de cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/); versiones con [SemVer](https://semver.org/lang/es/). La versión vive en `release.ini`. Cada versión publicada tendrá su etiqueta git (`vX.Y.Z`); aún no hay ninguna publicada. Los cambios de diseño se registran en `specs/design/CHANGELOG.md`.

## [Sin publicar]

### Agregado
- **Specs de diseño aprobadas** (`d558bf8`):
  - `flows`: contratos de nodo versionados, un flujo con dos modos, aprobación de cuatro ojos y manifiestos de ejecución.
  - `vision`: nodo YOLO de distribución de la página, con avisos para revisión.
  - `extraction`: HTR con Kraken y análisis con Mistral local, en un registro MongoDB que valida una persona.
- **Cambio de diseño 3 de `ocr`** (`d558bf8`):
  - campo opcional `mode`;
  - umbrales de captura tomados de los contratos de nodo;
  - `OCR-503-003` cuando no hay flujo activo;
  - el registro de extracción se guarda antes de `completed`.
- **Presentación estándar del proyecto:** README, `CHANGELOG.md`, `SECURITY.md` y `AUTHORS.md`, en español.

### Cambiado
- `conventions.md#1`: los documentos de presentación de la raíz se escriben en español; el resto del repositorio sigue en inglés.

### Conocido
- La CI de `main` falla en los controles de trazabilidad y reglas hasta que se implementen los dominios nuevos (fase C).

## [0.1.0] — 2026-12-03 (sin etiqueta)

### Agregado
- **Dominio `ocr`** (`289ac23`): trabajos de OCR asíncronos (`createOcrJob`, `getOcrJob`, `getOcrJobResult`).
  - Integridad por SHA-256 y ClamAV con cierre seguro.
  - Controles de captura del procedimiento DGA: 300/600 dpi, gris de 8 bits o RGB de 24 bits, orientación vertical.
  - OCRmyPDF + Tesseract `spa` y PDF/A-2b sin Ghostscript, validado con veraPDF.
  - Prueba de que las imágenes de las páginas quedan intactas.
- Registro y cola de trabajos en Postgres con migraciones Alembic, workers dentro del proceso, retención de resultados y recuperación al arrancar (`289ac23`).
- Stack local de `docker compose` (app, Postgres, ClamAV); pruebas unitarias, de integración, con herramientas reales y de punta a punta; CI en GitHub Actions (`289ac23`).
- Diseño aprobado y spec de implementación de `ocr` (`ca3360d`, `a0784bc`).
