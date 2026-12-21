<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/r13-1-quota` (desde `origin/release/0.7`, `f6b08b3`, 2026-12-09), PR a `release/0.7`. Formato: trabajo → PR → `release/<versión>` → `main` (AGENTS.md). |
| **Fase / tarea** | 0.7: R13.1 (`grun.quota/1`), diseño cerrado (Q-83 a Q-99, todo lo recomendado; ficha `docs/tasks/R13.1.md`, D-25). Tramo A hecho y revisado (`grun/quota.py`, esquemas, 90 tests). Tramo B hecho y revisado (2026-12-21): CLI `grun quota` en `grun/quota_cli.py`, esperas `quota:<nombre>` en `grun.wait/0` y `status._waits`, `quotas` en `grun status`, `doctor.bad_quotas` y `doctor.quota_stale`, `docs/protocol/grun.quota.1.md`, GLOSSARY, `tests/test_quota_cli.py`. Tramo C hecho y revisado (2026-12-21): `grun/quota_table.py`; la revisión dio un hallazgo medio (tests que fallarían con la fecha real), arreglado. Aviso A-zh058g a WMF. Buzón de gvsd (2026-12-20): P-9b9n0p, P-pr8qdt y P-gx3rbe cerradas. Flujo a v0.11.0 en `release/0.7` (PR #32, `732f422`, 2026-12-21; retro aprobada, W1…W6 enviadas al flujo como P-fgef5a, a cerrar con su Entrega) y fusionado aquí. Presupuesto de compactaciones: 1. Compactaciones: 1 de 1. |
| **Último punto estable** | En `main`: 0.6 (R12.5, PR #23 → `release/0.6` → PR #26, `bb11404`). |
| **Siguiente paso** | `release/0.7` fusionada (flujo v0.11.0). Revisión del bloque del tramo A cerrada (opus, 2026-12-20, `Findings: 2`: estado compacto con cota en `_validate` y guarda al escribir; reloj atrasado en ventana fija; leves en `pending.md`). Tramo B hecho y revisado (opus, 2026-12-21, `Findings: 1`: el proceso muere por la señal que cancela `--wait`, como `grun hold`; leves en `pending.md`; CI verde en `26fe157`). Tramo C hecho (2026-12-21, revisado, `Findings: 1`: ningún test depende de la fecha real frente a la tabla de serie; leves en `pending.md`: `grun/quota_table.py` con Cerebras y Cloudflare, test de la tabla de serie). Ahora `/gw-opt-tokens`, retro y PR a `release/0.7`. Al empezar cada sesión, `gvsd inbox`. Pendiente: R13.3 y R13.4, test inestable, instalador con Freya, `discover -s tests -t .` (`pending.md`). |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (843 tests, 2026-12-21, arreglo de la revisión del tramo C de R13.1). |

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
| P-1xkevx | gart | Namespace `grun` actualizado con los esquemas vigentes | validación con gart |
| P-bx0hdb | gw | Skill `retro`: con gvsd, enviar las propuestas generales aprobadas | retro de las Peticiones (P2) |
| A-yw2cz3 | forge (Aviso) | `grun` 0.6 en `main`: ya existe lo que esperan `MachinePort` y `QueuePort` | D-4 |
| A-ha6cm0 | client-center (Aviso) | La numeración de facturas (`scripts/factura.py:195-199`) no tiene candado | inventario §«Sin revisar» |
| P-r0td7b | shared-dealer | Volver a vendorizar gart cuando entregue P-1xkevx (su copia describe mal el namespace `grun`) | validación con gart |
| A-zh058g | world-maker-fantasy (Aviso) | Mistral sin API gratuita, DeepSeek-V3.1 fuera de SambaNova, `gemini-flash-latest` sin modelo fijo (`docs/research/quota-limits.md`) | R13.1, Q-98 |
| P-qga42k | gw | `review-scope.py` con la rama de versión como base en los PR a `release/<v>` | retro de la segunda revisión (R3) |

Sin Repo: `Desarrollos/scripts/abrir-opencode.sh` sigue con `OLLAMA_KEEP_ALIVE=-1` y arranca su propio Ollama
(D-24, Q-41). Lo cambia la persona.

## Hecho (5 últimas)

1. 2026-12-08 — Segunda revisión de lo que `grun` necesita de otros repos (los 8 repos de gvsd sin mensajes, el inventario «Sin revisar» y las cuotas): P-gx3rbe (gmod), A-ha6cm0 (client-center), P-r0td7b (shared-dealer) y D-7 en el Hilo de P-pr8qdt; en `release/0.7` por el PR #31. Nadie tiene contador de cuota (WMF y VeriNews solo reaccionan al 429): es la entrada de R13.1.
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
