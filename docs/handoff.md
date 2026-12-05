<!-- galivelop-workflow v0.10.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/plazas` (desde `origin/main` `a4bbce4`, 2026-12-05) |
| **Fase / tarea** | R12.4 (plazas, D-20, D-21; ficha `docs/tasks/R12.4.md`) hecho en la rama: tramos A y B revisados y bloque cerrado contra la ficha (sin graves ni medios; docs al día; leves en `pending.md`). R12.3 en `main` (PR #21, fusión `a4bbce4`). Presupuesto de compactaciones: 1 |
| **Último punto estable** | En `main`: R12.3 (registro y `grun status`, PR #21, fusión `a4bbce4`; confirmada por la persona el 2026-12-05, CI en verde en `05e683a`). |
| **Siguiente paso** | R12.4 a `main`: fase 1 (código) cubierta por las revisiones de bloque (tras `2e73818` solo documentos). Fase 2: retro aprobada y aplicada; Q-77 (a) hecha: plazas altas ocupadas listadas en `grun status`/`grun doctor` con aviso `status.slot_over_capacity` (código nuevo: revisión de ese diff antes de la fase 3). Luego fase 3 (`reviewed.sh`, PR con la skill `pr`) y fusión con confirmación y CI en verde. Pendiente aparte: test inestable (`pending.md`) e instalador con Freya. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde con `check.sh` sobre el cierre del bloque de R12.4. |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Hecho (5 últimas)

1. 2026-12-05 — R12.1: inventario de ejecución de todos los repos de `Desarrollos` y diseño de la ampliación de `grun` a toda la máquina (ADR 0001, DDD §9, D-18..D-26, roadmap `0.6`/`0.7`); Q-35..Q-40 respondidas, Q-41..Q-44 abiertas.
2. 2026-12-01 — R8.3: barrido de leves de `worker.py`, `server.py`, esquema de cola, `jsonschema_lite`, `launcher.py`, `vendor.py` y `doctor.py` (6 commits, 474 tests). Decisiones por confirmar: `doctor` `queue.exists` sin cambiar; `attemptId` cadena|entero|null y `stoppedBy` cadena|entero; huérfano podado emite `cancelled`/`failed` según `cancelRequested`.
3. 2026-11-29 — R8.2: barrido de `grun/doctor.py`, 5 leves (carreras `busy()`/`holder()` y cola/`worker.lock`, `render` muestra `app`, surrogates sueltos escapados en texto y `--json`, bucle de symlinks o ENOTDIR como `doctor.queue_unreadable`); en la rama, sin revisar.
4. 2026-11-29 — R8.1: barrido de `grun/vendor.py`, 5 leves (archivo o symlink en los temporales sin seguirlo, barrido de `.grun.tmp-<pid>` de procesos muertos, controles bidi y U+2028/9 escapados y rutas y mensajes saneados en la salida de texto, `vendor.pinned` en minúsculas, ENOTDIR/ELOOP como «sin cola» en `doctor`); revisado sin graves ni medios, en `main` (PR #14).
5. 2026-11-29 — R7.2: barrido de `grun/launcher.py`, 5 leves (prueba de humo con `Popen` real, un worker por cola entre lanzadores del proceso, `last_error` a `None` tras lanzar, espera tras salir 0 sin consumir, log 0600 con su carpeta); revisado sin graves ni medios, en `main` (PR #13).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
