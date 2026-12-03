# Autores

**DGA Digital OCR**: Daniel Elías Díaz Lepe ([@Leonthelee](https://github.com/Leonthelee)). Autoría, dirección y decisiones de diseño; dueño de cada spec de diseño aprobada.

*Co-designed with AI coding assistants (Claude, with external cross-audit by Google Antigravity).*

| Modelo / Entorno | Proveedor | Contribución principal |
| :--- | :--- | :--- |
| **Claude Opus 5.5** *(Claude Code · líder)* | Anthropic | Specs de diseño de `ocr`, `flows`, `vision` y `extraction` a partir de la entrevista con el dueño; spec de implementación, código, pruebas, stack de compose y CI de `ocr`; presentación del proyecto. |
| **Claude Haiku** *(ATLAS · solo lectura)* | Anthropic | Mapeo del código y del repositorio antes de planificar; verificación independiente (ARGOS). |
| **Claude Sonnet** *(VULCAN · implementación)* | Anthropic | Specs de implementación de la fase B. |
| **Gemini** *(Google Antigravity · AGY, auditor externo)* | Google DeepMind | Auditoría cruzada independiente de `v0.1.0` (`ocr`) y revisión preventiva de specs, trazabilidad SDD, Docker GPU y reglas mecánicas de las fases B y C (vía buzón MCP, sin edición directa). |

Cada cambio hecho con un asistente queda registrado en el historial de git con su línea `Co-Authored-By`.
