<!-- galivelop-workflow v0.10.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/hold-gpu` (desde `origin/main`, 2026-12-05) |
| **Fase / tarea** | R12.2 (`grun hold gpu -- <orden>`, D-22): implementada en la rama (`grun/hold.py`, `tests/test_hold.py`, ficha `docs/tasks/R12.2.md`; Q-50..Q-54 respondidas «ok»). Revisada (fase 1): 1 grave, 3 medios, 9 leves en la ficha, §Revisión; Q-55 (c, documentar) y Q-56 (arreglar 1-8, 10, 12, 13; 9 y 11 a `pending.md`) respondidas «ok». Arreglos hechos: tanda A (1, 3, 4, 6, 7, 8) en `6d73011`, revisada sin graves ni medios; tanda B (2, 5, 10, 12, 13 y hallazgos 1 y 4 de la revisión A, `Findings: 13`, `80785db`, revisada sin graves ni medios; su leve 2, que traía el arreglo, hecho); 9, 11 y los hallazgos 2 y 3 de la revisión A en `pending.md`. `0.1`-`0.4`, R5, R6.1-R6.4, R7.1-R10 y R12.1 en `main`. Presupuesto de compactaciones: 1 |
| **Último punto estable** | En `main`: R12.1 (diseño de la ampliación a toda la máquina, ADR 0001, PR #19, `2f6ad21`; fusión confirmada por la persona el 2026-12-05, CI en verde). |
| **Siguiente paso** | `gw-opt-tokens` de R12.2 aplicada (Q-57..Q-59). Retro (`docs/records/retro-2026-12-05-r12-2-hold.md`) aprobada (Q-60..Q-63): `REVIEW.md` con las trampas de un programa que envuelve una orden, `testMap` relleno; barrido de leves de `hold.py` aplazado al cierre de R12 o a R12.4. Fase 3: `merge-main.py` al día, `check.sh` en verde sobre `b38bba0`, CI en verde en `343f783`; marca de revisión `da7c14b` y PR #20 creado. Falta: CI del PR en verde y confirmación de la persona para fusionar; tras fusionar, bitácora y `/clear`. Pendientes aparte: R11.1 e instalador con Freya en `pending.md`. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (531 tests), también con `LANG=es_ES.UTF-8` desde el arreglo de `test_lock_protocol`. |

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
