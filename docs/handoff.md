<!-- galivelop-workflow v0.10.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/gw-update-0.9.1` (actualización del flujo 0.9.1 → 0.10.0, desde `origin/main`) |
| **Fase / tarea** | `0.1`-`0.4` y R5 (`grun.lock/1`) ya en `main` (PR #6, `c827879`). Esta rama solo trae el arreglo de los tests de la CLI de vendor con locale en español (R3.1) y el README al día. Presupuesto de compactaciones: 0 |
| **Último punto estable** | Flujo actualizado a v0.10.0 (`apply.py --update`; `AGENTS.md` y `CLAUDE.md` fusionados a mano; marcadores de `REVIEW.md`, `GLOSSARY.md`, bitácora y `gw-opt-tokens.md`); sin PR todavía. Antes: R6.3 en `d67b9ef` (sin revisar, sin PR); antes, PR #8 en `main` (`28d87b6`): R6.1 y R6.2 (`grun.run/1`). |
| **Siguiente paso** | Fase 3 de R6.1-R6.3: `bash .claude/gw/scripts/reviewed.sh` y `git push`, descripción del PR con la skill `pr`, y PR a `main` solo con la confirmación de la persona (CI en verde sobre el último commit). Retro decidida (P1 aplicada en `REVIEW.md`; P2 aplazada; P3-P4 para el flujo). Pendiente de la persona: `flock(1)` en `ollamaQueue.ts` de WMF y prueba en la Deck; `gve/grun.py` en GVE. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (424 tests; actionlint no instalado). |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Hecho (5 últimas)

1. 2026-11-28 — R6.3: barrido de `grun/server.py`, 7 leves (`write_state` 0600 desde el principio, `single_instance` con `serve.lock_failed` y sin URL rancia, ruta antes que cuerpo, `queue_preview` acotado y con tipo por extensión, `Content-Length` con ceros, `Allow` en el 405, `api.unexpected` solo con el tipo); 422 tests.
2. 2026-11-28 — R6.1: barrido de 4 leves: URL de Ollama con ruta/query/fragmento rechazada, `evict` mira `should_cancel` antes de cada `unload`, `holder` ante JSON hondo, `doctor` avisa de `busy()` desconocido (`doctor.machine_busy_undetermined`).
3. 2026-11-28 — PR #7: tests de `grun vendor` con idioma fijo y README al día, fusionado en `main`.
4. 2026-11-27 — R4.1: servidor base (`grun/server.py`): Host/Origin, tabla error→HTTP con tabla de la aplicación, rutas de cola y `health`, `serve.lock`/`serve.json` (sin revisar).
5. 2026-11-27 — R3.2: alias `GVOICE_STATE_HOME` retirado (gvoice ya usa `GALIVELOP_STATE_HOME`, confirmado por la persona).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
