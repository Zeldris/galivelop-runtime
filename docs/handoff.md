<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/q119-orden-versiones` (desde `origin/release/0.7`, `8097929`). Formato: trabajo → PR → `release/<versión>` → `main` (AGENTS.md). |
| **Fase / tarea** | Cierre de 0.7 (R13.1-R13.4 fusionadas en `release/0.7`; Q-119: a). PR de este cierre a `release/0.7` y después PR `release/0.7` → `main`, que se fusiona solo con la confirmación de la persona. R13.5 sin empezar. P-hbeekq aceptada (regla en R13.6). |
| **Último punto estable** | En `main`: 0.6 (R12.5, PR #23 → `release/0.6` → PR #26, `bb11404`). |
| **Siguiente paso** | Con el PR `release/0.7` → `main` en verde, pedir confirmación y fusionarlo. Después, `release/0.8` desde `main` y R13.5 con PR a ella. Al empezar cada sesión, `gvsd inbox`. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (863 tests, 1 omitido, 2026-12-21, R13.4). |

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
| P-m02eeb | world-maker-fantasy | `ollamaQueue.ts` y `generar.sh` por el turno de GPU (`LC_ALL=C` con `flock -w`) | R5, R12 |
| P-23zqj4 | evaluator | Lector de `grun.run/1` a `main`, puerto distinto del 8765 | R6.2, Q-42 |
| P-mvh8ye | developer | Bancos, tareas y `llama-server` dentro de `grun hold gpu` | R12 |
| P-4tkdph | worlds | Candado de GPU a `main` conforme a `grun.lock/1`, también en embeddings | R12 |
| P-6mrwj2 | instalador-wmf-tarkor | Usar el Ollama de la máquina si ya hay uno | D-24, Q-41 |
| P-3qnyfz | gw | `Stop`: no pedir commit con un subagente en marcha (2026-12-21) | retro de R13.4 (W1) |
| P-kccpfa | gw | `Stop`: no pedir el CI si ya se está esperando (2026-12-21) | retro de R13.4 (W2) |
| P-1xkevx | gart | Namespace `grun` actualizado con los esquemas vigentes | validación con gart |
| P-bx0hdb | gw | Skill `retro`: con gvsd, enviar las propuestas generales aprobadas | retro de las Peticiones (P2) |
| A-yw2cz3 | forge (Aviso) | `grun` 0.6 en `main`: ya existe lo que esperan `MachinePort` y `QueuePort` | D-4 |
| A-ha6cm0 | client-center (Aviso) | La numeración de facturas (`scripts/factura.py:195-199`) no tiene candado | inventario §«Sin revisar» |
| P-r0td7b | shared-dealer | Volver a vendorizar gart cuando entregue P-1xkevx (su copia describe mal el namespace `grun`) | validación con gart |
| A-zh058g | world-maker-fantasy (Aviso) | Mistral sin API gratuita, DeepSeek-V3.1 fuera de SambaNova, `gemini-flash-latest` sin modelo fijo (`docs/research/quota-limits.md`) | R13.1, Q-98 |
| P-fgef5a | gw | Flujo v0.11.0: propuestas W1…W6 de la retro | retro de gw-update |
| P-kfs332 | gw | No repetir lo que imprime el gancho de inicio; aviso de bitácora larga | retro de R13.1 (W1, W2) |
| P-qga42k | gw | `review-scope.py` con la rama de versión como base en los PR a `release/<v>` | retro de la segunda revisión (R3) |
| P-wcs70s | gw | `gw-reviewer`: revisar sin anidar otro revisor | retro de R13.3 (W1) |

Sin Repo: `Desarrollos/scripts/abrir-opencode.sh` sigue con `OLLAMA_KEEP_ALIVE=-1` y arranca su propio Ollama
(D-24, Q-41). Lo cambia la persona.

## Hecho (5 últimas)

1. 2026-12-21 — R13.3: barrido de leves de `grun hold` (señales en las ventanas de antes y después de la orden; tres tests que pasaban sin su arreglo).
2. 2026-12-21 — R13.2: cliente TypeScript de referencia en `docs/protocol/grun.quota.1.md`, con test que lo ejecuta con `node` contra `grun quota`.
3. 2026-12-21 — R13.1: `grun.quota/1`, CLI `grun quota`, cuotas en `status` y `doctor`, tabla de serie (Cerebras y Cloudflare); flujo a v0.11.0 (PR #32); PR a `release/0.7`.
4. 2026-12-08 — Segunda revisión de lo que `grun` necesita de otros repos (los 8 repos de gvsd sin mensajes, el inventario «Sin revisar» y las cuotas): P-gx3rbe (gmod), A-ha6cm0 (client-center), P-r0td7b (shared-dealer) y D-7 en el Hilo de P-pr8qdt; en `release/0.7` por el PR #31. Nadie tiene contador de cuota (WMF y VeriNews solo reaccionan al 429): es la entrada de R13.1.
5. 2026-12-08 — Peticiones de gvsd a 12 repos con lo que `grun` necesita (tareas externas de 0.2-0.6 y propuestas al flujo) y regla de enviarlas al momento (`.claude/gw/retro.md`); en `release/0.7` por el PR #30.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
