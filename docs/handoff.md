<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/gw-update` (desde `origin/main`, 2026-12-08; actualización del flujo 0.10.0 → 0.10.2). Antes: `claude/flujo-release` (desde `origin/release/0.6` `cd943d9`, 2026-12-06). Formato de ramas nuevo: trabajo → PR → `release/<versión>` → `main` (AGENTS.md). |
| **Fase / tarea** | R12.5 (política de Ollama, D-24): hecha, revisada, retro decidida (Q-81, Q-82); en `release/0.6` por el PR #23 (fusión `cd943d9`, CI en verde, confirmada por la persona el 2026-12-06). Compactaciones: 0 de 1. |
| **Último punto estable** | En `release/0.6`: R12.5 (PR #23, `cd943d9`). En `main`: R12.4 (PR #22, `13edeac`). |
| **Siguiente paso** | Revisión de código de lo fusionado a mano (`AGENTS.md`, `.claude/settings.json`), `gw-opt-tokens` y retro, `reviewed.sh`, y PR de `claude/gw-update` (¿contra `release/0.6` o `main`? a decidir con la persona). Hecho: `apply.py --update` a v0.10.2, `AGENTS.md`/`CLAUDE.md` fusionados, gancho `PreToolUse` duplicado quitado; doctor sin FAIL, 731 tests OK. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde con P1 (730 tests, 2026-12-06). |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Hecho (5 últimas)

1. 2026-12-06 — R12.5: política de Ollama (`docs/protocol/ollama.md`), aviso de modelos sin titular de `gpu` en `status` y `doctor`, suite aislada del Ollama real; en `release/0.6` (PR #23).
2. 2026-12-05 — R12.4: plazas y recursos de la máquina (`grun/slots.py`, `grun hold` con varios recursos, `status` y `doctor`, Q-77); en `main` (PR #22).
3. 2026-12-05 — R12.1: inventario de ejecución de todos los repos de `Desarrollos` y diseño de la ampliación de `grun` a toda la máquina (ADR 0001, DDD §9, D-18..D-26, roadmap `0.6`/`0.7`); Q-35..Q-40 respondidas, Q-41..Q-44 abiertas.
4. 2026-12-01 — R8.3: barrido de leves de `worker.py`, `server.py`, esquema de cola, `jsonschema_lite`, `launcher.py`, `vendor.py` y `doctor.py` (6 commits, 474 tests). Decisiones por confirmar: `doctor` `queue.exists` sin cambiar; `attemptId` cadena|entero|null y `stoppedBy` cadena|entero; huérfano podado emite `cancelled`/`failed` según `cancelRequested`.
5. 2026-11-29 — R8.2: barrido de `grun/doctor.py`, 5 leves (carreras `busy()`/`holder()` y cola/`worker.lock`, `render` muestra `app`, surrogates sueltos escapados en texto y `--json`, bucle de symlinks o ENOTDIR como `doctor.queue_unreadable`); en la rama, sin revisar.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
