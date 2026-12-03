# Política de seguridad

*Última actualización: 2026-12-03*

## Versiones soportadas

| Serie | Estado |
| :--- | :--- |
| `0.1.x` (`main`) | En desarrollo; **no apta para producción** hasta cerrar los seguimientos bloqueantes |

## Reportar una vulnerabilidad
No abras un issue público. Escribe en privado al dueño del repositorio ([@Leonthelee](https://github.com/Leonthelee)) con la versión afectada, los pasos para reproducirla y el impacto. No adjuntes documentos reales, datos personales ni credenciales.

## Modelo de seguridad
- **Perímetro:** KrakenD valida el token y el BFF valida los scopes (`ocr.jobs:write`, `ocr.jobs:read`). El servicio solo lee `sub` y asocia cada trabajo a su dueño; cualquier otra identidad recibe 404.
- **Entrada no confiable:**
  - límite de tamaño mientras llega el archivo y control del SHA-256;
  - ClamAV antes de abrirlo, con cierre seguro;
  - rechazo de PDF cifrados, firmados o ilegibles;
  - límite de páginas.
- **Programas externos como subprocesos con plazo:** si vence, se mata el grupo de procesos. Sin shell.
- **Sin salida a internet:** el contenedor solo habla con Postgres y ClamAV; ningún motor, modelo ni validador se consulta en línea.
- **Datos temporales:**
  - una carpeta por trabajo, con tamaño limitado;
  - la entrada se borra al terminar el trabajo y la salida después de un tiempo fijo;
  - los restos se borran al arrancar.
- **Logs:** cambios de estado con `jobId`, `sub`, motivos y hashes; nunca nombres de archivo, contenido ni texto reconocido.
- **Errores:** RFC 9457 con mensajes fijos; al cliente nunca llegan trazas, mensajes del driver ni nombres de host.

## Dominios planificados
- **`flows`:** control de cambios con cuatro ojos.
- **`vision` y `extraction`:** modelos fijados por SHA-256 que corren en local.
- **`extraction`:** un registro en MongoDB que **guarda el texto de los documentos**, con autenticación, cifrado en reposo, acceso por rol y registro de cada lectura.

Ver `specs/design/<dominio>/security.md`.

## ISO/IEC 27001:2022
Cada dominio mapea su diseño a controles del Anexo A en `specs/design/<dominio>/security.md`. Por ejemplo: A.5.3, A.5.33, A.8.3, A.8.7, A.8.10, A.8.11, A.8.12, A.8.15, A.8.24 y A.8.32. El mapeo es una propuesta para el oficial de seguridad de la información, no una certificación.

## Bloqueante antes de producción
- Decidir quién valida los scopes (hoy no hay BFF delante de los servicios).
- Confirmar licencias: Ghostscript y Ultralytics (AGPL-3.0) y n8n (Sustainable Use License).
- Definir el sistema que envía los documentos, su identidad y la retención de los registros según la Tabla de Retención Documental.

## Cadena de suministro
- Dependencias fijadas en `uv.lock`; `pip-audit` corre en la CI.
- veraPDF copiado desde la imagen fijada `verapdf/cli:v1.30.3`; imagen base `python:3.13-slim-bookworm`.
- Los commits siguen Conventional Commits y llevan `Co-Authored-By` cuando hay asistencia. Nunca se commitean secretos ni `.env`.
