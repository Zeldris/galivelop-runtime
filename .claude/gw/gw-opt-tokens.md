<!-- galivelop-workflow v0.11.0 -->
# gw-opt-tokens — notas del proyecto

Las lee la skill `gw-opt-tokens` antes de proponer nada, y se actualizan cuando la persona aprueba un cambio. El flujo
las crea una vez; desde entonces son del proyecto.

## Herramientas que ya ahorran

<!-- Una línea cada una, con cómo se corre. -->
- `python3 .claude/gw/scripts/recover.py --state` y `--search "<texto>"`: recuperar lo que se llevó una
  compactación.
- `gw-orchestrate-dealer`: el trabajo de más de un paso, repartido a subagentes de contexto limpio.
- gvsd: `gvsd inbox` (lo que nos llega), `gvsd list --from runtime` (lo nuestro; sin filtro salen todos los repos,
  ~2,3 k), `gvsd show <id>`, `gvsd repo list`; no hay `status` ni `--version` (retro de la segunda revisión de
  Peticiones, R1: ~5 llamadas tanteando la CLI).

## Costes conocidos

- Arranque fijo ~82 k por llamada en Claude cloud (75 % del gasto) y ~22 k en local (VSCode, 2026-11-28): solo baja quitando conectores/MCP sin uso con `/context` (decisión de la persona, hecha en su cuenta, no desde la sesión).
- Leer `docs/roadmap.md` y `docs/records/pending.md` enteros arrastra ~60 k cada uno: `roadmap.py show|list` y `grep -n '^- ' ... | cut -c1-140`.
- No repetir `recover.py --state` si el gancho de inicio ya lo imprimió.
- `handoff.py next-id` pide el prefijo con punto (`R8.`), no la letra; `merge-main.py` se niega con el ledger sin commitear y el `checkout` siguiente aborta.
- Comprobar el CI una vez al cerrar el bloque, no tras cada commit intermedio que no va a `main`: cada despertar cuesta ~32 k arrastrados. El gancho `Stop` lo pide por commit: sin cambio en el flujo, se atiende con una sola comprobación al cerrar.
- `docs/design/ddd.md` (~430 líneas): `grep -n '^## \|^### \|^- \*\*D-' docs/design/ddd.md` y `sed -n` del rango, nunca `head` ni `Read` entero (R12.1: 12 lecturas, 124 k arrastrados).
- Un diseño que empieza con un inventario grande (varios subagentes `Explore`): escribir el inventario en el repo nada más volver los subagentes y pedir un `/clear` antes de escribir el diseño (R12.1: el primer tramo llegó a 167 k).
- Para un barrido: `grep -n` de la leve en `pending.md` y leer solo el rango del script que nombra, no `cat` del script entero junto a `pending.md` (R9: ~79 k arrastrados). El worker sí lee el script entero.
- La implementación de un módulo nuevo con el diseño cerrado va a un `gw-worker` (`gw-orchestrate-dealer`); la sesión
  principal planea y revisa (R12.2: implementada en la sesión, contexto medio 116 k y techo 158 k, a 2 k de compactar).
- Una tarea en tramos pide `/clear` tras cada tramo revisado y subido, no solo al cerrarla (R12.3: el tramo B y sus
  arreglos corrieron con el contexto entre 110 k y 156 k; ~2 M de entrada por tarea de dos tramos).
- En la sesión principal, nada de `cat` de varios archivos enteros al empezar una tarea: `grep -n` de firmas y
  secciones y `sed -n` del rango; el worker los lee enteros (R12.2: dos `cat` múltiples, ~490 k arrastrados).
- Bitácora, «Estado actual»: «Fase / tarea» dice la tarea y su ficha, y «Siguiente paso» solo el siguiente paso; lo
  hecho va en la ficha y en «Hecho» (van en el gancho de inicio y se pagan en cada llamada; retro de R13.1, P1).
- El PR anterior se mira con `gh pr view <n> --json state`; la ficha de una tarea fusionada no se lee (retro de R13.3, P2:
  3,7 k que arrastraron 44 k).
- Instalar o avisar en varios repos: un `Explore` los lee y devuelve el resumen; la sesión principal solo decide y envía
  (2026-12-23: seis repos leídos desde la sesión, de 48 k a 151 k en 22 llamadas, 789 k arrastrados).

<!-- Lo que se ha visto que cuesta mucho en este proyecto (archivos grandes leídos enteros, salidas largas...). -->

## Ajustes en vigor

- Ventana de compactación automática: `CLAUDE_CODE_AUTO_COMPACT_WINDOW` en `.claude/settings.json`.

## Referencias medidas

<!-- Cifras medidas con las que comparar: fecha, sesión, contexto medio, llamadas, total. -->
- 2026-11-26, F0 (roadmap y revisión, tras `/clear`): 16 llamadas, contexto medio 100 491, 1,61 M de entrada (97 % de
  caché); arranque fijo ~80 950 por llamada (81 %). Revisor `gw-reviewer` (sonnet): 4 llamadas, 117 k.

- 2026-11-27, R3.1 (tras `/clear`): 31 llamadas, contexto medio 112 063, 3,47 M de entrada (98 % de caché); arranque
  fijo ~80 341 por llamada (72 %). Revisor `gw-reviewer` (sonnet): 4 llamadas, 131 k. El roadmap se leyó 3 veces con
  `sed`: usar `roadmap.py show|list|done`.

- 2026-11-27, cierre de `0.2` (tras `/clear`): 6 llamadas, contexto medio 90 671, 544 k de entrada (96 % de caché);
  arranque fijo ~80 171 por llamada (88 %). Sin lecturas repetidas ni subagentes.
- 2026-11-29, R6.4 (barrido de leves de `server.py`, local): 27 llamadas, contexto medio 68 122, 1,84 M de entrada
  (98 % de caché); arranque fijo ~21 562 por llamada (32 %). Subagente `gw-worker` (sonnet): 12 llamadas, 436 k.
  Revisión de bloque: 0 hallazgos. La más barata medida hasta ahora.
- 2026-11-29, R7.1 (barrido de leves de `machine_lock.py`, en la sesión): 39 llamadas, contexto medio 64 178, 2,50 M
  de entrada (98 % de caché); arranque fijo ~21 600 por llamada (34 %). Revisor `gw-reviewer` (sonnet): 4 llamadas,
  109 k, 0 hallazgos. Lo que más pesó: `pending.md` leído 8 veces (89 k arrastrados).
- 2026-11-29, R7.2 (barrido de leves de `launcher.py`, local): 29 llamadas, contexto medio 77 042, 2,23 M de entrada
  (94 % de caché); arranque fijo ~21 887 por llamada (28 %). Subagentes: `gw-worker` (sonnet) 10 llamadas, 498 k;
  `gw-reviewer` (opus) 6 llamadas, 192 k, más su subagente anidado (opus) 5 llamadas, 167 k.

- 2026-11-29, R8.1 (barrido de leves de `vendor.py` y `doctor.py`, local): 16 llamadas, contexto medio 79 113,
  1,27 M de entrada (95 % de caché); arranque fijo ~25 312 por llamada (32 %). Subagentes: `gw-worker` (sonnet) 13
  llamadas, 777 k; `gw-reviewer` (opus) 13 llamadas, 475 k, más su subagente anidado (opus) 10 llamadas, 421 k.

- 2026-11-29, R8.2 (barrido de leves de `doctor.py`, local): 17 llamadas, contexto medio 79 784, 1,36 M de entrada
  (95 % de caché); arranque fijo ~25 257 por llamada (32 %). Subagentes: `gw-worker` (sonnet) 15 llamadas, 1,04 M;
  `gw-reviewer` (opus) 4 llamadas, 96 k, más su subagente anidado (opus) 8 llamadas, 314 k.

- 2026-12-05, R12.2 (`grun hold`, local, Opus): implementación 49 llamadas, contexto medio 115 990, 5,68 M; arreglos
  36 llamadas, contexto medio 87 128, 3,14 M; `gw-worker` (opus, tandas A y B) 41 llamadas, 3,37 M; revisiones
  (`gw-reviewer` + `/code-review` anidado, opus) 48 llamadas, 2,44 M. Total 14,6 M de entrada, sin compactación.
- 2026-12-05, R12.3 (registro y `grun status`, local, Opus, implementación en `gw-worker`): sesión 75 llamadas,
  contexto medio 108 856 (suelo 46 k, techo 156 k), 8,16 M; workers tramo A (opus) 1,39 M y B (sonnet) 1,16 M;
  revisores 0,61 M. Total 11,3 M (−23 % frente a R12.2). Lecturas de orientación al empezar: ~520 k arrastrados.

- 2026-12-22, R15.2 (cobertura, solo tests, local, sonnet, reparto en dos tandas): sesión 41 llamadas, contexto medio
  103 067, 4,23 M; 6 `gw-worker` (sonnet) y 2 `gw-reviewer` (opus) 101 llamadas, 6,28 M. Total 10,5 M, sin compactación.
- 2026-12-23, R15.4 y P-rw3xen (hoja de marca y arreglo corto, local, opus): sesión 34 llamadas, contexto medio 124 306, 4,23 M,
  1 compactación; `gw-reviewer` (opus) 7 llamadas, 0,55 M. Lo más arrastrado, leer otros repos desde la sesión principal.

## Costes conocidos que no se pueden quitar

- El arranque fijo de los conectores (`Claude_Docs`, `github`, `claude-code-remote`): en Claude cloud no se pueden
  desactivar (retro F0, P1 rechazada). Solo baja haciendo menos llamadas.

- 2026-11-27, cierre de `0.3` (tras `/clear`): 10 llamadas, contexto medio 91 983, 920 k de entrada (97 % de caché); arranque fijo ~80 510 por llamada (88 %). `pending.md` leído 3 veces (P2 aplazada).
- 2026-11-27, `0.4` (tras `/clear`): 43 llamadas, contexto medio 109 636, 4,71 M de entrada (99 % de caché); arranque
  fijo ~82 187 por llamada (75 %). Subagentes `sonnet`: 28 llamadas, 1,13 M (`gw-worker` 2, `gw-reviewer` 1).
- 2026-11-28, PR de `claude/release-v0.1.0` (local, tras `/clear`): 19 llamadas, contexto medio 55 946, 1,06 M de entrada (96 % de caché); arranque fijo ~21 667 por llamada (39 %). ~5 llamadas esperando un CI que no corre (commit solo del ledger, `paths-ignore`): P1 de la retro, al flujo.
- 2026-11-28, R6.2 y revisión de bloque R6.1-R6.2 (local, tras `/clear`): 40 llamadas, contexto medio 74 484, 2,98 M de entrada (97 % de caché); arranque fijo ~21 692 por llamada (29 %). Subagentes `sonnet`: `Explore` 5 llamadas (127 k), `gw-reviewer` 6 llamadas (191 k). Sin compactación; nada que bajar de modelo.
- 2026-12-05, R12.1 (diseño de la ampliación a toda la máquina, local, Opus): 80 llamadas, contexto medio 105 572,
  8,45 M de entrada (97 % de caché), 1 compactación (techo 167 k); arranque fijo ~36 248 por llamada (34 %; antes
  ~22 k: conectores MCP nuevos). Subagentes `Explore` (sonnet): 6, 41 llamadas, 1,20 M. Lo que más pesó: `ddd.md`
  leído 12 veces (124 k arrastrados).
