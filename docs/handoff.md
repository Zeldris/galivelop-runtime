<!-- galivelop-workflow v0.10.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/launcher-r9` |
| **Fase / tarea** | R9 (R9.1 `launcher.py`, R9.2 `worker.py`) hecho en `claude/launcher-r9`, revisado (0 graves/medios, 2 leves a pending), retro decidida y CI verde; falta `reviewed.sh` y el PR a `main` con confirmación de la persona. `0.1`-`0.4`, R5, R6.1-R6.4 y R7.1-R8.3 en `main`. Presupuesto de compactaciones: 0 |
| **Último punto estable** | R9.2 (barrido de `worker.py`) en `claude/launcher-r9`, tras R9.1. Antes, en la rama anterior: R8.3 (`63ba23d`, 474 tests, CI verde). En `main`: R8.2 (barrido de leves de `grun doctor`, PR #15, `b5b4911`). |
| **Siguiente paso** | `bash .claude/gw/scripts/reviewed.sh`, push y PR a `main` de `claude/launcher-r9` con confirmación de la persona. Después R10.1: barrido de `grun/doctor.py` (leves de R8.2) y, si cabe, el `reason` de `worker.py` en `en.json`/`es.json`. Q-29: no etiquetar v0.4.0/v0.5.0 hasta sus criterios de cierre. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (468 tests). |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Hecho (5 últimas)

1. 2026-12-01 — R8.3: barrido de leves de `worker.py`, `server.py`, esquema de cola, `jsonschema_lite`, `launcher.py`, `vendor.py` y `doctor.py` (6 commits, 474 tests). Decisiones por confirmar: `doctor` `queue.exists` sin cambiar; `attemptId` cadena|entero|null y `stoppedBy` cadena|entero; huérfano podado emite `cancelled`/`failed` según `cancelRequested`.
2. 2026-11-29 — R8.2: barrido de `grun/doctor.py`, 5 leves (carreras `busy()`/`holder()` y cola/`worker.lock`, `render` muestra `app`, surrogates sueltos escapados en texto y `--json`, bucle de symlinks o ENOTDIR como `doctor.queue_unreadable`); en la rama, sin revisar.
3. 2026-11-29 — R8.1: barrido de `grun/vendor.py`, 5 leves (archivo o symlink en los temporales sin seguirlo, barrido de `.grun.tmp-<pid>` de procesos muertos, controles bidi y U+2028/9 escapados y rutas y mensajes saneados en la salida de texto, `vendor.pinned` en minúsculas, ENOTDIR/ELOOP como «sin cola» en `doctor`); revisado sin graves ni medios, en `main` (PR #14).
4. 2026-11-29 — R7.2: barrido de `grun/launcher.py`, 5 leves (prueba de humo con `Popen` real, un worker por cola entre lanzadores del proceso, `last_error` a `None` tras lanzar, espera tras salir 0 sin consumir, log 0600 con su carpeta); revisado sin graves ni medios, en `main` (PR #13).
5. 2026-11-28 — R6.3: barrido de `grun/server.py`, 7 leves (`write_state` 0600 desde el principio, `single_instance` con `serve.lock_failed` y sin URL rancia, ruta antes que cuerpo, `queue_preview` acotado y con tipo por extensión, `Content-Length` con ceros, `Allow` en el 405, `api.unexpected` solo con el tipo); 422 tests.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
