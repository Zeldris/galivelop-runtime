# DDD: galivelop-runtime (borrador 3, 2026-12-05)

> Borrador 2 (F-1): corregido y ampliado tras comprobarlo contra gimg, gvoice, gart, gmod, forge y WMF. Lo
> comprobado, con sus rutas, está en [estado-actual.md](estado-actual.md). Las preguntas de §8 están respondidas
> (todas con su recomendación) y recogidas en «Decisiones» (D-1..D-17).
>
> Borrador 3 (R12.1): `gvrun` pasa a coordinar todo lo que corre en la máquina, no solo la GPU
> ([ADR 0001](../adr/0001-coordinar-toda-la-maquina.md)). La base es el
> [inventario de ejecución](inventario-ejecucion.md); el modelo nuevo está en §9 y sus decisiones son D-18..D-26.
> §1-§8 siguen valiendo salvo el alcance (§6).

**Uso:** núcleo común de ejecución local para los generadores de Galivelop. Recoge lo que hoy está duplicado entre
gimg y gvoice. gvoice copió de gimg su núcleo genérico con la marca «Copiado de gimg@<sha>» (decisión D7 de gvoice),
y hoy las dos copias han divergido. Ese núcleo son la cola, el worker, las rutas, los límites, los errores, el
registro y la escritura atómica. Además completa dos piezas que existen solo a medias:
- el **candado de máquina** (decisión D8 de gvoice): hoy solo lo toma gvoice;
- el **turno de Ollama**: hoy la contención con Ollama se resuelve sacando sus modelos de la memoria, y WMF tiene su
  propia cola de Ollama dentro del proceso.

- **Nombre:** Galivelop Runtime · **paquete:** `gvrun` · **espacio de artefactos:** `gvrun`, del que este repo es el
  dueño y que nadie más ha reservado.
- **Visibilidad:** público · **stack:** Python ≥ 3.10, solo stdlib, solo POSIX (los candados son `fcntl.flock`;
  Windows queda fuera), y sin red fuera de `localhost`.
- **Depende de** (§8, P-12):
  - `galivelop-artifacts` (gart), para validar sus artefactos;
  - `galivelop-models` (gmod), por `gmod.machine/0`, el perfil de la máquina.

  gart **no tiene código todavía** (es solo documentos); gmod ya publica `gmod detect --json` con `gmod.machine/0`,
  provisional (2026-12-21, `catalog/README.md` de galivelop-models), que describe hardware y no límites. `gvrun` no esperó a ninguno para R1.
- **Cómo lo usan:** los consumidores en Python vendorizan `gvrun` (una copia con su versión y un test que compara su
  huella sha256), igual que decidió gart en su ADR 0002. Los consumidores en otros lenguajes siguen el protocolo
  publicado del candado (§8, P-3).

## 1. Propósito

Un trabajo pesado de IA local (imagen, voz, texto) se encola, espera a que la máquina esté libre, corre con un solo
dueño de la GPU, informa de su progreso y deja un registro. Todo esto pasa igual en cualquier aplicación de
Galivelop y sin que una aplicación tenga que saber nada de las demás.

**Éxito:**
1. gvoice y gimg borran sus copias del núcleo («Copiado de gimg@…» en gvoice, y los módulos de origen en gimg),
   usan `gvrun` vendorizado y sus tests siguen en verde. Sus interfaces, que leen `/api/queue`, siguen funcionando
   sin cambios.
2. En una Steam Deck se lanzan a la vez una imagen (gimg), una voz (gvoice) y una narración (Ollama de WMF). Nunca
   ocupan la GPU juntas, se ejecutan de una en una y ninguna falla por tener que esperar. Tampoco falla ninguna por
   memoria que deje ocupada la anterior (modelos de Ollama aún cargados).
3. Si un worker o el proceso hijo de su motor mueren a mitad de un trabajo, no dejan la máquina bloqueada ni el
   trabajo en «running» para siempre. Al recuperarse, el trabajo no se genera dos veces.

## 2. Lenguaje

| Término | Código | Significado |
|---|---|---|
| Pedido | `Order` | Lo que pide un proyecto: qué generar, con qué perfil y qué parámetros. Es el documento de la aplicación; `gvrun` solo lo lleva de un sitio a otro. |
| Intento | `Attempt` | Una ejecución de un pedido, con su semilla y su resultado. Un pedido tiene uno o más. Se crea de forma idempotente por entrada (`attempt_for_entry`), y por eso una recuperación no repite trabajo. |
| Entrada | `Entry` | Un intento puesto en la cola, con su estado, su posición y sus marcas (`cancelRequested`, `held`). |
| Lote | `Batch` | Las entradas de un mismo envío; se mueven, se cancelan o se paran juntas. Hoy es un campo `batch {id, index, size}` de la entrada (solo en gimg), no un objeto aparte. |
| Cola | `Queue` | La lista persistente de entradas de una aplicación (`<data>/queue.json`, con `{nextId, entries}`), cambiada solo por transacciones. |
| Estado | `EntryState` | `queued` → `running` → `done` \| `failed` \| `cancelled`. |
| Petición de cancelación | `cancelRequested` | La marca que pide parar una entrada que corre. El worker la lee y cierra la entrada como `cancelled`. |
| Worker | `Worker` | El proceso que reclama la siguiente entrada, la ejecuta con un motor y la cierra. Hay uno por aplicación, garantizado por `worker.lock`. |
| Lanzador | `Launcher` | Lo que arranca el worker cuando hay trabajo y nadie tiene `worker.lock` (hoy `G/service.py`). |
| Motor | `Engine` | El adaptador que hace el trabajo de verdad (sd.cpp, qwentts.cpp). Es de la aplicación, no de `gvrun`. |
| Candado de máquina | `MachineLock` | Un `flock` exclusivo sobre el `gpu.lock` común. Quien lo tiene es el único que usa la GPU en ese momento. |
| Titular | `Holder` | El proceso que tiene el candado ahora, con su aplicación, su entrada y desde cuándo. Lo escribe él mismo en el `gpu.lock` al tomarlo (`gvrun.lock/1`) y es solo información. |
| Espera | `Wait` | El tiempo que una entrada pasa sin poder correr: esperando el candado o, ya con él, a tener memoria libre. Se puede cancelar (`WaitCancelled`) y nunca cuenta como fallo. |
| Pausa | `Pause` | Una marca (`<data>/queue.paused`) que impide al worker reclamar entradas nuevas; la que está corriendo termina. |
| Huérfana | `Orphan` | Una entrada en `running` cuando nadie tiene `worker.lock`. Al recuperarla vuelve a la cola, queda `cancelled` si tenía `cancelRequested`, o se cierra como fallo (§8, P-5). |
| Progreso | `Progress` | Pasos hechos y totales, con un tiempo estimado (`{step, steps, etaS}`), más una vista previa si la hay, del intento que corre. |
| Error | `RunError` | Un código estable más sus parámetros. El texto se resuelve con i18n (es/en, `en` por defecto) al mostrarlo. |
| Límites | `Limits` | Topes de memoria, tamaño, número y duración, cargados del perfil de máquina. |
| Turno de Ollama | `OllamaTurn` | Una llamada a Ollama que pasa por el candado de máquina, para que el texto también haga cola. |
| Desalojo | `Evict` | Lo que hace el nuevo titular al tomar el candado: sacar de la memoria los modelos de Ollama que siguen cargados. Hoy es la guarda `engine.ollama=unload` de gimg (§8, P-7). |

## 3. Contextos acotados

1. **Cola** (núcleo): entradas, lotes, transacciones con bloqueo de archivo, pausa, movimientos, recuperación de
   huérfanas y poda de terminadas (`KEEP_TERMINAL=200`, sin reutilizar ids).
   - Viene de `gimg/queue.py` (680 líneas) y `gvoice/queue.py` (433), que han divergido.
   - Lo común entra en `gvrun`. Lo propio de cada aplicación entra por ganchos (`Checks`, `Estimate`,
     `PendingCleaner`), y su vocabulario, por campos libres de la entrada (`kind`, `take`, `mode`…).
   - Hoy las dos colas importan módulos de su aplicación (`orders`, `projects`, `engine`, `compose`, `failures`), y
     cortar esa dependencia es el trabajo principal de la extracción.
2. **Worker**: reclamar, esperar el candado y la memoria, ejecutar con el motor, informar del progreso, atender la
   cancelación y cerrar la entrada sin lanzar nunca una excepción.
   - Viene de los dos `worker.py`.
   - El motor llega como interfaz y `gvrun` no importa ninguno.
   - Incluye el lanzador opcional (de `gimg/service.py`).
3. **Candado de máquina**: `hold()`, la espera cancelable, `held_fds()` (para que el hijo del motor herede el
   candado), `busy()` y el titular.
   - Viene de `gvoice/machine_lock.py` (78 líneas, D8 de gvoice).
   - Añade la escritura informativa del titular.
4. **Turno de Ollama**: un cliente mínimo a `localhost:11434` que toma el candado alrededor de cada generación, y el
   desalojo de modelos de Ollama para los demás titulares (§8, P-7). Su cola es la espera del candado, no una cola
   propia.
5. **Soporte**:
   - `paths`: XDG con el caso de Flatpak, y variables `<APP>_*_HOME` por aplicación;
   - `limits`, `errors`, `i18n` (con sus `locales/{en,es}.json`) y `fsutil` (escritura atómica y candados);
   - `log`: el JSONL por proyecto, con `estimate`.
6. **Servidor local** (opcional, §8, P-2): la base HTTP de solo `localhost`.
   - Comprueba la cabecera `Host`, para que nadie entre por DNS rebinding.
   - Lleva la tabla que pasa de código de error a estado HTTP, más las rutas `health` y de cola: listar, cancelar,
     mover, pausar, progreso y vista previa.
   - Las rutas y pantallas de cada aplicación se quedan en su repo.
7. **Doctor**: `gvrun doctor` dice quién tiene el candado, qué espera, qué huérfanas hay y qué candados de aplicación
   están tomados. `gimg doctor` lo llama en vez de duplicarlo (§8, P-15).

**Mapa con los demás repos:**
- **`galivelop-artifacts` (gart):** núcleo compartido (shared kernel). `gvrun` publica sus tipos `gvrun.*/N` y los valida
  con gart cuando gart tenga código. Hasta entonces, los valida con sus propios tests (§8, P-12).
- **`galivelop-models` (gmod):** cliente-proveedor. `gvrun doctor` lee `gmod.machine/0` (la CLI `gmod detect --json`
  del `PATH`) y enseña el hardware (R13.8). Ese contrato no trae límites: `gvrun` los sigue leyendo de los
  `machine_profiles/` de cada aplicación con un cargador que pone el consumidor (§8, P-12).
- **`galivelop-image-generator` (gimg) y `galivelop-voice-generator` (gvoice):** conformistas. Vendorizan `gvrun` y le
  conectan su motor, sus pedidos, sus ganchos y su interfaz.
- **`World-Maker-Fantasy` (WMF):** cliente del candado mediante el protocolo publicado (`gvrun.lock/1`, `docs/protocol/gvrun.lock.1.md`, y §8, P-3).
  - Su backend es TypeScript y ya serializa sus llamadas con `ollamaQueue.ts` (concurrencia 1), así que el candado
    va dentro de esa cola.
  - Sus herramientas en Python o shell pueden usar `flock` directamente.
- **`galivelop-evaluator` (GVE):** lee `gvrun.run/1` (duraciones, esperas y fallos) como medidas deterministas.
  Hoy GVE no llama a Ollama ni lee `gvrun.run`; el turno de Ollama (D-3) le corresponderá si llega a llamar (R6.2).
  También llama a Ollama, así que tiene que pasar por el turno como WMF.
- **`galivelop-forge` (futuro, hoy vacío):** orquestará pedidos de varias aplicaciones sobre esta misma base, con
  prioridades entre aplicaciones.

## 4. Modelo

- **Agregado raíz:** `Queue`. Toda mutación es una transacción (`_txn`): `flock` exclusivo sobre `queue.json.lock`,
  y no escribe si nada cambió. Nada cambia una entrada fuera de ella.
- **Entidades:** `Entry` (id entero creciente por aplicación, que no baja aunque se poden entradas), `Holder`.
- **Objetos de valor:** `EntryState`, `Progress`, `RunError`, `Limits`, `LockPath`, `BatchRef` (`{id, index, size}`).
- **Servicios:**
  - de cola: `enqueue`, `claim`, `finish`, `cancel`, `cancel_batch`, `move`, `move_batch`, `pause`, `resume`,
    `set_progress`, `set_preview`, `recover_orphans` y `prune`;
  - `machine_lock.hold(should_cancel, on_wait)` → contexto con `held_fds()`;
  - `ollama.generate(...)`, dentro de `hold`;
  - `Worker.run_once` y `Worker.loop`; `Launcher.maybe_launch`.
- **Interfaces que pone el consumidor:**
  - `Engine.run(job, on_progress, should_cancel, pass_fds) -> Result`. Lanza `EngineError(code, params)`,
    `EngineTimeout` o `Cancelled`. gvoice pasa sus tres operaciones (`design`, `line`, `voiceprint`) a tipos de
    trabajo según `kind` (§8, P-9).
  - `OrderStore`: dónde vive el pedido y su salida. Incluye `attempt_for_entry` y `add_attempt(entry_id=…)`, que
    son idempotentes.
  - `Checks`: validación previa al encolado.
  - `Estimate`: tiempo estimado a partir del registro.
  - `PendingCleaner`: qué archivos a medias se borran al recuperar una entrada.
  - `ProfileLoader`: perfil de máquina (los límites; `gmod.machine/0` solo describe hardware).
- **Archivos de candado** (ninguno se borra nunca):
  - `gpu.lock`, uno por máquina y común a todas las aplicaciones;
  - `<data>/worker.lock`, uno por aplicación: un solo worker, y sirve para detectar huérfanas;
  - `<data>/queue.json.lock`, uno por aplicación: las transacciones;
  - `<data>/serve.lock`, uno por aplicación, si hay servidor.
- **Orden dentro de un titular:** primero el candado de máquina, luego el desalojo de Ollama, luego la espera de
  memoria y por último el motor. Todas las esperas se pueden cancelar.
- **Eventos** (líneas del registro, no un bus): `EntryQueued`, `EntryClaimed`, `LockWaited`, `LockAcquired`,
  `MemoryWaited`, `OllamaEvicted`, `ProgressReported`, `EntryFinished`, `OrphanRecovered`.
- **Errores:**
  - Se conservan los códigos que ya usan las dos aplicaciones (`queue.*`, `worker.*`, `engine.*`, `machine_lock.*`
    y `path.*`; lista en [estado-actual.md](estado-actual.md)), para que sus tests y textos sigan valiendo.
  - Se añaden `queue.invalid_transition`, `queue.orphaned` y `net.non_local_host` (§8, P-14).
- **Artefactos gart** (todos `/0`, provisionales y sin huella, hasta que se promuevan; §8, P-13):
  - `gvrun.queue/0`: el `queue.json` de una aplicación. Acepta entradas antiguas sin los campos nuevos (gimg ya
    añadió campos con valores por defecto) y deja campos libres por aplicación.
  - `gvrun.lock/1` (desde R5, D-13; era `/0`): el contenido informativo del `gpu.lock` (aplicación, pid, entrada y desde cuándo). El candado lo
    da el `flock`, no este texto.
  - `gvrun.run/1` (desde R6.2, D-13; era `/0`): el resumen de una ejecución terminada (tiempos de espera y ejecución,
    estado y código de error), pensado para GVE. Protocolo: `docs/protocol/gvrun.run.1.md`.
  - `gvrun.trace/0`: no se hace (§8, P-16, D-16): la traza por pasos ya la da `gdev.event/1` a GVE.

## 5. Invariantes

Cada una lleva su test.

1. **Un solo titular por máquina:** dos procesos de aplicaciones distintas nunca tienen el candado a la vez. Test:
   dos subprocesos `hold()` sobre la misma ruta, con marcas de tiempo que no se solapan.
2. **Morir suelta el candado:** si el titular muere por SIGKILL y no tenía hijos que hubieran heredado el candado,
   el siguiente lo obtiene sin hacer nada. Test: subproceso que toma el candado y se mata, y el padre que lo
   obtiene a continuación.
3. **El hijo del motor hereda el candado:** mientras viva un proceso del motor lanzado con `held_fds()`, la máquina
   sigue ocupada aunque su worker haya muerto. Test: worker que lanza un hijo con `pass_fds`, matar al worker y
   comprobar que el candado sigue tomado hasta que el hijo acaba. Es el de `gvoice tests/test_engine_qwentts.py:361`.
4. **Esperar no es fallar:** con el candado ocupado, o sin memoria libre, una entrada espera. Si se cancela, sale
   con `WaitCancelled` y sin tomar nada. Test: candado tomado, cancelar la espera y comprobar el estado `cancelled`
   (no `failed`) y que el candado sigue libre.
5. **Los archivos de candado nunca se borran:** borrar `gpu.lock`, `worker.lock` o `queue.json.lock` permitiría dos
   titulares sobre dos archivos distintos. Test: un análisis del código que falle si algún módulo hace `unlink`,
   `remove` o `rmtree` sobre una ruta de candado, y otro de que `hold()` crea el archivo si falta.
6. **Una sola ruta de candado:** con el mismo entorno, toda versión de `gvrun`, el `machine_lock` actual de gvoice y
   el protocolo de WMF calculan la misma ruta de `gpu.lock`. Test: una tabla de entornos (con y sin
   `XDG_STATE_HOME`, dentro y fuera de Flatpak, con la variable de cambio) y la misma ruta en cada fila.
7. **Orden determinista:** con la misma cola, `claim()` devuelve siempre la misma entrada: primero la posición y luego
   el id (prioridad: §8, P-4). Test: la misma cola cargada dos veces y el mismo orden de reclamo.
8. **Transiciones válidas:** solo se permiten `queued→running`, `queued→cancelled`, `running→done|failed|cancelled`
   (esta última, solo desde `finish` del worker con `cancelRequested` o desde la recuperación) y `running→queued`
   (solo desde la recuperación). Test: tabla de transiciones con un error `queue.invalid_transition` en el resto,
   comprobando el código del error.
9. **Huérfanas recuperadas sin trabajo doble:** si una entrada está en `running` y nadie tiene `worker.lock`, se
   recupera según la regla de §8, P-5. El motor no vuelve a correr para un intento que ya existe. Test: cola con una
   entrada en `running` sin worker, `recover_orphans`, el estado esperado, y un `OrderStore` falso que cuenta las
   llamadas al motor.
10. **Escritura atómica:** un corte a mitad de una transacción deja la cola de antes o la de después, nunca un JSON
    roto. Test: fallo inyectado entre la escritura y el `replace`, y la cola anterior se lee bien.
11. **Sin red fuera de localhost:** el servidor solo escucha en `127.0.0.1`, comprueba la cabecera `Host`, y el
    cliente de Ollama rechaza hosts que no sean locales. Test: arrancar con un host externo da el error
    `net.non_local_host`.
12. **Solo stdlib:** un test recorre los `import` del paquete contra `sys.stdlib_module_names`.
13. **La API de cola no se rompe:** la forma de `/api/queue` y de la entrada que leen las interfaces de gimg y gvoice
    no pierde campos ni cambia su significado. Test: respuestas fijadas como ejemplo y validadas contra
    `gvrun.queue/0`.
14. **Huella estable:** los esquemas `gvrun.*/N` con N ≥ 1 no cambian. Test: huellas sha256 fijadas, con el
    procedimiento de gart cuando gart lo defina. Mientras todo sea `/0`, este test no tiene nada que guardar.

## 6. Alcance

**Dentro:**
- cola, lotes, movimientos, pausa, progreso y vista previa, huérfanas y poda;
- worker genérico con su interfaz de motor, la espera de memoria y el lanzador opcional;
- candado de máquina común, con su titular y su protocolo publicado;
- turno de Ollama y desalojo;
- rutas, límites, errores con i18n, escritura atómica y registro;
- base del servidor local (si P-2 dice que sí);
- `gvrun doctor`;
- desde el borrador 3 (§9): las plazas de cada recurso de la máquina (GPU, CPU pesada, cuotas de APIs), el registro
  de aplicaciones y esperas, la política única de Ollama, `gvrun hold` y `gvrun status`.

**Fuera:**
- los motores (sd.cpp, qwentts.cpp): siguen en cada aplicación;
- el formato de los pedidos de cada aplicación, y la composición de imagen de gimg;
- la interfaz web, aunque el contrato de `/api/queue` que lee sí está dentro (invariante 13); el estado de la
  máquina lo pintan el ADE y GVTerm (D-23);
- el catálogo y la descarga de modelos (son de gmod);
- la planificación entre aplicaciones con prioridades globales (es de `galivelop-forge`);
- Windows;
- cualquier servicio en la nube, y lo que corre fuera de la máquina (GitHub Actions, Render, sesiones en la nube):
  `gvrun` puede mostrarlo, nunca ponerlo en cola (D-18);
- llamar a APIs de fuera: una cuota la cuenta `gvrun`, pero la llamada la hace la aplicación (invariante 11);
- poner en cola las sesiones de Claude Code: su gasto se mide (D-26).

## 7. Escalera de hitos

| Hito | Nivel | Qué | Lo decide |
|---|---|---|---|
| R0 | Diseño | Este DDD, las decisiones de §8 y el glosario (F-1). El paso a `main` y el reparto en versiones ([roadmap](../roadmap.md)) es F0 | Persona |
| R1 | Extracción | `gvrun` con candado, cola, worker y soporte: base de gvoice más las funciones generales de gimg (P-6), con los tests de las invariantes 1-12 | Tests en verde |
| R2 | Hueco | gimg toma el candado de máquina común (hoy no lo toma) y le pasa `held_fds` a sd.cpp: imagen y voz ya no coinciden en la GPU. Puede adelantarse a R1 con una copia de `machine_lock` (P-17) | Prueba en la Deck (persona) |
| R3 | Migración gvoice | gvoice borra sus «Copiado de gimg@…» y vendoriza `gvrun` | Tests de gvoice en verde e invariante 13 |
| R4 | Migración gimg | Lo mismo en gimg, que es la más grande (cola de 680 líneas y servidor de 1124), más la base del servidor (P-2) | Tests de gimg en verde e invariante 13 |
| R5 | Texto | Turno de Ollama, desalojo y protocolo `gvrun.lock/1` documentado e integrado en `ollamaQueue.ts` de WMF | Prueba de las tres a la vez en la Deck |
| R6 | Medidas | `gvrun.run/1` que lee GVE, y GVE pasa por el turno | GVE lo consume |

**Bloqueos externos:**
- La validación con gart espera a que gart tenga su registro.
- `gmod.machine/0` ya se lee en `gvrun doctor` (R13.8); es provisional (2026-12-21, `catalog/README.md` de galivelop-models) y en H6 de gmod pasa a `/1`.
- Ninguno de los dos bloquea R1-R4 (P-12).

## 8. Preguntas abiertas

Cada una lleva su recomendación. Se responden por número en [`docs/questions.md`](../questions.md) (Q-n = P-n).

1. **Ruta del `gpu.lock` común.** gvoice ya usa `$XDG_STATE_HOME/galivelop/gpu.lock` (o
   `~/.local/state/galivelop/gpu.lock`), y dentro de Flatpak ignora XDG. El borrador 1 proponía
   `$XDG_RUNTIME_DIR`, pero eso daría otro archivo, y una gvoice vieja y una nueva no se excluirían. Además,
   `XDG_RUNTIME_DIR` puede faltar en la Deck.
   **Recomendación:** mantener exactamente la ruta de gvoice, con su regla de Flatpak. Como variable de cambio,
   `GALIVELOP_STATE_HOME`, aceptando `GVOICE_STATE_HOME` como alias hasta R3.
2. **¿Entra la base del servidor local?**
   **Recomendación:** sí, desde R4: arranque en localhost con la comprobación de `Host`, la tabla de error a HTTP de
   gimg, `health` y las rutas de cola. Las pantallas se quedan en cada aplicación.
3. **¿Cómo pasa WMF (Node) por el candado?** Node no tiene `flock` de serie, y un archivo con pid no se suelta solo
   al morir.
   **Recomendación:** dentro de `ollamaQueue.enqueue`, lanzar `flock(1)` (util-linux, que ya viene en SteamOS) como
   proceso hijo que tiene el candado mientras vive. Matarlo al acabar, o al vencer un tope de tiempo igual al
   `queueTimeoutMs`, para que un `fetch` colgado no deje la máquina tomada. No hace falta un demonio. Lo mismo vale
   para GVE.
4. **¿Prioridades en la cola?** Hoy no existen en ninguna aplicación; gimg tiene `position` y `move`.
   **Recomendación:** no en R1. El orden es posición y luego id; las prioridades se apuntan como pendiente y, si
   llegan, serán entre aplicaciones (de forge). El candado entre aplicaciones queda sin prioridad: el primero que
   llega se lo lleva.
5. **¿Qué se hace con una huérfana?** Hoy vuelve a la cola sin límite, o queda `cancelled` si tenía
   `cancelRequested`. La idempotencia de `attempt_for_entry` evita repetir trabajo ya hecho.
   **Recomendación:** mantener eso y añadir un contador `orphanCount`. A la segunda vez, se cierra como `failed` con
   `queue.orphaned`, para que un motor que tumba el proceso no entre en bucle.
6. **¿De qué cola se parte?**
   **Recomendación:** de la de gvoice (más corta y más nueva), subiendo a `gvrun` lo que gimg tiene de **general**:
   lotes, `move`, pausa, progreso, vista previa y entradas retenidas. Lo que es solo de imagen (`compose`, plantillas,
   `estimate_for` con su proveedor) entra por ganchos o se queda en gimg.
7. **¿Cómo se reparten la memoria Ollama y los demás?** El candado no libera la VRAM: Ollama mantiene sus modelos
   cargados después de su turno (`keep_alive`). gimg ya tiene la guarda `engine.ollama = abort|unload|ignore` y gvoice
   descarga a mano con un script.
   **Recomendación:** el desalojo pasa a `gvrun`. El titular que no es Ollama, al tomar el candado, descarga los
   modelos de Ollama (`keep_alive: 0`) antes de esperar memoria. WMF mantiene su `keep_alive` entre turnos seguidos.
   La guarda de gimg queda como configuración de ese desalojo, con `unload` por defecto, y el script de gvoice se
   retira en R3.
8. **¿Dónde va la espera de memoria?**
   **Recomendación:** como hoy en gvoice: dentro del candado, después del desalojo, cancelable con `WaitCancelled`.
   Usa `minFreeMemoryMb` del perfil y es común para gimg y gvoice.
9. **¿Qué forma tiene la interfaz del motor?**
   **Recomendación:** `Engine.run(job, on_progress, should_cancel, pass_fds) -> Result`, a la manera de gimg (que ya
   tiene progreso y vista previa). gvoice pasa `design`, `line` y `voiceprint` a tipos de trabajo, y su
   `on_progress` puede no hacer nada.
10. **¿Dónde vive la cola?**
    **Recomendación:** donde ya está, `<data>/queue.json`, sin migrar. Solo el `gpu.lock` va a la carpeta común.
11. **¿Quién arranca el worker?**
    **Recomendación:** `gvrun` trae el lanzador de gimg (`maybe_launch`) como pieza opcional. gimg lo usa desde R4 y
    gvoice decide si lo adopta.
12. **¿Qué hace `gvrun` mientras gart y gmod no tienen código?** (gmod ya publica `gmod.machine/0`: D-12.)
    **Recomendación:** no esperarlos. Los esquemas `gvrun.*` son archivos JSON Schema validados por los tests de `gvrun`
    (se pasan a gart cuando tenga registro), y los límites llegan por un `ProfileLoader` que lee los
    `machine_profiles/` de cada aplicación hasta que exista `gmod.machine/0`.
13. **¿Cuándo pasan los artefactos de `/0` a `/1`?** Hasta entonces la huella (invariante 14) no guarda nada.
    **Recomendación:** `gvrun.lock/1` en R5 (lo consume WMF, fuera de Python) y `gvrun.run/1` en R6 (lo consume GVE).
    `gvrun.queue` se queda en `/0` mientras solo la lean las interfaces de las propias aplicaciones.
14. **¿Qué códigos de error son de `gvrun`?**
    **Recomendación:** se quedan los que ya existen con su nombre (`queue.*`, `worker.*`, `engine.*`,
    `machine_lock.*` y `path.*`), y sus textos pasan a los `locales` de `gvrun`. Los nuevos son
    `queue.invalid_transition`, `queue.orphaned` y `net.non_local_host`. Cada aplicación junta los textos de `gvrun`
    con los suyos.
15. **¿`gvrun doctor` y `gimg doctor`?**
    **Recomendación:** `gvrun doctor` cubre el candado, la cola, las huérfanas y los candados de aplicación, y `gimg
    doctor` lo llama para esa parte. gvoice gana un doctor sin escribirlo.
16. **¿Entra `gvrun.trace/0`?** No existe en ningún repo.
    **Recomendación:** fuera de R1-R4. Se apunta como pendiente y se decide con GVE en R6.
    **Decidido (persona, 2026-11-28, R6.2):** no se hace; GVE ya lee `gdev.event/1`. Se reabre si GVE lo pide.
17. **¿Se adelanta R2?** Es lo que más se nota en la Deck: imagen y voz dejan de coincidir. Además, basta con que
    gimg copie `machine_lock.py` de gvoice y le pase `held_fds` a sd.cpp.
    **Recomendación:** sí, hacer R2 antes que R1, en el repo de gimg, con la marca «Copiado de gvoice@<sha>», que
    desaparece en R4.

## 9. Ampliación: la máquina

Lo que entra con la [ADR 0001](../adr/0001-coordinar-toda-la-maquina.md). Parte del
[inventario de ejecución](inventario-ejecucion.md) y no cambia nada de §3-§5: lo amplía.

### 9.1 Lenguaje

| Término | Código | Significado |
|---|---|---|
| Recurso | `Resource` | Algo de la máquina que no admite a todos a la vez: `gpu`, `cpu` o una cuota. Tiene un nombre y una capacidad. |
| Plaza | `Slot` | Uno de los N archivos de candado de un recurso. Quien tiene un `flock` exclusivo sobre una plaza es uno de sus titulares. `gpu` tiene una sola plaza, que es el `gpu.lock` de siempre. |
| Capacidad | `capacity` | Cuántas plazas tiene un recurso en esta máquina. La fija la persona en `resources.json`; si no, vale la de serie. |
| Cuota | `Quota` | Un recurso que no se mide en plazas sino en un gasto por ventana de tiempo (peticiones por minuto, tokens por día) de un proveedor de API. |
| Registro | `Registry` | Lo que dice quién hay en la máquina: las aplicaciones registradas y las esperas. Es información; nunca decide quién toma una plaza. |
| Espera | `Waiter` | Un proceso que quiere una plaza y no la tiene todavía: aplicación, recurso, pid y desde cuándo. |

### 9.2 Modelo

- **Recursos y sus archivos** (bajo `<state>`, el de D-1; ninguno se borra nunca, invariante 5):
  - `gpu`: 1 plaza, `<state>/gpu.lock`, sin cambios de ruta ni de forma (invariante 6);
  - `cpu` y los que añada la persona: N plazas, `<state>/slots/<recurso>/<i>.lock`, con `i` de 0 a N-1;
  - cuotas: `<state>/quota/<nombre>.lock` (el `flock`, nunca se borra) y `<state>/quota/<nombre>.json` (`gvrun.quota/1`,
    reemplazo atómico bajo el candado); límites de la persona en `<state>/quotas.json` (`gvrun.quotas/0`) (D-25).
- **Capacidad:** `<state>/resources.json` (`gvrun.resources/0`; también lee `grun.resources/0`, su nombre antiguo). De serie: `gpu` 1, `cpu` 1.
- **Tomar una plaza:** se prueba cada plaza con `LOCK_NB`; si ninguna está libre, el proceso se apunta como espera y
  sondea con la espera cancelable de `machine_lock`. Al tomarla, borra su espera y escribe el titular (el contenido
  de `gvrun.lock/1` más `resource` y `slot`: `gvrun.slot/1`).
- **Varios recursos:** se toman siempre en el orden fijo `gpu`, `cpu` y después los añadidos en `resources.json` en
  orden alfabético (Q-74), y se sueltan al revés (D-21); las cuotas no entran en el orden (D-25). Pedir en un mismo hilo un
  recurso anterior a uno ya tomado es `machine.bad_order`. Un `resources.json` roto es `machine.bad_resources`
  (Q-73); bajar una capacidad con titulares dentro puede dejar de momento más titulares que plazas (Q-75).
- **Registro** (informativo, invariante 17):
  - `<state>/apps/<app>-<pid>.json` (`gvrun.app/0`), uno por proceso (Q-64): aplicación, pid y su hora de arranque,
    papeles, puerto, carpeta de datos, versión de `gvrun` y desde cuándo. Lo escriben solos el worker de `gvrun` y
    `gvrun hold --app`; el servidor, con `registry.registered`, que pone la aplicación (Q-65). Se borra al salir, y al
    registrarse un proceso borra los muertos de su aplicación (Q-67).
  - `<state>/waiting/<pid>-<recurso>.json` (`gvrun.wait/0`): las esperas, que escriben `machine_lock.hold` y
    `slots.hold`.
  - Un registro o una espera cuyo proceso ya no vive (pid ausente, u otra hora de arranque: Q-66) no cuenta.
- **`gvrun status`** (`gvrun.status/0`, en texto o `--json`): cada recurso con sus titulares y esperas, cada aplicación
  con su puerto y los contadores de su cola, los modelos que Ollama tiene cargados y los avisos: dos aplicaciones en
  el mismo puerto, registros de procesos muertos, modelos de Ollama cargados sin nadie en `gpu`.
- **`gvrun hold <recurso>[,<recurso>...] [--app A] [--timeout S] [--evict-ollama] -- <orden>`:** toma las plazas en
  orden, lanza la orden como hijo con sus descriptores heredados (invariante 3) y devuelve su código de salida. Una señal
  durante la espera la cancela sin tomar nada; con la orden en marcha, se le reenvía (salvo las del terminal, que ya
  le llegan). Una señal que un proceso envía al grupo entero (`killpg`, `kill %1`, `timeout`, el SIGHUP de bash al
  cerrar, `KillMode=control-group`) le llega a la orden dos veces, directa y reenviada (Q-55: se documenta, no se
  evita). Como orden, si una de esas señales mató a la orden o canceló la espera, `gvrun hold` muere por ella tras soltar
  sus plazas (como GNU `timeout`). Códigos propios en la invariante 18; detalle en
  [`docs/tasks/R12.2.md`](../tasks/R12.2.md) y, para varios recursos, [`docs/tasks/R12.4.md`](../tasks/R12.4.md). Es la puerta para shell, cargo, scripts y backends en otros lenguajes;
  `flock(1)` (D-3) sigue valiendo para `gpu`, pero no escribe el titular.
- **Ollama** (D-24): una sola instancia en `127.0.0.1:11434`, `keep_alive` por petición, y el desalojo de D-7 al
  tomar `gpu`. La política, para quien llama desde cualquier repo, en [`docs/protocol/ollama.md`](../protocol/ollama.md);
  `gvrun doctor` da el aviso de modelos cargados sin nadie en `gpu` en su lista `warnings`, que no cambia su código de
  salida (Q-80).

### 9.3 Invariantes nuevas

15. **Nunca más titulares que plazas:** con capacidad N, N+1 procesos que piden el recurso nunca lo tienen a la vez.
    Test: N=2 y tres subprocesos con marcas de tiempo.
16. **Orden fijo:** quien pide varios recursos los toma en el orden de D-21. Test: dos procesos que piden `gpu` y
    `cpu` en órdenes distintos en la llamada terminan los dos, sin interbloqueo.
17. **El registro no decide:** borrar o corromper `apps/`, `waiting/` o el titular no deja que dos procesos tengan la
    misma plaza. Test: registro roto a mitad de una espera, y la invariante 15 se cumple.
18. **`gvrun hold` no se come el código de salida:** devuelve el de la orden (128+N si murió por la señal N, como el
    shell) y, cuando no llega a lanzarla, uno propio con su motivo en el mensaje: 75 tope vencido, 125 fallo de
    `gvrun` (uso, recurso desconocido, candado inaccesible, Ollama que no suelta), 126/127 orden no ejecutable o no
    encontrada, y 128+N si la señal N canceló la espera (ahí el mensaje dice que la orden no corrió; Q-51). Test:
    órdenes que salen con 0, 3 y por señal, y una espera cancelada (`tests/test_hold.py`).
19. **Nunca más gasto que el límite:** con varios procesos pidiendo a la vez, lo concedido dentro de cualquier ventana
    de un límite de cuota nunca pasa de su `max`. Test: K subprocesos que piden hasta agotar una cuota de `max` M y lo
    concedido suma exactamente M (`tests/test_quota.py`, R13.1).

### 9.4 Lo que hacen los demás repos

`gvrun` no modifica otros repos. Lo que cada uno tiene que hacer para entrar se apunta en el
[roadmap](../roadmap.md) como tarea externa, en la versión de `gvrun` que lo hace posible.

## Decisiones

Tomadas el 2026-11-26 (F-1): la persona acepta las 17 recomendaciones de §8 (Q-1..Q-17 en [`docs/questions.md`](../questions.md)). D-n responde a P-n.

- **D-1.** Ruta del `gpu.lock`: la de gvoice tal cual (`$XDG_STATE_HOME/galivelop/gpu.lock`, o `~/.local/state/galivelop/gpu.lock`, con su regla de Flatpak). Variable de cambio `GALIVELOP_STATE_HOME`, con `GVOICE_STATE_HOME` como alias hasta R3.
- **D-2.** La base del servidor local entra en `gvrun` desde R4 (localhost, comprobación de `Host`, tabla error→HTTP, `health` y rutas de cola). Las pantallas se quedan en cada aplicación.
- **D-3.** WMF y GVE pasan por el candado lanzando `flock(1)` como proceso hijo dentro de su cola de Ollama, con un tope igual a `queueTimeoutMs`. Sin demonio. *(R6.2, 2026-11-28: hoy GVE no llama a Ollama; queda como contrato `gvrun.lock/1` para cuando lo haga.)*
- **D-4.** Sin prioridades en R1: orden por posición y luego id; entre aplicaciones, el primero que llega. Las prioridades, a pendiente (forge).
- **D-5.** Huérfanas: vuelven a la cola, con un contador `orphanCount`; a la segunda se cierran como `failed` con `queue.orphaned`.
- **D-6.** La cola de `gvrun` parte de la de gvoice, más lo general de gimg (lotes, `move`, pausa, progreso, vista previa, `held`). Lo solo de imagen, por ganchos o en gimg.
- **D-7.** El desalojo de Ollama pasa a `gvrun`: el titular que no es Ollama descarga sus modelos (`keep_alive: 0`) al tomar el candado. La guarda de gimg queda como configuración, con `unload` por defecto; el script de gvoice se retira en R3.
- **D-8.** La espera de memoria va dentro del candado, después del desalojo, y es cancelable (`WaitCancelled`), con `minFreeMemoryMb` del perfil.
- **D-9.** Interfaz del motor: `Engine.run(job, on_progress, should_cancel, pass_fds) -> Result`; las operaciones de gvoice pasan a tipos de trabajo.
- **D-10.** La cola se queda en `<data>/queue.json`, sin migrar.
- **D-11.** El lanzador de gimg (`maybe_launch`) entra en `gvrun` como pieza opcional; gimg lo usa desde R4 y gvoice decide.
- **D-12.** `gvrun` no espera a gart ni a gmod: esquemas JSON propios validados por sus tests y un `ProfileLoader` sobre los `machine_profiles/` de cada aplicación. `gmod` ya no está vacío: desde R13.8 `gvrun doctor` lee su `gmod.machine/0` (solo hardware), y los límites siguen en el `ProfileLoader`.
- **D-13.** `gvrun.lock/1` en R5 y `gvrun.run/1` en R6; `gvrun.queue` se queda en `/0`.
- **D-14.** Se conservan los códigos de error existentes con su nombre, con sus textos en los `locales` de `gvrun`. Nuevos: `queue.invalid_transition`, `queue.orphaned`, `net.non_local_host`.
- **D-15.** `gvrun doctor` cubre candado, cola, huérfanas y candados de aplicación; `gimg doctor` lo llama.
- **D-16.** `gvrun.trace/0` queda fuera de R1-R4; se decide con GVE en R6 (a pendiente). *Decidido en R6.2 (2026-11-28): no se hace.*
- **D-17.** R2 se adelanta a R1: gimg copia `machine_lock.py` de gvoice («Copiado de gvoice@<sha>», que desaparece en R4) y pasa `held_fds` a sd.cpp.

Tomadas el 2026-12-05 (R12.1): la persona acepta la ampliación a toda la máquina (Q-35..Q-39,
[ADR 0001](../adr/0001-coordinar-toda-la-maquina.md)). El detalle está en §9.

- **D-18.** Alcance: todo lo que corre en esta máquina y compite por un recurso. Lo de fuera (GitHub Actions, Render, sesiones en la nube) se puede mostrar, nunca se pone en cola.
- **D-19.** Sin demonio: cada recurso son plazas de `flock` bajo `<state>`, y el registro es información. Si un proceso muere, el sistema operativo suelta sus plazas.
- **D-20.** Un recurso tiene N plazas en `<state>/slots/<recurso>/<i>.lock`, con la capacidad en `<state>/resources.json` (`gpu` 1 y `cpu` 1 de serie). `gpu` sigue siendo `gpu.lock`. Protocolo `gvrun.slot/1`.
- **D-21.** Orden fijo de toma: `gpu`, `cpu` y los recursos añadidos en orden alfabético (Q-74); se sueltan al revés. Las cuotas no entran: su gasto no retiene nada (D-25, Q-83).
- **D-22.** `gvrun hold <recurso>... -- <orden>` es la puerta para todo lo que no vendoriza `gvrun` (shell, cargo, TypeScript, Rust): toma en orden, hereda los descriptores al hijo, escribe el titular y devuelve el código de la orden. *(R12.2, Q-50..Q-54: hijo y no `exec`; 75 tope, 125 fallo de `gvrun`, 126/127, 128+N por señal; `--timeout` en segundos solo para la espera; `--evict-ollama` opcional.)*
- **D-23.** Registro en `<state>/apps/` (uno por proceso) y `<state>/waiting/`; `gvrun status` (`gvrun.status/0`) lo junta con las plazas, las colas y Ollama, y avisa de puertos repetidos. El ADE y GVTerm lo pintan; `gvrun` no tiene pantalla propia de la máquina. *(R12.3, Q-64..Q-67.)*
- **D-24.** Ollama: una sola instancia en `127.0.0.1:11434`; el `keep_alive` va en cada petición y nunca se fija a `-1` para todo el servidor; al tomar `gpu`, el desalojo de D-7. La instala y arranca la unidad `galivelop-ollama.service` de gdev, la única de la máquina; el instalador de WMF usa ese Ollama cuando ya existe y `scripts/abrir-opencode.sh` no arranca otro (Q-41). Política para quien llama: [`docs/protocol/ollama.md`](../protocol/ollama.md); `gvrun status` y `gvrun doctor` avisan de modelos cargados con `gpu` libre, sin cambiar el código de salida de `doctor` (R12.5, Q-80).
- **D-25.** Cuotas de APIs: un contador por cuota en `<state>/quota/<nombre>.json` (`gvrun.quota/1`), con el `flock` en `<nombre>.lock`. `take` es instantáneo: suma bajo el candado y lo suelta, la aplicación llama después y lo pedido no se devuelve; cobra 1 petición y un tope de tokens por adelantado. Ventana deslizante de serie y fija con hora y zona cuando el proveedor la documenta. Agotada, falla al momento con `quota.exhausted` (75) y `retry_after`, o espera con `--wait` si cabe. Un 429 se comparte con `gvrun quota block`. Límites con fecha y fuente: tabla de serie en el paquete y `<state>/quotas.json` de la persona, que sustituye entera la entrada de un nombre; un nombre sin límites es `quota.unknown`. *(R13.1, Q-83..Q-95; ficha [`docs/tasks/R13.1.md`](../tasks/R13.1.md).)*
- **D-26.** Claude Code se mide, no se pone en cola: no hay forma fiable de pausar una sesión desde fuera. El gasto de todos los repos lo suma Galivelop-workflow, dueño del ledger y de `gw-metrics`; `gvrun status` solo lo muestra si existe (Q-43).
