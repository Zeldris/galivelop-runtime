# Inventario de ejecución de la máquina (2026-12-05)

Qué se ejecuta, en cada repo de `~/Desktop/Desarrollos`, que compita por un recurso de la máquina, y qué
coordinación tiene hoy. Es la base de la ampliación de `gvrun` a toda la máquina ([ADR 0001](../adr/0001-coordinar-toda-la-maquina.md),
DDD §9). Se hizo leyendo código, documentos y ramas, sin ejecutar nada; lo marcado *(sin comprobar)* es inferencia.
Las rutas son relativas a la carpeta de cada repo.

## Por recurso

| Recurso | Quién lo usa | Coordinación hoy |
|---|---|---|
| GPU y RAM | gimg, gvoice, `image-generator/scripts/generar.sh` de WMF, gdev, GVE, forge (futuro) | `gpu.lock` solo en gvoice y gworld (y `gvrun`); gimg, gdev, WMF y GVE no lo toman |
| Ollama (`127.0.0.1:11434`) | gdev (lo arranca y configura), WMF, gworld, instalador de WMF, `scripts/abrir-opencode.sh` | Cada uno con su política; chocan (ver «Choques») |
| APIs LLM en la nube | WMF (cambio de proveedor en scripts de siembra y destilación), VeriNews (en producción, fuera de la máquina) | Sin contador de cuota local |
| Claude Code | `claude-repo.sh`, sesiones, subagentes y worktrees de cada repo | Ledger y tope de subagentes por repo y por sesión; nada global |
| CPU y disco | `cargo build` del ADE, del instalador de GVTerm y del spike; el check del flujo; QA con Playwright | `check.lock` por repo; nada entre repos |
| GitHub Actions | Todos los repos; Pages + IndexNow del Portal; tarea semanal del Portal | Fuera de la máquina |

## Por repo

**galivelop-image-generator (gimg).** `sd-cli` como subproceso (`gimg/engine_sdcpp.py:557`, grupo de procesos,
muerte por tope); worker `python -m gimg work`; servicio en `127.0.0.1:8737` (`gimg/service.py:33`) que lanza el
worker cada 2 s. Cola propia con `flock`, cancelación, pausa, huérfanas, progreso, `worker.lock` y espera por
memoria; guarda de Ollama `engine.ollama` = `abort|unload|ignore`. **No toma el candado de máquina**: R2 sigue sin
hacer en su `main`. Su rama `hojas-repos` va muy por delante de `main`.

**galivelop-voice-generator (gvoice).** `qwentts` (Vulkan o CPU, `gvoice/engine_qwentts.py`) y `ffmpeg`
(`gvoice/effects.py:117`); worker; interfaz en `127.0.0.1:8765` (`gvoice/server.py:27`). Toma `gpu.lock`
(`gvoice/machine_lock.py`). Su núcleo de cola sigue siendo «Copiado de gimg@fa1076e» (`gvoice/worker.py:4`): R3 sin
hacer en su `main`.

**galivelop-developer (gdev, gvc).** Arranca `ollama serve` en 11434 (`gdev/server.py`) y escribe la unidad
`galivelop-ollama.service` de systemd de usuario (`gdev/migrate.py:131`), con `NUM_PARALLEL=1` y
`MAX_LOADED_MODELS=1`. Descarga de Ollama modelos de otras apps (con confirmación, `gdev/task.py:166-187`), lanza
`llama-server`, Aider en worktrees (`gdev/task.py:277`) y unos 25 bancos (`gdev/bench_*.py`). Vigilancia de
temperatura y memoria en `gdev/inference/watch.py` (corte a 85 °C, 1 GiB libre, 2 GiB de swap; pausa a 70 °C).
**No toma `gpu.lock`.** Es el mayor consumidor de la GPU.

**galivelop-evaluator (GVE).** `gve serve` en `127.0.0.1:8765` (`gve/server.py:454`, `start.sh:7`); órdenes en
serie por un `threading.Lock` (`RUN_LOCK`); checks con `Popen(shell=True)` y tope (`gve/proc.py:28`). Sin
persistencia de trabajos ni `gpu.lock`.

**galivelop-worlds (gworld).** Embeddings `bge-m3` por Ollama (`gworld/ollama.py`) envueltos en su propia copia de
`gvrun.lock/1` (`gworld/machine_lock.py`, `ollama.py:52`). Pide a `gvrun` un turno de embeddings
(`docs/questions.md:64`) y el narrador NAR-1 pasará por el turno de Ollama (`docs/plan.md:103`).

**galivelop-forge.** Sin ejecución todavía. Su DDD manda el entrenamiento por la cola y el candado de `gvrun`
(`docs/ddd.md:64-77`) y su `0.3.0` está bloqueada por `gvrun` (`QueuePort`, `MachinePort`; `docs/roadmap.md:12,77`).

**galivelop-models (gmod), galivelop-artifacts (gart), galivelop-watch.** No ejecutan trabajo. gmod tiene
`detect_hardware` y las reglas de memoria, útiles para decidir si un trabajo cabe; gart, el vendorizado con
`VENDOR.json`; gvwatch lee los registros de vigilancia de gdev.

**galivelop-ade y galivelop-ade-spike.** Hoy casi no ejecutan nada (solo `git`). Su roadmap prevé ver el candado
(T18, «quién lo tiene y quién espera»), arrancar y vigilar servicios de un manifiesto (T27), sesiones en paralelo con
su gasto (T14, T31) y una versión de `gvrun.lock/1` para Windows (pendiente de preguntar). Sus compilaciones de cargo
(14 GB y 3,7 GB) corren en el contenedor `gvade-build`.

**galivelop-terminal (GVTerm).** Mod de Claude Code (`mod/hooks/register.tsx`): detecta IA local en 11434, 8080 y
1234, consulta el CI con `gh` cada 5 min y lleva un registro en memoria del trabajo en segundo plano (subagentes,
shells, cron) con tokens y coste (`docs/adr/0004-registro-propio-de-segundo-plano.md`). T23 (modelos locales en esa
tabla) pendiente. Compilación de su instalador: 13 GB.

**World-Maker-Fantasy (WMF) y sus worktrees** (`WMF-60cc6b6`, `WMF-gve`, `WMF-imagenes`). Backend TypeScript con
cola de Ollama en memoria (`backend/src/lib/ollamaQueue.ts`, concurrencia 1, guardia de 150 s tras la que el `fetch`
sigue vivo) y otra de embeddings; `worldTick` llama al LLM fuera del turno del jugador; puertos 3001 (en `0.0.0.0`),
5173 y 5432 (contenedor `tarkor-postgres`). `image-generator/scripts/generar.sh` lanza `sd-cli` hasta 55 min, con
guardas de memoria y `LIBERAR_OLLAMA=1`, sin candado. Cambio de proveedor en la nube
(`backend/src/lib/aiProviders/orchestrator.ts`: Cerebras, Mistral, SambaNova, Cloudflare, Gemini, Groq) sin
contador de cuota. **No usa `gvrun.lock/1`**: R5 sigue sin hacer en WMF. Los worktrees comparten puertos y no pueden
correr a la vez.

**Instalador-WMF-Tarkor.** Tauri: Ollama propio o externo (`app/nucleo/src/ollama.rs`, `procesos.rs`), descargas de
motor y de modelos de varios GB, `OLLAMA_MAX_QUEUE=16`.

**Galivelop-workflow.** `check.lock` por repo (`scripts/check.sh`, `scripts/check-green.sh`), tests en paralelo
(`testJobs`), tope de subagentes por sesión (`scripts/subagent-cap.py`), ledger de tokens por repo
(`docs/metrics/ledger.jsonl`). Nada entre repos.

**Portal-Galivelop.** Compilación con Vite, QA con Playwright en el puerto 4175, despliegue a Pages con IndexNow y
la tarea semanal del domingo (`docs/runbooks/tarea-semanal.md`). Recibe imágenes y audio de gimg y gvoice por
pedidos a mano.

**galivelop-client-catcher, galivelop-client-center.** Ejecución bajo demanda (CLI, HTTP local, MCP) y scripts de
un solo uso; client-catcher ya tiene un candado por almacén (`opportunity_intel/locking.py`). Sin GPU ni APIs. La
numeración de facturas de client-center es un recurso compartido y no tiene candado (`scripts/factura.py:195-199`,
comprobado el 2026-12-08; Aviso A-ha6cm0).

**VeriNews_AI.** Backend en Render y frontend en Vercel: fuera de la máquina. **Labs-Log-Detective, Zeldris,
galivelop-marketplace, GVW-Presentation:** sin ejecución que coordinar.

**Fuera de los repos.** `claude-repo.sh` abre sesiones de Claude Code sin tope entre ellas;
`scripts/abrir-opencode.sh` arranca Ollama con `OLLAMA_KEEP_ALIVE=-1`. En la máquina, el 2026-12-05: Ollama por
systemd de usuario, los contenedores `tarkor-postgres`, `gvterm-dev` y `gvade-build`, 8 procesos de Claude Code, un
servicio en el puerto 8081 sin dueño identificado, sin cron.

## Choques

1. **Puerto 8765:** gvoice y GVE lo usan por defecto.
2. **`gpu.lock` lo respetan solo gvoice, gworld y `gvrun`:** gimg, gdev, WMF y GVE pueden coincidir en la GPU con
   ellos y entre sí.
3. **Política de Ollama:** gdev deja un modelo cargado cada vez, WMF quiere el narrador caliente (`keep_alive` de
   5 y 30 min), `abrir-opencode.sh` fija `KEEP_ALIVE=-1`, gdev y el turno de `gvrun` descargan modelos ajenos, y el
   instalador puede levantar un segundo Ollama.
4. **Tres copias del núcleo de cola:** gimg, gvoice (divergidas) y la de WMF en TypeScript.

## Sin revisar a fondo

`.opencode` de WMF; `fuentes.json` de la skill del Portal; el detalle de la rama `hojas-repos` de gimg. Comprobados el
2026-12-08: la numeración de client-center no tiene candado (A-ha6cm0) y el candado de gvoice escribe `gvrun.lock/0`
hasta que revendorice (P-pr8qdt).
