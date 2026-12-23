<!-- galivelop-workflow v0.11.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `claude/marca-video` (desde `release/0.11`), PR a `release/0.11`. Formato: trabajo → PR → `release/<versión>` → `main` (AGENTS.md). |
| **Fase / tarea** | `0.11` «Pruebas» (R15). R15.1 y R15.2 fusionadas. Esta rama lleva las dos Peticiones: P-rw3xen (skill `gw-media-video` y `docs/marca.md`, motivo decidido en Q-133) y P-91a8zn (R15.4, `docs/tasks/R15.4.md`). Las dos, hechas y revisadas (5 leves, arreglados); falta que la persona decida la retro (Q-135 a Q-138) y el PR. Queda R15.3. Presupuesto de compactaciones: 1. |
| **Último punto estable** | En `main`: 0.10 (PR #53). |
| **Siguiente paso** | Respuesta de la persona a Q-135 a Q-138 (`docs/records/retro-2026-12-23-r15-4.md`, pendiente); aplicar lo aprobado, `reviewed.sh`, push, CI en verde y PR a `release/0.11`. Fusionado: `gvsd deliver P-rw3xen --commit <sha>`; en la Deck, `resources.json` con `{"schema": "grun.resources/0", "capacity": {"cpu": 2}}`; aviso corregido a los seis repos de la regla 6. P-91a8zn se entrega con la etiqueta `v0.11.0` (cuándo, Q-138); recomendado, tras R15.3 (los cuatro leves de `gvrun/hold.py`, Q-130) y el cierre en `main`. Al empezar cada sesión, `gvsd inbox`. |
| **Check** | `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`: verde (cierre de 0.10, 2026-12-22). |

## Autoría

Ningún commit hace referencia a Claude: antes del primer commit de cada sesión,
`git config user.name "Álvaro García Graña"` y `git config user.email` con el correo de la cuenta de GitHub de la persona (no se escribe en el repo); `agentSignatures: false`.
La rama se reescribió el 2026-11-27 (autor y firmas) con permiso de la persona; `main` no se tocó.

## Para la próxima publicación

`0.1` (R1) con los tests de las invariantes 1-12.

## Peticiones abiertas (gvsd)

Enviadas el 2026-12-08 desde este repo (las cuatro últimas filas, en una segunda revisión); se cierran con `gvsd close <id>` tras comprobar la Entrega.

| Id | Destino | Qué | Tarea de `gvrun` |
|---|---|---|---|
| P-e1ae2w | gw | `doctor.py`: línea INFO de gvsd y sin aviso de prefijo en las skills de gvsd | retro de gvsd (P1, P2) |
| P-eqgdxr | gw | Propuestas de retros sin recoger: `change-size`, `merge-branch.sh` y el ledger, gasto de todos los repos, y otras | D-26, retros |
| P-m02eeb | world-maker-fantasy | `ollamaQueue.ts` y `generar.sh` por el turno de GPU (`LC_ALL=C` con `flock -w`) | R5, R12 |
| P-23zqj4 | evaluator | Lector de `gvrun.run/1` a `main`, puerto distinto del 8765 | R6.2, Q-42 |
| P-mvh8ye | developer | Bancos, tareas y `llama-server` dentro de `gvrun hold gpu` | R12 |
| P-4tkdph | worlds | Candado de GPU a `main` conforme a `gvrun.lock/1`, también en embeddings | R12 |
| P-6mrwj2 | instalador-wmf-tarkor | Usar el Ollama de la máquina si ya hay uno | D-24, Q-41 |
| P-3qnyfz | gw | `Stop`: no pedir commit con un subagente en marcha (2026-12-21) | retro de R13.4 (W1) |
| P-nrt8vc | gw | Trailer `Mechanical:` para que `change-size` no avise en commits puramente mecánicos (2026-12-21) | retro de R14.1 (W1) |
| P-kccpfa | gw | `Stop`: no pedir el CI si ya se está esperando (2026-12-21) | retro de R13.4 (W2) |
| P-1xkevx | gart | Namespace `gvrun` actualizado con los esquemas vigentes | validación con gart |
| P-bx0hdb | gw | Skill `retro`: con gvsd, enviar las propuestas generales aprobadas | retro de las Peticiones (P2) |
| A-yw2cz3 | forge (Aviso) | `gvrun` 0.6 en `main`: ya existe lo que esperan `MachinePort` y `QueuePort` | D-4 |
| A-ha6cm0 | client-center (Aviso) | La numeración de facturas (`scripts/factura.py:195-199`) no tiene candado | inventario §«Sin revisar» |
| P-r0td7b | shared-dealer | Volver a vendorizar gart cuando entregue P-1xkevx (su copia describe mal el namespace `gvrun`) | validación con gart |
| A-zh058g | world-maker-fantasy (Aviso) | Mistral sin API gratuita, DeepSeek-V3.1 fuera de SambaNova, `gemini-flash-latest` sin modelo fijo (`docs/research/quota-limits.md`) | R13.1, Q-98 |
| P-fgef5a | gw | Flujo v0.11.0: propuestas W1…W6 de la retro | retro de gw-update |
| P-kfs332 | gw | No repetir lo que imprime el gancho de inicio; aviso de bitácora larga | retro de R13.1 (W1, W2) |
| P-qga42k | gw | `review-scope.py` con la rama de versión como base en los PR a `release/<v>` | retro de la segunda revisión (R3) |
| P-wcs70s | gw | `gw-reviewer`: revisar sin anidar otro revisor | retro de R13.3 (W1) |
| P-rpq8y9 | gw | `gw-orchestrate-dealer`: tratar el worktree de un worker sin `cd` (2026-12-21) | retro de R13.7 (W1) |
| P-4r4m0h | gw | `metrics.py`: id de la tarea desde el asunto si no hay `Refs:` (2026-12-23) | retro de R15.2 (W1) |
| P-r4r9wf | gw | `measure.py --since`: elige mal la sesión tras un `/clear` (2026-12-23) | retro de R15.2 (W2) |
| A-v5bynj, A-04ck1j, A-e1w94y, A-d92qvf, A-56q3cg, A-gvbtc5 | world-maker-fantasy, image, voice, music y video-generator, social (Avisos) | `gvrun` instalado en la Deck (2026-12-23): cómo pedir turno de GPU y CPU, `checkWrapper` con salida sin `gvrun`, no anidar | R12, R13.6 |

Sin Repo: `Desarrollos/scripts/abrir-opencode.sh` sigue con `OLLAMA_KEEP_ALIVE=-1` y arranca su propio Ollama
(D-24, Q-41). Lo cambia la persona.

**`gvrun` en la Deck:** instalado el 2026-12-23 en `~/.local/bin/gvrun`; ejecuta esta copia del repo, así que la rama que haya
aquí es la que usan todos los proyectos: no dejar `gvrun/` a medias. `~/.local/bin/grun` (antiguo) está roto.
Las 2 plazas de `cpu` (Q-129) están **apartadas** desde el 2026-12-23: `resources.json` se llama `resources.json.apartado` y hay 1 plaza,
porque las copias viejas de `grun` (gvig) no aceptan `gvrun.resources/0`. Ese archivo no se
restaura tal cual (lleva el nombre nuevo y volvería a parar a gvig y gvoice): con R15.4 fusionada, se crea `resources.json` con
`{"schema": "grun.resources/0", "capacity": {"cpu": 2}}`. Desde entonces, **aquí no se cambia a una rama sin R15.4** (`main` hasta cerrar
la 0.11): su `gvrun` rechazaría el archivo en todos los proyectos.
Queda ver que los seis repos avisados lo aplican (`gvsd list`) y, en WMF, QA-553 (P-m02eeb).

## Peticiones aceptadas (gvsd)

- **P-rw3xen** (`galivelop-social-manage`, aceptada el 2026-12-22, Q-128): copiar entera
  `.claude/skills/gw-media-video/` del commit `6d6d8e1` de ese repo y escribir `docs/marca.md` (una página; lo no
  decidido se pregunta). Sin hacer vídeo. Se entrega con `gvsd deliver P-rw3xen --commit <sha>`; el detalle,
  `gvsd show P-rw3xen`.

- **P-91a8zn** (`galivelop-image-generator`, aceptada el 2026-12-23, Q-134): es R15.4. `gvrun` lee también
  `grun.resources/0`; se entrega con la etiqueta `v0.11.0`. `galivelop-voice-generator` lleva también copia antigua.

## Hecho (5 últimas)

1. 2026-12-22 — R15.2: cobertura de líneas del 99,12 %, mínimo del 90 % en el CI (`tests/coverage.sh`) y tests inestables arreglados.
2. 2026-12-21 — R14.2: avisos del renombrado `gvrun` a 13 repos y respuesta en 7 Peticiones.
3. 2026-12-21 — R13.8: `gvrun doctor` lee `gmod.machine/0` con `gmod detect --json` (P-6vq9c6); los límites siguen en el `ProfileLoader`.
4. 2026-12-21 — R13.7: barrido de leves de `gvrun quota` (esquemas que rechazan lo que `gvrun` rechaza, `now` fijo con `wait>0`, un objeto JSON también ante excepción o Ctrl-C).
5. 2026-12-21 — R13.6: `python3 -m gvrun install` escribe la orden `gvrun`; regla de AppImage en el README.

## Pendiente

Lo pendiente está en [`docs/records/pending.md`](records/pending.md); se añade y se quita allí.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`, `python3 .claude/gw/scripts/ci-local.py --validate`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
