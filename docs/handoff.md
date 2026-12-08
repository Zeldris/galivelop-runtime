<!-- galivelop-workflow v0.10.2 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/peticiones-gvsd` (desde `claude/gvsd`, que ya está en `release/0.7` por el PR #29, 2026-12-08). Formato: trabajo → PR → `release/<versión>` → `main` (AGENTS.md); versión en curso: `release/0.7`. |
| **Fase / tarea** | 0.7: Peticiones de gvsd a otros repos con lo que `grun` necesita de ellos (13 mensajes, 2026-12-08; lista en «Peticiones abiertas»). GVSDealer ya en `release/0.7` (PR #29). Compactaciones: 0 de 1. |
| **Último punto estable** | En `main`: 0.6 (R12.5, PR #23 → `release/0.6` → PR #26, `bb11404`). |
| **Siguiente paso** | Retro `docs/records/retro-2026-12-08-peticiones-gvsd.md` presentada a la persona (P1 proyecto, P2 flujo), a la espera de su decisión; con ella: `**Estado:**`, aplicar lo aprobado, `reviewed.sh`, PR a `release/0.7` y fusionar con el CI en verde. Revisión de fase 1 hecha (diff solo de documentos, sin hallazgos). Luego, la siguiente tarea de 0.7 (`roadmap.py list`). Al empezar cada sesión, `gvsd inbox`: cerrar las Entregas de «Peticiones abiertas». Pendiente: R13.3 y R13.4, test inestable, instalador con Freya, `discover -s tests -t .` (`pending.md`). |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (731 tests, 2026-12-08, sobre el merge con `release/0.7`). |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Peticiones abiertas (gvsd)

Enviadas el 2026-12-08 desde este repo; se cierran con `gvsd close <id>` tras comprobar la Entrega.

| Id | Destino | Qué | Tarea de `grun` |
|---|---|---|---|
| P-e1ae2w | gw | `doctor.py`: línea INFO de gvsd y sin aviso de prefijo en las skills de gvsd | retro de gvsd (P1, P2) |
| P-eqgdxr | gw | Propuestas de retros sin recoger: `change-size`, `merge-branch.sh` y el ledger, gasto de todos los repos, y otras | D-26, retros |
| P-9b9n0p | image-generator | Tomar `gpu`, registrarse, `grun doctor` en `gimg doctor` | R2, R4, R12 |
| P-m02eeb | world-maker-fantasy | `ollamaQueue.ts` y `generar.sh` por el turno de GPU (`LC_ALL=C` con `flock -w`) | R5, R12 |
| P-23zqj4 | evaluator | Lector de `grun.run/1` a `main`, puerto distinto del 8765 | R6.2, Q-42 |
| P-mvh8ye | developer | Bancos, tareas y `llama-server` dentro de `grun hold gpu` | R12 |
| P-4tkdph | worlds | Candado de GPU a `main` conforme a `grun.lock/1`, también en embeddings | R12 |
| P-6mrwj2 | instalador-wmf-tarkor | Usar el Ollama de la máquina si ya hay uno | D-24, Q-41 |
| P-pqw2yy | ade | T18 y T27 leen `grun status --json` | R12.3 |
| P-wttvg0 | terminal | T23 lee también `grun status --json` | R12.3 |
| P-1xkevx | gart | Namespace `grun` actualizado con los esquemas vigentes | validación con gart |
| P-pr8qdt | voice-generator | Volver a vendorizar `grun` desde 0.6 y registrar el servidor | R3, R12.3 |
| A-yw2cz3 | forge (Aviso) | `grun` 0.6 en `main`: ya existe lo que esperan `MachinePort` y `QueuePort` | D-4 |

Sin Repo: `Desarrollos/scripts/abrir-opencode.sh` sigue con `OLLAMA_KEEP_ALIVE=-1` y arranca su propio Ollama
(D-24, Q-41). Lo cambia la persona.

## Hecho (5 últimas)

1. 2026-12-08 — GVSDealer activado en el repo (`gvsd.enabled`, skills `gvsd-inbox`/`gvsd-send`) sobre el flujo v0.10.2; en `release/0.7` por el PR #29.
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
