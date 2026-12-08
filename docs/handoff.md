<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/gvsd` (desde `claude/cierre-0-6` + merge de `origin/release/0.7` `08c3778`, 2026-12-08). Formato: trabajo → PR → `release/<versión>` → `main` (AGENTS.md); versión en curso: `release/0.7`. |
| **Fase / tarea** | 0.7: GVSDealer activado (`gvsd.enabled: true` en `.claude/gw.json`, skills `gvsd-inbox` y `gvsd-send` instaladas con `gvsd.py skills-install`; Inbox de `zeldris/galivelop-runtime` vacío). Ramas locales puestas al día con `origin` (2026-12-08). Compactaciones: 0 de 1. |
| **Último punto estable** | En `main`: 0.6 (R12.5, PR #23 → `release/0.6` → PR #26, `bb11404`). |
| **Siguiente paso** | Retro `docs/records/retro-2026-12-08-gvsd.md` presentada (P1, P2 al flujo), a la espera de la decisión de la persona; con ella: línea `**Estado:**`, `reviewed.sh`, PR de `claude/gvsd` a `release/0.7` y fusionar con el CI en verde. Luego, siguiente tarea de 0.7 (`roadmap.py list`). Pendiente: R13.3 y R13.4, test inestable, instalador con Freya, `discover -s tests -t .` y el aviso de prefijo de `doctor` con las skills de gvsd (`pending.md`). |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (731 tests, 2026-12-08, sobre el merge con `release/0.7`). |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Hecho (5 últimas)

1. 2026-12-08 — GVSDealer activado en el repo (`gvsd.enabled`, skills `gvsd-inbox`/`gvsd-send`) sobre el flujo v0.10.2 de `release/0.7`.
2. 2026-12-06 — R12.5: política de Ollama (`docs/protocol/ollama.md`), aviso de modelos sin titular de `gpu` en `status` y `doctor`, suite aislada del Ollama real; en `main` (PR #23 → `release/0.6` → PR #26).
3. 2026-12-05 — R12.4: plazas y recursos de la máquina (`grun/slots.py`, `grun hold` con varios recursos, `status` y `doctor`, Q-77); en `main` (PR #22).
4. 2026-12-05 — R12.1: inventario de ejecución de todos los repos de `Desarrollos` y diseño de la ampliación de `grun` a toda la máquina (ADR 0001, DDD §9, D-18..D-26, roadmap `0.6`/`0.7`); Q-35..Q-40 respondidas, Q-41..Q-44 abiertas.
5. 2026-12-01 — R8.3: barrido de leves de `worker.py`, `server.py`, esquema de cola, `jsonschema_lite`, `launcher.py`, `vendor.py` y `doctor.py` (6 commits, 474 tests). Decisiones por confirmar: `doctor` `queue.exists` sin cambiar; `attemptId` cadena|entero|null y `stoppedBy` cadena|entero; huérfano podado emite `cancelled`/`failed` según `cancelRequested`.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
