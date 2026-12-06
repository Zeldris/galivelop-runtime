<!-- galivelop-workflow v0.10.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/politica-ollama` (desde `origin/main` `13edeac` + el cierre de R12.4, 2026-12-05) |
| **Fase / tarea** | R12.5 (política de Ollama, D-24): hecha y revisada en la rama (`docs/tasks/R12.5.md`; fusión `c936262`; 5 leves en `pending.md`). Compactaciones: 0 de 1. |
| **Último punto estable** | En `main`: R12.4 (plazas y recursos, PR #22, fusión `13edeac`; confirmada por la persona el 2026-12-05, CI en verde en `3ab1e5a`). |
| **Siguiente paso** | Retro de R12.5 decidida (Q-81 y Q-82, 2026-12-06): P1 aplicada (`tests/isolate.py`, `tests/test_isolation.py`; `test_ollama` fija la variable al falso), S1 en R13.4. Falta la fase 3: revisión de los commits de P1, `reviewed.sh`, descripción con `pr` y confirmación para `main`. Pendiente aparte: R13.3 y R13.4 (barridos de leves), test inestable (`pending.md`) e instalador con Freya. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde con P1 (730 tests, 2026-12-06). |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Hecho (5 últimas)

1. 2026-12-05 — R12.4: plazas y recursos de la máquina (`grun/slots.py`, `grun hold` con varios recursos, `status` y `doctor`, Q-77); en `main` (PR #22).
2. 2026-12-05 — R12.1: inventario de ejecución de todos los repos de `Desarrollos` y diseño de la ampliación de `grun` a toda la máquina (ADR 0001, DDD §9, D-18..D-26, roadmap `0.6`/`0.7`); Q-35..Q-40 respondidas, Q-41..Q-44 abiertas.
3. 2026-12-01 — R8.3: barrido de leves de `worker.py`, `server.py`, esquema de cola, `jsonschema_lite`, `launcher.py`, `vendor.py` y `doctor.py` (6 commits, 474 tests). Decisiones por confirmar: `doctor` `queue.exists` sin cambiar; `attemptId` cadena|entero|null y `stoppedBy` cadena|entero; huérfano podado emite `cancelled`/`failed` según `cancelRequested`.
4. 2026-11-29 — R8.2: barrido de `grun/doctor.py`, 5 leves (carreras `busy()`/`holder()` y cola/`worker.lock`, `render` muestra `app`, surrogates sueltos escapados en texto y `--json`, bucle de symlinks o ENOTDIR como `doctor.queue_unreadable`); en la rama, sin revisar.
5. 2026-11-29 — R8.1: barrido de `grun/vendor.py`, 5 leves (archivo o symlink en los temporales sin seguirlo, barrido de `.grun.tmp-<pid>` de procesos muertos, controles bidi y U+2028/9 escapados y rutas y mensajes saneados en la salida de texto, `vendor.pinned` en minúsculas, ENOTDIR/ELOOP como «sin cola» en `doctor`); revisado sin graves ni medios, en `main` (PR #14).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
