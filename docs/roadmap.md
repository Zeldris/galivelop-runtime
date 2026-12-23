# Roadmap: versiones de `gvrun`

Reparto de la escalera de hitos del [DDD](design/ddd.md) (§7, R0-R6) en versiones de `gvrun`, con las decisiones
D-1..D-26. Lo que se hace en otro repo (gimg, gvoice, WMF, GVE) no es una versión de `gvrun`: se apunta en la versión
de `gvrun` que lo hace posible.

Una fila nueva usa solo los estados `pendiente` y `en curso`; se cierra con `roadmap.py done <id>`.

Mientras la versión sea `0.x`, cada versión menor puede romper la interfaz de Python; los esquemas `gvrun.*/N` con
N ≥ 1 no cambian nunca (invariante 14). Cada versión se cierra con su check en verde, las tres fases antes de `main` y
una etiqueta `vX.Y.0`, con `__version__` (`gvrun/__init__.py`) en ese mismo número.

| Versión | Hito | Qué trae | Se da por cerrada cuando |
|---|---|---|---|
| — (F0) | R0 | DDD con D-1..D-17, estado actual verificado, este roadmap. Sin código | La persona aprueba el PR a `main` |
| — (en gimg) | R2 | gimg copia `machine_lock.py` de gvoice («Copiado de gvoice@<sha>») y pasa `held_fds` a sd.cpp (D-17). Va antes que `0.1` | Prueba en la Deck (persona) |
| `0.1` | R1 | El paquete `gvrun` (ver la sección `0.1`) con los tests de las invariantes 1-12 | Tests en verde |
| `0.2` | R3 | Lo que pida gvoice al vendorizar `gvrun`: herramienta de vendorizado con huella sha256, alias `GVOICE_STATE_HOME` retirado (D-1), script de desalojo de gvoice retirado (D-7) | Tests de gvoice en verde con `gvrun` vendorizado e invariante 13 |
| `0.3` | R4 | Base del servidor local (D-2), lanzador opcional `maybe_launch` (D-11), los ganchos de cola que necesita la imagen (D-6), `gimg doctor` llama a `gvrun doctor` (D-15). gimg borra su copia de `machine_lock.py` | Tests de gimg en verde con `gvrun` vendorizado e invariante 13 |
| `0.4` | R5 | Turno de Ollama: protocolo `gvrun.lock/1` publicado (D-13) e integración de `flock(1)` en `ollamaQueue.ts` de WMF (D-3) | Prueba de imagen, voz y texto a la vez en la Deck (persona) |
| `0.5` | R6 | `gvrun.run/1` publicado para GVE (D-13); `gvrun.trace/0` descartado (D-16); el turno de GVE (D-3) espera a que GVE llame a Ollama | GVE lo consume |
| `0.6` | R12 | Máquina ([ADR 0001](adr/0001-coordinar-toda-la-maquina.md), DDD §9): `gvrun hold`, registro y `gvrun status`, plazas `gvrun.slot/1` con `cpu`, política de Ollama | gimg, gdev, WMF y GVE pasan por `gpu`, y una prueba en la Deck con los cuatro a la vez sin coincidir (persona) |
| `0.7` | R13 | Cuotas de APIs: `gvrun.quota/1` y `gvrun quota` (D-25) | El cambio de proveedor de WMF lo consume |
| `0.10` | R14 | Renombrado `grun` → `gvrun` (persona, 2026-12-21): paquete, orden, variables `GVRUN_*`, ids de protocolo `gvrun.*`, esquemas, textos y documentación, sin alias (salvo `grun.resources/0`, añadido en R15.4); aviso por gvsd a los repos que lo consumen | Check en verde y avisos enviados |
| `0.11` | R15 | Ronda de pruebas: cobertura de líneas y ramas con `coverage` (solo desarrollo), tests inestables de `pending.md` y barrido de leves; mínimo del 90 % de líneas en el CI | Cobertura medida y por encima del mínimo; lo de la Deck apuntado como pendiente de la persona |
| `0.12` | R16 | Aplicación de front con Freya (estructura de `galivelop-ade`) e instalador, para ver y controlar lo que ofrece `gvrun`: `status`, `doctor`, cuotas, cola y esperas; pausar, reanudar, cancelar y liberar cuotas. Editar la configuración queda fuera | Se instala y se prueba en la Deck (persona) |
| `1.0` | — | Interfaz de Python estable: la primera versión tras `0.5` en la que no ha hecho falta romperla | `0.10`-`0.12` cerradas; sale de la beta (persona, 2026-12-21) |

## `0.1` «Paquete gvrun» (R1)

R1 es la extracción entera y no cabe en una sola tarea. Se parte en pasos con su propio commit, en este orden (cada
uno usa los anteriores). El estado se marca con `python3 .claude/gw/scripts/roadmap.py done <id>`.

| Id | Paso | Estado |
|---|---|---|
| R1.1 | **Soporte:** rutas (D-1, con `GALIVELOP_STATE_HOME` y el alias `GVOICE_STATE_HOME`), límites, errores con i18n y los códigos de D-14, escritura atómica y registro | hecho (2026-11-27) |
| R1.2 | **Candado de máquina:** el `machine_lock` de gvoice, con su titular y `held_fds` | hecho (2026-11-27) |
| R1.3 | **Cola:** la de gvoice más lo general de gimg (D-6): lotes, `move`, pausa, progreso, vista previa, `held`; orden por posición y luego id (D-4); `<data>/queue.json` sin migrar (D-10); huérfanas con `orphanCount` (D-5) | hecho (2026-11-27) |
| R1.4 | **Worker:** interfaz `Engine.run` (D-9), desalojo de Ollama al tomar el candado (D-7) y espera de memoria cancelable dentro del candado (D-8), con `ProfileLoader` sobre `machine_profiles/` (D-12) | hecho (2026-11-27) |
| R1.5 | **`gvrun doctor`** (D-15) | hecho (2026-11-27) |

El desalojo entra en `0.1`, no en `0.4`: gvoice retira su script en R3 (D-7) y necesita que `gvrun` ya lo haga.
`0.4` solo añade el turno de Ollama para los procesos que no son Python.

## `0.2` «Vendorizado» (R3)

| Id | Paso | Estado |
|---|---|---|
| R3.1 | **`gvrun vendor`:** copia con `VENDOR.json` y huella sha256, y su verificación (`docs/tasks/R3.1.md`) | hecho (2026-11-27) |
| R3.2 | **Alias `GVOICE_STATE_HOME` retirado** (D-1), cuando gvoice ya use `GALIVELOP_STATE_HOME` | hecho (2026-11-27) |
| R3.3 | **Barrido de leves:** función común de lectura de JSON que da el código `bad_*` ante `RecursionError`/`OSError` (`doctor`, `queue`, `vendor`), más los leves de `doctor.py` y `vendor.py` de `pending.md` | hecho (2026-11-27) |

## `0.3` «Servidor y lanzador» (R4)

Solo lo que vive en este repo; lo de gimg (borrar copias, `gimg doctor` que llama a `gvrun.doctor.diagnose`, usar el
servidor y el lanzador) lo hace la persona o una sesión en gimg, y se apunta en `pending.md`. Fuentes leídas de gimg
(solo lectura): `service.py` (`maybe_launch_worker`, l.190-217), `server.py` (tabla error→HTTP l.44-93, `_check_origin`
l.275-286, rutas de cola, `health` l.381-390).

| Id | Paso | Estado |
|---|---|---|
| R4.1 | **Servidor base** (`gvrun/server.py`, D-2): bind solo a `127.0.0.1`, comprobación de `Host`/`Origin`/`Sec-Fetch-Site` (`net.non_local_host`, invariante 11), `serve.lock` + `serve.json`, tabla error→HTTP genérica con tabla de la aplicación inyectable, `health` y rutas de cola (listar, vista previa, cancelar, mover, lotes, pausa, `clear`) | hecha (`docs/tasks/R4.1.md`) |
| R4.2 | **Ganchos de cola** (D-6): `Checks` (validación antes de encolar) y `Estimate` (`estimateMs` en la vista); `held` y `clean_pending` ya existen | hecho (2026-11-27) |
| R4.3 | **Lanzador** (`gvrun/launcher.py`, D-11): `maybe_launch(queue, command, log, ...)` desde `maybe_launch_worker`, con la cola y el comando inyectados | hecha (`docs/tasks/R4.3.md`) |
| R4.4 | **Invariante 13:** respuestas de `/api/queue` fijadas como ejemplo y validadas contra `gvrun.queue/0` | hecha (`docs/tasks/R4.4.md`) |

Bloqueo externo: R2 (gimg con `machine_lock.py` y `held_fds`) no está en el checkout de gimg; sin él, «gimg borra su
copia de `machine_lock.py`» no tiene objeto y la prueba de gimg de la versión no se puede dar.

## `0.5` «GVE» (R6)

| Id | Paso | Estado |
|---|---|---|
| R6.1 | **Barrido de `ollama.py`:** URL con ruta/query/fragmento rechazada, `evict` mira `should_cancel` antes de cada descarga, `holder` ante JSON hondo, `doctor` avisa de `busy()` desconocido | hecho (2026-11-28) |
| R6.2 | **Protocolo `gvrun.run/1`** (D-13): `schemas/gvrun.run.1.json`, `docs/protocol/gvrun.run.1.md`, el worker escribe `/1`; D-16 cerrada (no hay `gvrun.trace/0`); D-3 para GVE aplazada (hoy GVE no llama a Ollama). El lector `gve/gvrun.py` es de GVE | hecha (`docs/tasks/R6.2.md`) |
| R6.3 | **Barrido de `gvrun/server.py`** (leves de la revisión de R4.1-R4.2 en `pending.md`): ventana de umask antes del `chmod` 0600 en `write_state`; OSError crudos y URL rancia en `single_instance`; `_dispatch_one` lee el cuerpo antes de enrutar (415 en vez de 404/405); `queue_preview` (ruta relativa contra el cwd, `image/png` fijo, sin tope); `Content-Length` con ceros; 405 sin `Allow`; `api.unexpected` con el texto de la excepción. Cada arreglo con `red-without-fix.sh` (P2 de la retro) | hecho (2026-11-28) |
| R6.4 | **Leves de la revisión de bloque R6.3** (`gvrun/server.py`): `mkdir` del padre dentro del try de `serve.lock_failed`; `write_state` por `fsutil.write_json(mode=0o600)` (cierra el fd y hace fsync del directorio); `queue_preview` abre con `O_NONBLOCK` y rechaza lo no regular (FIFO); `api.preview_too_large` pasa de 413 a 500; `add_route` rechaza con `ValueError` un método fuera de `ALLOWED_METHODS`; `Allow` del 405 de `send_error` según las rutas del camino; claves i18n en orden; `_alive` documenta el pid reutilizado | hecho (2026-11-29) |

## `0.6` «Máquina» (R12)

`gvrun` pasa a coordinar todo lo que corre en la máquina ([ADR 0001](adr/0001-coordinar-toda-la-maquina.md),
[inventario](design/inventario-ejecucion.md), DDD §9, D-18..D-26). Primero la GPU en todas las aplicaciones.

| Id | Qué | Estado |
|---|---|---|
| R12.1 | **Diseño:** inventario de ejecución, ADR 0001, DDD borrador 3 (§9, D-18..D-26), glosario y este roadmap. Sin código | hecho en la rama (Q-35..Q-44 respondidas) |
| R12.2 | **`gvrun hold gpu -- <orden>`** (D-22): titular escrito, descriptores heredados por la orden, espera cancelable, `--timeout`, `--evict-ollama` (D-7); invariante 18 | hecho en la rama (`docs/tasks/R12.2.md`) |
| R12.3 | **Registro y `gvrun status`** (D-23): `gvrun.app/0`, esperas en `<state>/waiting/`, `gvrun.status/0` en texto y JSON; `gvrun doctor` avisa de puertos repetidos y registros muertos | hecho en la rama (`docs/tasks/R12.3.md`) |
| R12.4 | **Plazas** (D-20, D-21): `gvrun.slot/1`, `resources.json`, recurso `cpu`, varios recursos en orden fijo en `gvrun hold`; invariantes 15-17 | hecho 2026-12-05 (`docs/tasks/R12.4.md`; PR #22) |
| R12.5 | **Política de Ollama** (D-24): documento de la política; `gvrun doctor` y `gvrun status` avisan de modelos cargados sin titular de `gpu` | hecho (2026-12-05; (`docs/tasks/R12.5.md`)) |

**Tareas externas** (las hace cada repo, no `gvrun`; Q-44: cuando la pieza de `gvrun` está en `main`, la persona abre una sesión en ese repo con el texto de su
tarea externa):
- **gimg:** tomar `gpu` (R2, D-17: sigue sin hacer en su `main`); con R12.3, registrarse. Petición P-9b9n0p.
- **gdev:** bancos, tareas y `llama-server` dentro de `gvrun hold gpu` (o con `gvrun` vendorizado); su unidad de Ollama,
  única de la máquina (D-24, Q-41). Petición P-mvh8ye.
- **WMF:** `ollamaQueue.ts` y la cola de embeddings por `gvrun.lock/1` o `gvrun hold gpu` (R5, D-3);
  `image-generator/scripts/generar.sh` con `gvrun hold gpu --evict-ollama`. Petición P-m02eeb.
- **GVE:** pasar del puerto 8765, que es de gvoice, a otro (8766, por ejemplo; Q-42); pasar por `gpu` cuando llame a Ollama. Petición P-23zqj4.
- **gworld:** comprobar que su copia de `gvrun.lock/1` cumple el protocolo, o vendorizar `gvrun`. Petición P-4tkdph.
- **Instalador-WMF-Tarkor:** usar el Ollama de la máquina cuando ya existe y no levantar un segundo (D-24, Q-41). Petición P-6mrwj2.
- **`scripts/abrir-opencode.sh`** (en `Desarrollos`, fuera de los repos): quitar `OLLAMA_KEEP_ALIVE=-1` y no arrancar
  otro Ollama (D-24, Q-41). Sin repo: lo cambia la persona.
- **Galivelop-workflow:** sumar el gasto de Claude Code de todos los repos (D-26, Q-43); el check pesado dentro de
  `gvrun hold cpu`, cuando exista R12.4 (opcional). Petición P-eqgdxr.
- **ADE (T18, T27) y GVTerm (T23):** leer `gvrun status --json`. Peticiones P-pqw2yy (ADE) y P-wttvg0 (GVTerm).
- **forge:** su `QueuePort` y su `MachinePort` sobre `gvrun` cuando tenga código. Aviso A-yw2cz3.

## `0.7` «Cuotas» (R13)

| Id | Qué | Estado |
|---|---|---|
| R13.1 | **`gvrun.quota/1`** (D-25) y `gvrun quota take <proveedor> --cost N`: contador por ventana con `flock`; límites de cada proveedor con su fecha y su fuente | hecho (2026-12-21) |
| R13.2 | **Cliente de referencia en TypeScript** en el documento del protocolo, para el cambio de proveedor de WMF (`backend/src/lib/aiProviders/orchestrator.ts`) | hecho (2026-12-21) |
| R13.3 | **Barrido de leves de `gvrun hold`** (retro de R12.3, R2): en `gvrun/hold.py`, Ctrl-C antes del `fork` de `Popen` (`sigpending()`) y Ctrl-C de terminal justo tras acabar la orden; en `tests/test_hold.py`, los tres tests que pasan sin su arreglo (coma decimal, `128+n`, descriptor heredado). Las cinco entradas de `pending.md` de R12.2 sobre `hold`; Q-55 queda fuera (diseño) | hecho (2026-12-21) |
| R13.4 | **Barrido de leves de `gvrun status`** (retro de R12.4, S1; Q-79): en `gvrun/status.py`, la cola inexistente o ilegible en texto; `GVRUN_OLLAMA_URL` con credenciales a la vista; la capacidad de `gpu` repetida a mano; y todo `GvrunError` de `slots.known()` tratado como `bad_resources`, con la sonda `LOCK_SH` que puede hacer avisar a un `gvrun hold`. Las entradas de `pending.md` que nombran `gvrun/status.py` (la de las dos peticiones a Ollama la arregló R12.5). Ampliada con las 5 leves de la revisión de R12.5 (retro de R12.5, S1; Q-82): dos frases de `docs/protocol/ollama.md`, `closed_url` repetido en tres tests, la prueba de humo de `/api/ps` contra el Ollama real, el docstring de `gvrun/doctor.py`, la `description` de `warnings` en el esquema y la variable `names` de `ollama.evict` | hecho (2026-12-21) |

## `0.8` (por definir)

| Id | Qué | Estado |
|---|---|---|
| R13.5 | **Barrido de leves de `gvrun doctor`** (retro de R13.1, P2): en `gvrun/doctor.py`, el aviso de plaza solo cuando `busy` da `None`; el texto de `doctor.slot_busy_undetermined`, los 64 problemas de una carpeta ilegible y el sondeo repetido; el docstring que no dice que `diagnose` hace un `GET /api/ps` (si R13.4 lo arregla antes, sale de aquí). Las entradas de `pending.md` que nombran `gvrun/doctor.py`, salvo la aceptada de R8.2. Y la leve de R13.4 de las credenciales de `GVRUN_OLLAMA_URL` (`gvrun/ollama.py` `check_local`; retro de R13.4, S1; Q-117) | hecho (2026-12-21) |
| R13.6 | **Orden `gvrun` en el `PATH`** (Q-110): instalar un envoltorio `gvrun` para que la use el cliente TypeScript de WMF; sin ella solo avisa y deja llamar. Regla de instalación (P-hbeekq, Q-115): si hay un AppImage, queda en `~/Desktop/galivelop-apps/` (crear la carpeta), la entrada de menú, el icono y la actualización apuntan ahí y actualizar lo reemplaza sin copias | hecho (2026-12-21) |
| R13.7 | **Barrido de leves de `gvrun quota`** (retro de R13.6, S1): las entradas de `pending.md` de los tramos A y B de R13.1 en `gvrun/quota.py`, `gvrun/quota_cli.py`, sus esquemas y sus tests; las observaciones quedan fuera | hecho (2026-12-21) |
| R13.8 | **Leer el perfil de máquina de `gmod`** (P-6vq9c6, de galivelop-models; Q-120): `gvrun doctor` lee `gmod.machine/0` (`gmod detect --json`), con un test sobre un ejemplo de la salida; el `ProfileLoader` (D-12) sigue con los límites (Q-123 a, Q-124 a). La Entrega es un commit en `main` | hecho (2026-12-21) |

## `0.9` (por definir)

| Id | Tarea | Estado |
|---|---|---|
| R13.9 | **Barrido de leves de `gvrun/registry.py`** (retro de R13.8, S1; Q-126): `registered` escribe el alta antes de su `try`; `port=` acepta cualquier valor | hecho (2026-12-21) |

## `0.10` «Renombrado a gvrun» (R14)

| Id | Tarea | Estado |
|---|---|---|
| R14.1 | **Renombrar `grun` a `gvrun`** en el paquete, la orden, las variables, los esquemas y protocolos, los textos, los tests y la documentación (`GRUN_X` → `GVRUN_X`, `GrunError` → `GvrunError`, como en gvig); la carpeta de estado `galivelop` no cambia | hecho (2026-12-21) |
| R14.2 | **Avisar por gvsd** a los repos que usan `grun` (WMF, gvoice, gimg/gvig, evaluator, developer, worlds, ADE, GVTerm, forge, gw) del cambio de nombre y de ids; actualizar las peticiones abiertas | hecho (2026-12-21) |

## `0.11` «Pruebas» (R15)

| Id | Tarea | Estado |
|---|---|---|
| R15.1 | Medir cobertura con `coverage` y marcar lo que no se cubre | hecho (2026-12-22) |
| R15.2 | Cubrir lo que falte y arreglar los tests inestables de `pending.md` | hecho (2026-12-22) |
| R15.4 | **`resources.json` con el nombre antiguo** (P-91a8zn): `gvrun` lee también `grun.resources/0`, `__version__` pasa a `0.11.0` y se corrige la regla 6 de los avisos. La etiqueta `v0.11.0`, al cerrar la versión en `main` | hecho (2026-12-23) |
| R15.3 | Barrido de leves de `pending.md` que elija la persona | pendiente |

## `0.12` «Front» (R16)

| Id | Tarea | Estado |
|---|---|---|
| R16.1 | Diseño del front y del instalador (ADR), con `galivelop-ade` como referencia | pendiente |
| R16.2 | App de lectura: `status`, `doctor`, cuotas, cola y esperas | pendiente |
| R16.3 | Controles: pausar, reanudar, cancelar y liberar cuotas | pendiente |
| R16.4 | Instalador con Freya. La app queda en `~/Desktop/galivelop-apps/`, como las demás de Galivelop (persona, 2026-12-23; regla en `README.md`) | pendiente |

## Bloqueos externos

- La validación con gart espera a que gart actualice el namespace `gvrun` (P-1xkevx); `gmod.machine/0` ya se lee
  (R13.8) y el paso a `gmod.machine/1` espera a que gmod cierre H6 (P-gx3rbe, cerrada el 2026-12-20). Ninguno bloquea
  `0.1`-`0.3` (D-12).
- Las prioridades entre aplicaciones son de galivelop-forge (D-4) y no tienen versión aquí.
