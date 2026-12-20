<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/gw-update-0.11.0` (desde `origin/release/0.7`, `f6b08b3`, 2026-12-20), PR a `release/0.7`. Formato: trabajo → PR → `release/<versión>` → `main` (AGENTS.md). R13.1 sigue en `claude/r13-1-quota` (tramo A hecho y revisado, `99c5758`). |
| **Fase / tarea** | 0.7: actualización del flujo 0.10.2 → v0.11.0 (`/gw-update`). Hecho: `apply.py --update --no-personal-notes` (117 archivos, `exec-default-signals.py` nuevo, gw.json a 0.11.0), CLAUDE.md tomado, marcas a v0.11.0 (AGENTS.md, REVIEW.md, GLOSSARY.md, bitácora, `.claude/gw/gw-opt-tokens.md`; las plantillas es no cambian nada más), skills de gvsd reinstaladas, `core.hooksPath` relativo. Q-100…Q-102 contestadas (lo recomendado). `doctor.py` sin FAIL (2 WARN previos: nombres privados y prefijo de las skills de gvsd); `apply.py --check` en sincronía. Presupuesto de compactaciones: 0. Compactaciones: 0 de 0. |
| **Último punto estable** | En `main`: 0.6 (R12.5, PR #23 → `release/0.6` → PR #26, `bb11404`). |
| **Siguiente paso** | Fase 1 hecha (diff trivial con `--base origin/release/0.7`, sin hallazgos, `Findings: 0`); `gw-opt-tokens` medido; retro escrita (`docs/records/retro-2026-12-20-gw-update-0-11-0.md`), presentada a la persona como Q-103 (P1) a Q-109 (W1…W6) en `docs/questions.md`, esperando su respuesta (lo aprobado de W sale con `gvsd send gw`). Luego `reviewed.sh`, descripción con la skill `pr`, PR a `release/0.7` y fusión con el CI en verde. Después, volver a `claude/r13-1-quota` (merge de `release/0.7`) y seguir con el tramo B de R13.1. `origin/claude/gw-update` tiene 2 commits de docs sin fusionar (README en inglés). Al empezar cada sesión, `gvsd inbox`. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (731 tests, 2026-12-20, flujo v0.11.0 aplicado). |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Peticiones abiertas (gvsd)

Enviadas el 2026-12-08 desde este repo (las cuatro últimas filas, en una segunda revisión); se cierran con `gvsd close <id>` tras comprobar la Entrega.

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
| P-bx0hdb | gw | Skill `retro`: con gvsd, enviar las propuestas generales aprobadas | retro de las Peticiones (P2) |
| A-yw2cz3 | forge (Aviso) | `grun` 0.6 en `main`: ya existe lo que esperan `MachinePort` y `QueuePort` | D-4 |
| P-gx3rbe | models | `gmod.machine/0` y `gmod detect --json` (con `schema`) como contrato estable con `grun` de consumidor | D-12, `ProfileLoader` |
| A-ha6cm0 | client-center (Aviso) | La numeración de facturas (`scripts/factura.py:195-199`) no tiene candado | inventario §«Sin revisar» |
| P-r0td7b | shared-dealer | Volver a vendorizar gart cuando entregue P-1xkevx (su copia describe mal el namespace `grun`) | validación con gart |
| P-qga42k | gw | `review-scope.py` con la rama de versión como base en los PR a `release/<v>` | retro de la segunda revisión (R3) |

En el Hilo de P-pr8qdt (gvoice) se añadió: su copia escribe `grun.lock/0` (pasa a `/1` al revendorizar) y D-7, retirar su script de desalojo.

Sin Repo: `Desarrollos/scripts/abrir-opencode.sh` sigue con `OLLAMA_KEEP_ALIVE=-1` y arranca su propio Ollama
(D-24, Q-41). Lo cambia la persona.

## Hecho (5 últimas)

1. 2026-12-08 — Segunda revisión de lo que `grun` necesita de otros repos (los 8 repos de gvsd sin mensajes, el inventario «Sin revisar» y las cuotas): P-gx3rbe (gmod), A-ha6cm0 (client-center), P-r0td7b (shared-dealer) y D-7 en el Hilo de P-pr8qdt. Nadie tiene contador de cuota (WMF y VeriNews solo reaccionan al 429): es la entrada de R13.1.
2. 2026-12-08 — Peticiones de gvsd a 12 repos con lo que `grun` necesita (tareas externas de 0.2-0.6 y propuestas al flujo) y regla de enviarlas al momento (`.claude/gw/retro.md`); en `release/0.7` por el PR #30.
3. 2026-12-08 — GVSDealer activado en el repo (`gvsd.enabled`, skills `gvsd-inbox`/`gvsd-send`) sobre el flujo v0.10.2; en `release/0.7` por el PR #29.
4. 2026-12-06 — R12.5: política de Ollama (`docs/protocol/ollama.md`), aviso de modelos sin titular de `gpu` en `status` y `doctor`, suite aislada del Ollama real; en `main` (PR #23 → `release/0.6` → PR #26).
5. 2026-12-05 — R12.4: plazas y recursos de la máquina (`grun/slots.py`, `grun hold` con varios recursos, `status` y `doctor`, Q-77); en `main` (PR #22).

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
