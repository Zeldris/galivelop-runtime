# Questions

Questions for the user, one entry each; `python3 .claude/gw/scripts/questions.py` reads and rewrites this
file (format: header of scripts/questions.py). Answer by number: `questions.py answer "5. a, 6. ok"`.

## Q-1
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: Ruta del gpu.lock común (DDD §8, P-1)
- Recommendation: Mantener la ruta de gvoice ($XDG_STATE_HOME/galivelop/gpu.lock, con su regla de Flatpak); variable GALIVELOP_STATE_HOME con GVOICE_STATE_HOME como alias hasta R3
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-2
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Entra la base del servidor local en gvrun? (P-2)
- Recommendation: Sí, desde R4: localhost con comprobación de Host, tabla error→HTTP de gimg, health y rutas de cola; las pantallas se quedan en cada aplicación
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-3
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Cómo pasa WMF (Node) por el candado? (P-3)
- Recommendation: flock(1) como proceso hijo dentro de ollamaQueue.enqueue, con tope igual a queueTimeoutMs; sin demonio; igual para GVE
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-4
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Prioridades en la cola? (P-4)
- Recommendation: No en R1: orden por posición y luego id; prioridades entre aplicaciones, de forge, como pendiente
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-5
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Qué se hace con una huérfana? (P-5)
- Recommendation: Mantener la vuelta a la cola y añadir orphanCount: a la segunda, failed con queue.orphaned
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-6
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿De qué cola se parte? (P-6)
- Recommendation: De la de gvoice, subiendo lo general de gimg (lotes, move, pausa, progreso, vista previa, held); lo de imagen por ganchos o en gimg
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-7
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Cómo se reparten la memoria Ollama y los demás? (P-7)
- Recommendation: El desalojo pasa a gvrun: el titular que no es Ollama descarga sus modelos (keep_alive 0); la guarda de gimg queda como configuración con unload por defecto; el script de gvoice se retira en R3
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-8
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Dónde va la espera de memoria? (P-8)
- Recommendation: Dentro del candado, tras el desalojo, cancelable con WaitCancelled, con minFreeMemoryMb del perfil
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-9
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Qué forma tiene la interfaz del motor? (P-9)
- Recommendation: Engine.run(job, on_progress, should_cancel, pass_fds) -> Result, a la manera de gimg; gvoice pasa design/line/voiceprint a tipos de trabajo
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-10
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Dónde vive la cola? (P-10)
- Recommendation: Donde ya está, <data>/queue.json, sin migrar
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-11
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Quién arranca el worker? (P-11)
- Recommendation: gvrun trae el lanzador de gimg como pieza opcional; gimg lo usa desde R4 y gvoice decide
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-12
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Qué hace gvrun mientras gart y gmod no tienen código? (P-12)
- Recommendation: No esperarlos: JSON Schema propios validados por sus tests y un ProfileLoader que lee los machine_profiles de cada aplicación
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-13
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Cuándo pasan los artefactos de /0 a /1? (P-13)
- Recommendation: gvrun.lock/1 en R5 y gvrun.run/1 en R6; gvrun.queue se queda en /0
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-14
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Qué códigos de error son de gvrun? (P-14)
- Recommendation: Los existentes con su nombre y sus textos en los locales de gvrun; nuevos: queue.invalid_transition, queue.orphaned, net.non_local_host
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-15
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿gvrun doctor y gimg doctor? (P-15)
- Recommendation: gvrun doctor cubre candado, cola, huérfanas y candados de aplicación; gimg doctor lo llama
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-16
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Entra gvrun.trace/0? (P-16)
- Recommendation: Fuera de R1-R4; pendiente, se decide con GVE en R6
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-17
- Refs: F-1
- Status: answered
- Asked: 2026-11-26
- Question: ¿Se adelanta R2 a R1? (P-17)
- Recommendation: Sí: en gimg, con una copia de machine_lock.py de gvoice marcada «Copiado de gvoice@<sha>», que desaparece en R4
- Answer: ok (recomendación)
- Answered: 2026-11-26

## Q-18
- Refs: F0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Apagas el conector Claude_Docs, que este proyecto no usa? (retro P1)
- Recommendation: Sí: lo apagas tú en el entorno; /context dice cuánto pesa
- Answer: no: en Claude cloud no se pueden desactivar los conectores
- Answered: 2026-11-26

## Q-19
- Refs: F0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Apunto la referencia medida en .claude/gw/gw-opt-tokens.md? (retro P2)
- Recommendation: Sí
- Answer: ok
- Answered: 2026-11-26

## Q-20
- Refs: F0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Activo roadmap: true con docs/roadmap.md para que R1 use roadmap.py? (retro P3)
- Recommendation: Sí, al empezar 0.1
- Answer: ok
- Answered: 2026-11-26

## Q-21
- Refs: F0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Añado ci-local.py --validate al check que lista AGENTS.md? (retro P4)
- Recommendation: Sí, una línea en este PR
- Answer: ok
- Answered: 2026-11-26

## Q-22
- Refs: F0
- Status: answered
- Asked: 2026-11-26
- Question: ¿Te vale el reparto en versiones de docs/roadmap.md (R2 en gimg antes de 0.1; 0.1=R1 en 5 pasos; 0.2-0.5=R3-R6; 1.0 lo decides tú)?
- Recommendation: Sí
- Answer: ok
- Answered: 2026-11-26

## Q-23
- Refs: 0.4
- Status: answered
- Asked: 2026-11-27
- Question: 0.4 · ¿Qué leves de queue.py barro primero? Son 6: stop_batch con True==1, enqueue con generadores, _number acepta inf, poda por llegada, checks que devuelve "", items recorrido dos veces. ¿Entran todos?
- Recommendation: Sí, los 6: son pequeños, comparten archivo y cada uno lleva test rojo sin arreglo.
- Answer: sí, los 6
- Answered: 2026-11-27

## Q-24
- Refs: 0.4
- Status: answered
- Asked: 2026-11-27
- Question: 0.4 · ¿Entran también los leves de machine_lock.py (busy() con EACCES, hold() no reentrante) y fsutil.held() (ENOLCK)?
- Recommendation: Sí, después de queue.py y como segundo commit: son los de peor consecuencia (EACCES = «libre», ENOLCK = worker vivo para siempre).
- Answer: sí, segundo commit
- Answered: 2026-11-27

## Q-25
- Refs: 0.4
- Status: answered
- Asked: 2026-11-27
- Question: 0.4 · ¿Tras el barrido sigo con R5 del roadmap (protocolo gvrun.lock/1, D-13, y turno de Ollama, D-3)?
- Recommendation: Sí: el roadmap lo marca como 0.4 (R5, protocolo gvrun.lock/1 y flock en ollamaQueue.ts de WMF); empezar por el protocolo en este repo, WMF lo integra la persona o su sesión.
- Answer: sí, protocolo en este repo
- Answered: 2026-11-27

## Q-26
- Refs: R3.1
- Status: answered
- Asked: 2026-11-28
- Question: T1: ¿apunto la medida en gw-opt-tokens.md y corrijo el arranque fijo (~82 k → ~22 k)? ¿Quitaste ya los conectores/MCP sin uso (para borrar ese pendiente)?
- Recommendation: ok: aplicarla
- Answer: ok
- Answered: 2026-11-28

## Q-27
- Refs: R3.1
- Status: answered
- Asked: 2026-11-28
- Question: P1-P3 (gancho Stop sin CI en commits del ledger, aviso de main por delante en recover.py, Refs automático en merge-main.py): ¿las mando al flujo?
- Recommendation: ok: al apartado For Galivelop-workflow
- Answer: ok
- Answered: 2026-11-28

## Q-28
- Refs: R6.4
- Status: answered
- Asked: 2026-11-29
- Question: ¿Qué hago ahora? a) R6.4, barrido de los 8 leves de server.py (lo aplazaste); b) nada en este repo hasta que se hagan las pruebas externas (Deck, GVE, WMF)
- Recommendation: a) R6.4 ahora: es lo único con código que queda en este repo; 8 leves de server.py, un solo bloque para un gw-worker sonnet
- Answer: a
- Answered: 2026-11-29

## Q-29
- Refs: R6.4
- Status: answered
- Asked: 2026-11-29
- Question: ¿Etiqueto v0.4.0 y v0.5.0 ya (están en main) o espero a sus criterios de cierre (prueba en la Deck; GVE consume gvrun.run/1)?
- Recommendation: No etiquetar aún: v0.4.0 espera la prueba en la Deck y v0.5.0 a que GVE consuma gvrun.run/1, según el criterio de cierre del roadmap
- Answer: ok
- Answered: 2026-11-29

## Q-30
- Refs: R7.1
- Status: answered
- Asked: 2026-11-29
- Question: R7.1, leve 1: el hold() anidado del mismo hilo ignora should_cancel, on_wait, app y entry. ¿Entra?
- Recommendation: sí: el hold() anidado no admite should_cancel/on_wait/app/entry distintos; documentarlo en el docstring y un test que lo fije (no cambiar el comportamiento)
- Answer: ok
- Answered: 2026-11-29

## Q-31
- Refs: R7.1
- Status: answered
- Asked: 2026-11-29
- Question: R7.1, leve 2: test_lock_protocol mata solo el Python hijo; flock(1) y sleep 60 siguen con el candado. ¿Entra?
- Recommendation: sí: start_new_session y matar el grupo, para no dejar flock(1) y sleep 60 vivos con el candado
- Answer: ok
- Answered: 2026-11-29

## Q-32
- Refs: R7.1
- Status: answered
- Asked: 2026-11-29
- Question: R7.1, leve 3: test_another_thread_still_waits solo mira got == [], no que la causa sea WaitCancelled. ¿Entra?
- Recommendation: sí: capturar la excepción del hilo y comprobar que es WaitCancelled
- Answer: ok
- Answered: 2026-11-29

## Q-33
- Refs: R7.1
- Status: answered
- Asked: 2026-11-29
- Question: R7.1, leve 4: test_ollama test_deep_json_is_nothing_loaded pasa sin arreglo (el arreglo está en machine_lock.holder). ¿Entra?
- Recommendation: sí: dejar test_deep_json_is_nothing_loaded como regresión (comentado) y añadir el test que sí falla sin arreglo en machine_lock.holder
- Answer: ok
- Answered: 2026-11-29

## Q-34
- Refs: R7.2
- Status: answered
- Asked: 2026-11-29
- Question: Retro de R7.2: ¿qué propuestas P1-P5 apruebas?
- Recommendation: aprobar las cinco (P1 revisor sonnet salvo guardas y concurrencia; P2 al flujo; P3 y P4 aplicar; P5 barrido R8.1 para la próxima versión)
- Answer: todas, según la recomendación
- Answered: 2026-11-29

## Q-35
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Ampliación a todas las colas: ¿qué controla gvrun?
- Recommendation: solo lo que corre en esta máquina; GitHub Actions, Render y las sesiones en la nube como mucho se muestran
- Answer: según la recomendación
- Answered: 2026-12-05

## Q-36
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Ampliación: ¿cómo se coordina entre aplicaciones?
- Recommendation: sin servicio central: plazas por recurso como candados en el estado común, más un registro que lee gvrun status
- Answer: según la recomendación
- Answered: 2026-12-05

## Q-37
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Ampliación: ¿en qué orden entran los recursos?
- Recommendation: GPU en todas las apps, luego política única de Ollama, luego CPU pesada, luego cuotas de APIs; Claude Code solo se mide
- Answer: según la recomendación
- Answered: 2026-12-05

## Q-38
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Ampliación: ¿cómo lo usan los consumidores que no son Python?
- Recommendation: un protocolo publicado con esquema por recurso nuevo, como gvrun.lock/1
- Answer: según la recomendación
- Answered: 2026-12-05

## Q-39
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Ampliación: ¿quién muestra el estado de la máquina?
- Recommendation: gvrun da los datos (JSON y gvrun status); el ADE (T18, T27) y GVTerm (T23) los pintan
- Answer: según la recomendación
- Answered: 2026-12-05

## Q-40
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: ¿Qué se hace con el PR de R8.2 antes de empezar?
- Recommendation: fusionar el PR de R8.2 con el CI en verde y abrir una rama de diseño nueva
- Answer: según la recomendación; R8.2 ya estaba en main (PR #15), rama claude/coordinacion-maquina desde origin/main
- Answered: 2026-12-05

## Q-41
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Ollama (D-24): ¿quién instala y arranca el único Ollama de la máquina?
- Recommendation: la unidad galivelop-ollama.service de gdev es el único Ollama de esta máquina; el instalador de WMF usa el externo cuando lo hay (ya tiene ollama_externo) y abrir-opencode.sh no arranca otro
- Answer: ok
- Answered: 2026-12-05

## Q-42
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Puerto 8765, que usan gvoice y GVE: ¿cuál se mueve?
- Recommendation: GVE se mueve (por ejemplo a 8766): se lanza con start.sh y ya acepta el puerto; gvoice se queda en 8765. R12.3 avisará de los choques futuros
- Answer: ok
- Answered: 2026-12-05

## Q-43
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Claude Code (D-26): ¿dónde se suma el gasto de todos los repos?
- Recommendation: en Galivelop-workflow, dueño del ledger y de gw-metrics; gvrun status solo lo muestra si existe
- Answer: ok
- Answered: 2026-12-05

## Q-44
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Tareas externas: ¿cómo se entregan a cada repo?
- Recommendation: cuando la pieza de gvrun está en main, la persona abre una sesión en ese repo con el texto de su tarea externa del roadmap; gvrun nunca escribe en otros repos
- Answer: ok
- Answered: 2026-12-05

## Q-45
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Retro R12.1, P1: ¿leer docs/design/ddd.md con grep de títulos y sed del rango, nunca entero?
- Recommendation: sí: una línea en .claude/gw/gw-opt-tokens.md
- Answer: ok
- Answered: 2026-12-05

## Q-46
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Retro R12.1, P2: en un diseño con inventario grande, ¿escribir el inventario en el repo y pedir /clear antes de diseñar?
- Recommendation: sí: una línea en .claude/gw/gw-opt-tokens.md
- Answer: ok
- Answered: 2026-12-05

## Q-47
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Retro R12.1, P3: ¿quitar los conectores MCP que este repo no usa (claude-artifacts, Claude_Docs, easel; ~14 k por llamada)?
- Recommendation: quítalos tú por proyecto (/context o .claude/settings.local.json), no en la cuenta
- Answer: ok
- Answered: 2026-12-05

## Q-48
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Retro R12.1, P4: ¿sin barrido nuevo de leves (R11.1 ya aprobada los cubre)?
- Recommendation: ok: sin barrido nuevo; R11.1 sigue en pending.md
- Answer: ok
- Answered: 2026-12-05

## Q-49
- Refs: R12.1
- Status: answered
- Asked: 2026-12-05
- Question: Retro R12.1, W1-W2: ¿se pasan tal cual a Galivelop-workflow (change-size solo con código; Stop sin esperar CI en ramas intermedias)?
- Recommendation: ok: W1 y W2 se apuntan en la retro para gw-harvest, sin tocar nada aquí
- Answer: ok
- Answered: 2026-12-05

## Q-50
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2: ¿gvrun hold lanza la orden como hijo y espera, o la sustituye con exec (misma pid, sin limpieza al acabar)?
- Recommendation: hijo: gvrun hold espera a la orden, le reenvía SIGINT/SIGTERM/SIGHUP/SIGQUIT, vacía el titular al acabar y devuelve su código (128+N si murió por señal, como el shell); si gvrun muere con kill -9, el hijo sigue con el candado (invariante 3)
- Answer: ok
- Answered: 2026-12-05

## Q-51
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2: ¿qué códigos propios devuelve gvrun hold cuando no llega a lanzar la orden?
- Recommendation: 75 tope vencido (el mismo que la receta flock -E 75 de gvrun.lock/1, para que cambiar de flock a gvrun hold no cambie el código); 125 fallo de gvrun (uso incorrecto, recurso desconocido, candado inaccesible, Ollama que no suelta); 126/127 orden no ejecutable / no encontrada (como env y timeout); espera cancelada por señal: 128+N, y se reescribe la invariante 18 para decir que lo distingue el mensaje y que la orden no corrió
- Answer: ok
- Answered: 2026-12-05

## Q-52
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2: ¿--timeout en segundos y solo para la espera?
- Recommendation: sí: segundos con punto decimal (sin depender del idioma), solo cuenta la espera, no la orden; --timeout 0 prueba una vez sin esperar (como flock -n)
- Answer: ok
- Answered: 2026-12-05

## Q-53
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2: ¿cómo se comporta --evict-ollama?
- Recommendation: sí: con --evict-ollama, tras tomar gpu descarga todos los modelos (modo unload de D-7, URL de GVRUN_OLLAMA_URL o la de serie) y espera hasta 15 s; si quedan, suelta gpu sin lanzar y sale 125 con engine.ollama_loaded; Ollama apagado = nada que descargar. Sin la opción no se toca Ollama (que sea por defecto lo decide R12.5)
- Answer: ok
- Answered: 2026-12-05

## Q-54
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2: ¿forma de la orden y alcance?
- Recommendation: sí: python3 -m gvrun hold gpu [--app A] [--timeout S] [--evict-ollama] -- <orden>; solo gpu hasta R12.4 (cpu da recurso desconocido); un aviso en stderr al empezar a esperar con el titular; sin ejecutable gvrun instalado en esta tarea (es del instalador)
- Answer: ok
- Answered: 2026-12-05

## Q-55
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, revisión, hallazgo 4: ¿qué se hace con la señal al grupo que llega dos veces a la orden: (a) mirar /proc, (b) grupo propio y tcsetpgrp, (c) documentarlo?
- Recommendation: c: documentarlo en la ficha y el DDD con un test de killpg; (a) no lo evita (la señal al grupo llega a la vez a los dos) y (b) con tcsetpgrp es el control de trabajos de un shell, mucho riesgo para R12.2; si algún consumidor lo sufre, (b) va a pending.md
- Answer: ok
- Answered: 2026-12-05

## Q-56
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, revisión: ¿qué arreglos entran en este PR?
- Recommendation: arreglar 1-4 y, con ellos, 5 (regla de REVIEW.md), 8 (va con el 3), 6, 7, 10, 12 y 13 (baratos, en las mismas líneas); 9 y 11 a pending.md; un subagente gw-worker opus (señales y candado)
- Answer: ok
- Answered: 2026-12-05

## Q-57
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, gw-opt-tokens P1: ¿apuntar que la implementación de un módulo nuevo con el diseño cerrado va a un gw-worker y la sesión principal solo planea y revisa? (sesión de implementación: 49 llamadas, contexto medio 116 k, techo 158 k, a 2 k de la compactación; 5,68 M de entrada)
- Recommendation: sí: nota en .claude/gw/gw-opt-tokens.md; la regla ya está en gw-orchestrate-dealer, falta aplicarla
- Answer: ok
- Answered: 2026-12-05

## Q-58
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, gw-opt-tokens P2: ¿apuntar que la sesión principal no hace cat de varios archivos enteros al empezar (ADR, machine_lock.py, protocolo, __main__.py: 7 k que se arrastraron 310 k; ddd.md + ollama.py + errors.py, 181 k) sino grep -n de firmas y secciones, y el worker lee entero?
- Recommendation: sí: misma nota, junto a la de R9
- Answer: ok
- Answered: 2026-12-05

## Q-59
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, gw-opt-tokens P3: ¿apuntar la referencia medida de R12.2 (14,6 M de entrada entre sesiones y subagentes, todo Opus)?
- Recommendation: sí: referencia medida de R12.2 en gw-opt-tokens.md
- Answer: ok
- Answered: 2026-12-05

## Q-60
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, retro P1: ¿añadir a REVIEW.md una sección corta con las cuatro trampas de un programa que envuelve una orden (SIGCHLD, descriptores heredados, morir por la misma señal, señal al grupo), que causaron el grave y los tres medios?
- Recommendation: sí
- Answer: ok
- Answered: 2026-12-05

## Q-61
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, retro P2: ¿rellenar testMap en .claude/gw.json (gvrun/<m>.py -> tests/test_<m>.py; un test cambiado se corre él mismo; command: python3 -m unittest) para que el pre-push de rama y tests-for.py --run corran los tests del módulo?
- Recommendation: sí
- Answer: ok
- Answered: 2026-12-05

## Q-62
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, retro P3 (al flujo): ¿proponer que el informe del gw-worker traiga la salida de red-without-fix.sh por cada test nuevo, y que el revisor marque uno sin ella?
- Recommendation: sí, en la retro bajo «For Galivelop-workflow»
- Answer: ok
- Answered: 2026-12-05

## Q-63
- Refs: R12.2
- Status: answered
- Asked: 2026-12-05
- Question: R12.2, retro P4: ¿cuándo se barren las leves de gvrun/hold.py y tests/test_hold.py?
- Recommendation: aplazar: barrido de las 5 leves de hold.py/test_hold.py al cerrar R12 o dentro de R12.4
- Answer: ok
- Answered: 2026-12-05

## Q-64
- Refs: R12.3
- Status: answered
- Asked: 2026-12-05
- Question: Registro de aplicaciones (R12.3): a) uno por aplicación, <state>/apps/<app>.json, como dice §9.2; b) uno por proceso, <state>/apps/<app>-<pid>.json
- Recommendation: b) uno por proceso, apps/<app>-<pid>.json: dos instancias de la misma aplicación (dos worktrees, servidor y worker en procesos distintos) no se pisan; el puerto repetido se ve; DDD §9.2 cambia el nombre
- Answer: ok (b, uno por proceso)
- Answered: 2026-12-05

## Q-65
- Refs: R12.3
- Status: answered
- Asked: 2026-12-05
- Question: Quién escribe el registro (R12.3): a) automático en el worker y en gvrun hold --app, y el servidor con una llamada explícita de la aplicación; b) todo automático, añadiendo el nombre de la app a server.App y registrando en write_state
- Recommendation: a) worker (Worker.run) y gvrun hold --app automáticos; el servidor, con registry.registered(app, port=, data=) que la aplicación pone alrededor de su servidor (write_state no conoce el nombre de la app ni su ciclo de vida); los papeles del mismo proceso se unen en un registro
- Answer: ok (a)
- Answered: 2026-12-05

## Q-66
- Refs: R12.3
- Status: answered
- Asked: 2026-12-05
- Question: Cómo saber que el proceso de un registro o espera vive (R12.3): a) solo kill(pid, 0), como serve.json; b) además la hora de arranque del proceso guardada en el registro
- Recommendation: b) kill(pid, 0) y además pidStart (campo 22 de /proc/<pid>/stat) guardado en el registro: un pid reutilizado no pasa por vivo ni da un puerto repetido falso; sin /proc, solo kill
- Answer: ok (b)
- Answered: 2026-12-05

## Q-67
- Refs: R12.3
- Status: answered
- Asked: 2026-12-05
- Question: Quién limpia los registros de procesos muertos (R12.3): a) el propio proceso al salir y, al registrarse, los muertos de su misma aplicación; doctor avisa del resto; b) nadie: doctor avisa y la persona los borra
- Recommendation: a) cada proceso borra el suyo al salir limpio; al registrarse, una aplicación borra los registros muertos de esa misma aplicación; status los oculta y doctor avisa de los que queden. status y doctor no borran nada (lectura pura, D-15)
- Answer: ok (a)
- Answered: 2026-12-05

## Q-68
- Refs: R12.3
- Status: answered
- Asked: 2026-12-05
- Question: gw-opt-tokens T1: pedir /clear tras cada tramo revisado y subido de una tarea repartida (no solo al cerrar la tarea)?
- Recommendation: sí: nota del proyecto ahora y propuesta al flujo en la retro
- Answer: ok
- Answered: 2026-12-05

## Q-69
- Refs: R12.3
- Status: answered
- Asked: 2026-12-05
- Question: gw-opt-tokens T2: proponer al flujo un aviso del gancho cuando la sesión principal hace Read entero de un archivo de más de ~150 líneas?
- Recommendation: sí, al flujo (no se parchea la copia local)
- Answer: ok
- Answered: 2026-12-05

## Q-70
- Refs: R12.3
- Status: answered
- Asked: 2026-12-05
- Question: retro R1: los lectores de archivos que escriben otros procesos (registro, candados, estado de la máquina) a un gw-worker opus, con la lista de registros hostiles en el encargo?
- Recommendation: sí: fila en selector.cases y lista en gw-orchestrate-dealer.md
- Answer: ok
- Answered: 2026-12-05

## Q-71
- Refs: R12.3
- Status: answered
- Asked: 2026-12-05
- Question: retro R2: tarea de barrido de leves de gvrun/hold.py y tests/test_hold.py (pending.md líneas 30, 31, 33, 34, 35) para 0.7?
- Recommendation: sí: barrido de hold.py y test_hold.py (5 leves) en 0.7
- Answer: ok
- Answered: 2026-12-05

## Q-72
- Refs: R12.4
- Status: answered
- Asked: 2026-12-05
- Question: R12.4: ¿qué titular escribe la plaza de gpu? a) gvrun.lock/1 como hoy; b) gvrun.slot/1 (lock/1 + resource y slot)
- Recommendation: a: gpu.lock sigue escribiendo gvrun.lock/1 sin cambios (WMF lo lee y la invariante 6 lo protege); gvrun.slot/1 es solo para las plazas de <state>/slots/
- Answer: a
- Answered: 2026-12-05

## Q-73
- Refs: R12.4
- Status: answered
- Asked: 2026-12-05
- Question: R12.4: si <state>/resources.json está roto o tiene valores no válidos, ¿qué hace quien pide una plaza? a) falla; b) usa las capacidades de serie y avisa
- Recommendation: a: error claro (machine.bad_resources, 125 en gvrun hold) sin tomar nada; solo si no existe el archivo valen las de serie
- Answer: a
- Answered: 2026-12-05

## Q-74
- Refs: R12.4
- Status: answered
- Asked: 2026-12-05
- Question: R12.4: ¿en qué orden se toman los recursos que añada la persona? a) tras gpu y cpu, alfabético; b) en el orden en que salen en resources.json
- Recommendation: a: gpu, cpu y después los añadidos por la persona por orden alfabético; gpu siempre capacidad 1 (otro valor es error)
- Answer: a
- Answered: 2026-12-05

## Q-75
- Refs: R12.4
- Status: answered
- Asked: 2026-12-05
- Question: R12.4: si la persona baja una capacidad mientras hay titulares, ¿vale documentarlo? a) sí, se documenta; b) quien entra mira todas las plazas existentes y cuenta las ocupadas
- Recommendation: a: la capacidad se lee al empezar a pedir; bajarla con titulares dentro puede dejar de momento más titulares que la nueva cifra: se documenta, sin vigilar plazas sobrantes
- Answer: a
- Answered: 2026-12-05

## Q-76
- Refs: R12.4
- Status: answered
- Asked: 2026-12-05
- Question: R12.4: en gvrun hold, ¿--evict-ollama sin gpu, recursos repetidos y --timeout con varios recursos? a) como la recomendación; b) otra cosa
- Recommendation: a: --evict-ollama sin gpu en la lista es error de uso (125); un recurso repetido en la lista se toma una vez; --timeout cubre la toma de todos y, si vence, se sueltan las ya tomadas
- Answer: a
- Answered: 2026-12-05

## Q-77
- Refs: R12.4
- Status: answered
- Asked: 2026-12-05
- Question: Si se baja la capacidad de un recurso con alguien dentro de una plaza alta (Q-75), gvrun status y gvrun doctor no muestran esa plaza. ¿Se listan también las plazas altas ocupadas?
- Recommendation: a) sí: listarlas mientras sigan ocupadas, con un aviso status.slot_over_capacity (lectura pura de slots/<recurso>/); b) no: dejarlo como dice hoy el protocolo (solo 0..capacidad-1)
- Answer: a
- Answered: 2026-12-05

## Q-78
- Refs: R12.4
- Status: answered
- Asked: 2026-12-05
- Question: retro T1: ¿revisar con sonnet el cierre del bloque cuando todos los tramos ya se revisaron con opus (2,3 M en R12.4)?
- Recommendation: sí: sonnet en el cierre cuando todos los tramos ya se revisaron con opus
- Answer: ok
- Answered: 2026-12-05

## Q-79
- Refs: R12.4
- Status: answered
- Asked: 2026-12-05
- Question: retro S1: ¿tarea R13.4 en 0.7 para barrer las 5 leves de gvrun/status.py?
- Recommendation: sí: R13.4 en 0.7 con las 5 leves de gvrun/status.py
- Answer: ok
- Answered: 2026-12-05

## Q-80
- Refs: R12.5
- Status: answered
- Asked: 2026-12-05
- Question: R12.5: cuando hay modelos de Ollama cargados y nadie tiene gpu, ¿qué es en gvrun doctor? a) un aviso que no cambia el código de salida; b) un problema (salida 1)
- Recommendation: a) aviso sin cambiar el código de salida: doctor gana una lista warnings aparte de problems (WMF deja el narrador cargado entre turnos a propósito, así que con b doctor saldría en 1 a menudo); b) problema de doctor, código de salida 1
- Answer: a
- Answered: 2026-12-05

## Q-81
- Refs: R12.5
- Status: answered
- Asked: 2026-12-05
- Question: Retro R12.5, P1: ¿fijar GVRUN_OLLAMA_URL a un puerto cerrado para toda la suite de tests en un solo sitio, con un test que falle si falta?
- Recommendation: sí, ahora en esta rama: es pequeño y protege el Ollama real de la máquina
- Answer: ok
- Answered: 2026-12-06

## Q-82
- Refs: R12.5
- Status: answered
- Asked: 2026-12-05
- Question: Retro R12.5, S1: ¿añadir al barrido R13.4 las leves que dejó la revisión de R12.5?
- Recommendation: sí: ampliar la fila R13.4, sin tarea nueva
- Answer: ok
- Answered: 2026-12-06

## Q-83
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿el gasto de una cuota es instantáneo (take suma y suelta el candado al momento; la aplicación llama después y no retiene nada), y no un titular retenido durante la llamada?
- Recommendation: sí: take toma el flock solo para leer, sumar y escribir, y lo suelta; la llamada va después. Las cuotas salen del orden D-21 y no se toman con gvrun hold; las llamadas a la vez se limitan con una plaza (gvrun hold <recurso>)
- Answer: ok
- Answered: 2026-12-20

## Q-84
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿qué ventana: deslizante (lo gastado en los últimos N segundos), fija alineada a un reinicio con hora y zona, o las dos según el límite?
- Recommendation: las dos, por límite: deslizante de serie (cubos por segundo para ventanas cortas y por minuto para las de un día, para que el archivo no crezca) y fija con hora y zona solo cuando la tabla del proveedor la documenta
- Answer: ok
- Answered: 2026-12-20

## Q-85
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿de dónde salen los límites: una tabla que trae gvrun con fecha y fuente, que la persona puede cambiar en <state>/quotas.json, o solo el archivo de la persona?
- Recommendation: tabla en el repo con los límites del nivel gratuito, cada uno con checked y source; la persona los cambia en <state>/quotas.json (lo escribe ella, gvrun nunca; roto, quota.bad_limits sin aplicar a medias); gvrun doctor avisa de un límite comprobado hace más de 90 días
- Answer: ok
- Answered: 2026-12-20

## Q-86
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿con la cuota agotada, take falla al momento con quota.exhausted y retry_after, y espera solo con --wait S si cabe dentro de S?
- Recommendation: sí: sin --wait falla al momento con quota.exhausted y retry_after; con --wait S espera solo si cabe dentro de S, si no falla ya; un coste mayor que el límite es quota.too_big
- Answer: ok
- Answered: 2026-12-20

## Q-87
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿un 429 se comparte: la app que lo recibe lo apunta (gvrun quota block) y las demás ven la cuota agotada hasta entonces?
- Recommendation: sí, en R13.1: gvrun quota block <nombre> --for S; todas las apps ven la cuota agotada hasta entonces
- Answer: ok
- Answered: 2026-12-20

## Q-88
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿el gasto que gvrun no ve (VeriNews en producción, otra máquina, la consola del proveedor) se cubre sin margen automático, bajando la persona los límites?
- Recommendation: sin margen automático: si la clave se usa fuera de la máquina, la persona baja sus límites en quotas.json; el block del 429 cubre el resto
- Answer: ok
- Answered: 2026-12-20

## Q-89
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿qué identifica una cuota: un nombre libre que es el proveedor, o proveedor.modelo donde el proveedor limita por modelo, y uno por clave cuando hay dos claves del mismo proveedor?
- Recommendation: nombre libre con la regla de los recursos; la tabla usa el proveedor (groq) y proveedor.modelo solo donde el proveedor limita por modelo; dos claves distintas del mismo proveedor son dos nombres que pone la persona (groq-tarkor, groq-verinews)
- Answer: ok
- Answered: 2026-12-20

## Q-90
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿en qué se gasta: peticiones y tokens, cobrando los tokens por adelantado como tope y sin corregir con usage tras la llamada?
- Recommendation: take cobra siempre 1 en requests y --tokens N como tope (estimación del prompt + max_tokens, que WMF ya fija); sin corrección tras la llamada en R13.1, queda pendiente un gvrun quota settle para cuando un consumidor lea usage
- Answer: ok
- Answered: 2026-12-20

## Q-91
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 1: ¿el cliente TypeScript de WMF (R13.2) llama a la CLI gvrun quota take --json, y no reimplementa el flock en Node?
- Recommendation: por la CLI: gvrun quota take ... --json con execFile, sin reimplementar el protocolo en TypeScript; sin gvrun instalado, el cliente de referencia avisa y sigue (la app no se para por no tener contador)
- Answer: ok
- Answered: 2026-12-20

## Q-92
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 2: ¿la tabla de serie se llena ya en R13.1 con los seis proveedores de WMF, buscados en fuentes primarias, y va dentro del paquete gvrun para viajar con las copias vendorizadas?
- Recommendation: sí: los seis de WMF (Cerebras, Mistral, SambaNova, Cloudflare, Gemini, Groq), nivel gratuito, buscados en fuentes primarias con la skill research por un subagente; la tabla va dentro del paquete (gvrun/quota_limits.json) para que viaje con las copias vendorizadas
- Answer: ok
- Answered: 2026-12-20

## Q-93
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 2: ¿un nombre de cuota sin límites (ni en la tabla ni en quotas.json) es un error quota.unknown, y no un contador sin límite?
- Recommendation: falla con quota.unknown: un nombre mal escrito contaría sin límite y nadie se enteraría; la persona añade el suyo en quotas.json
- Answer: ok
- Answered: 2026-12-20

## Q-94
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 2: ¿las cuotas se ven en gvrun quota status y en gvrun status --json, y las esperas de take --wait se apuntan como las demás esperas?
- Recommendation: sí: gvrun quota status [nombre] [--json] y una sección quotas en gvrun status --json (usado y límite por ventana, block vigente, límites caducados); una espera de take --wait se apunta como gvrun.wait/0 con resource quota:<nombre>
- Answer: ok
- Answered: 2026-12-20

## Q-95
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 2: ¿códigos de salida de gvrun quota take: 0 concedido, 75 agotado o bloqueado, 125 cualquier otro fallo de gvrun, como gvrun hold?
- Recommendation: sí: 0 concedido; 75 agotado o bloqueado (temporal, con retry_after en el JSON), el mismo que el tiempo agotado de gvrun hold; 125 cualquier otro fallo de gvrun (quota.too_big, quota.unknown, quota.bad_limits, uso)
- Answer: ok
- Answered: 2026-12-20

## Q-96
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 3: la búsqueda (docs/research/quota-limits.md) solo da límites del nivel gratuito de Cerebras y Cloudflare; Gemini y Groq los enseñan en la consola de la cuenta, Mistral no tiene API gratuita y SambaNova ya no lista DeepSeek-V3.1. ¿La tabla de serie trae solo lo de fuente primaria y el resto lo escribe la persona en quotas.json?
- Recommendation: sí: la tabla trae solo lo de fuente primaria (Cerebras gpt-oss-120b y el día de Cloudflare), contrastado por la sesión con las páginas antes del tramo C; Gemini y Groq los copia la persona de su consola a quotas.json; Mistral y SambaNova sin entrada
- Answer: ok
- Answered: 2026-12-20

## Q-97
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 3: Cloudflare cuenta en neurons (10 000 al día, 00:00 UTC). ¿Se escribe en tokens con la tarifa de salida, sin añadir una unidad neurons?
- Recommendation: sin unidad nueva: el límite diario de Cloudflare se escribe en tokens con la tarifa de salida (10 000 neurons ≈ 48 800 tokens, la más cara: nunca se pasa), ventana fija a las 00:00 UTC y el cálculo en source
- Answer: ok
- Answered: 2026-12-20

## Q-98
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 3: ¿se manda a WMF un Aviso de gvsd con lo que encontró la búsqueda (Mistral sin API gratuita, DeepSeek-V3.1 fuera de SambaNova)?
- Recommendation: sí: Aviso de gvsd a WMF con docs/research/quota-limits.md: Mistral sin API gratuita (402), DeepSeek-V3.1 fuera de SambaNova y gemini-flash-latest sin modelo fijo
- Answer: ok
- Answered: 2026-12-20

## Q-99
- Refs: R13.1
- Status: answered
- Asked: 2026-12-20
- Question: R13.1 ronda 3: con la tabla casi vacía, ¿el cliente de referencia (R13.2) trata un 125 (quota.unknown, quota.bad_limits) como sin gvrun: avisa y sigue?
- Recommendation: sí: 125 (quota.unknown, quota.bad_limits) avisa y sigue, como sin gvrun instalado; solo 75 hace pasar al siguiente proveedor
- Answer: ok

## Q-100
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Aplicar la actualización a v0.11.0 con apply.py --update en claude/gw-update-0.11.0 (117 archivos del flujo, 1 script nuevo exec-default-signals.py, gw.json migrado a 0.11.0; reemplaza ediciones locales en archivos del flujo, toca .githooks/ y puede tocar .claude/settings.json)? a) sí b) no
- Recommendation: a) sí: --update ahora en esta rama
- Answer: a
- Answered: 2026-12-20

## Q-101
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Crear en el repo las dos notas personales .claude/gw/gw-media-content.md y gw-media-content-web.md (vienen de ~/.claude/gw/notas: carpeta docs/difusion, canales, plantilla del muro de Portal-Galivelop)? a) sí b) no
- Recommendation: b) no: --no-personal-notes; nunca se han subido al repo y el proyecto no publica difusión desde aquí
- Answer: b
- Answered: 2026-12-20

## Q-102
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: core.hooksPath es una ruta absoluta (la carpeta .githooks de este checkout), así que un worktree corre los ganchos de otra rama. ¿Lo paso a relativo (git config core.hooksPath .githooks, solo config local)? a) sí b) no
- Recommendation: a) sí: git config core.hooksPath .githooks
- Answer: a
- Answered: 2026-12-20

## Q-103
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Retro 0.11.0, P1: ¿añadir en AGENTS.md, fase 1, «con PR a una rama de versión, review-scope.py --base origin/release/<versión>»?
- Recommendation: sí: una frase en AGENTS.md, sin riesgo
- Answer: sí
- Answered: 2026-12-20

## Q-104
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Retro 0.11.0, W1 (al flujo): ¿pedir que questions.py add tome el id más alto también de las ramas remotas claude/* y la de versión, o avise del choque?
- Recommendation: sí
- Answer: sí
- Answered: 2026-12-20

## Q-105
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Retro 0.11.0, W2 (al flujo): ¿pedir que private-check corra sobre lo preparado en el pre-commit, no solo en el pre-push?
- Recommendation: sí
- Answer: sí
- Answered: 2026-12-20

## Q-106
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Retro 0.11.0, W3 (al flujo): ¿pedir que change-size excluya el mismo conjunto de copias del flujo que review-scope.py (.claude/skills/gw-*, .agents/skills/, .githooks/)?
- Recommendation: sí (repetida de la retro de 0.10.2)
- Answer: sí
- Answered: 2026-12-20

## Q-107
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Retro 0.11.0, W4 (al flujo): ¿pedir que gw-update borre .claude/skills/*/SKILL.md.bak tras el paso 4.7 (y a gvsd que no guarde copias dentro de un repo git)?
- Recommendation: sí
- Answer: sí
- Answered: 2026-12-20

## Q-108
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Retro 0.11.0, W5 (al flujo): ¿pedir que apply.py --dry-run liste en el merge de .claude/gw.json las claves que añade o cambia?
- Recommendation: sí
- Answer: sí
- Answered: 2026-12-20

## Q-109
- Refs: gw-update-0.11.0
- Status: answered
- Asked: 2026-12-20
- Question: Retro 0.11.0, W6 (al flujo): ¿pedir que review-scope.py tome por defecto como base el upstream de la rama cuando casa con releaseCheckBranches?
- Recommendation: sí: es el arreglo de fondo de P1
- Answer: sí
- Answered: 2026-12-20

## Q-110
- Refs: R13.2
- Status: answered
- Asked: 2026-12-21
- Question: ¿Cómo se instala la orden gvrun para que la use WMF? Hoy no hay ninguna en el PATH y sin ella el cliente solo avisa y deja llamar.
- Recommendation: tarea aparte que instale un envoltorio 'gvrun' en el PATH; no entra en R13.2
- Answer: ok
- Answered: 2026-12-21

## Q-111
- Refs: R13.2
- Status: answered
- Asked: 2026-12-21
- Question: Cliente TypeScript de R13.2: ¿valen Retry-After ausente o ilegible = 60 s, tiempo límite del hijo = 5 s y sin --wait?
- Recommendation: sí, dejarlos así
- Answer: ok
- Answered: 2026-12-21

## Q-112
- Refs: R13.3
- Status: answered
- Asked: 2026-12-21
- Question: Retro R13.3, P1: en diffs de menos de ~200 líneas de código, ¿el revisor revisa él, sin lanzar /code-review anidado?
- Recommendation: Aplicar: el revisor opus ya tiene contexto limpio
- Answer: ok
- Answered: 2026-12-21

## Q-113
- Refs: R13.3
- Status: answered
- Asked: 2026-12-21
- Question: Retro R13.3, P2: ¿mirar el PR anterior solo con 'gh pr view <n> --json state' y no leer fichas de tareas fusionadas?
- Recommendation: Aplicar: sin riesgo
- Answer: ok
- Answered: 2026-12-21

## Q-114
- Refs: R13.3
- Status: answered
- Asked: 2026-12-21
- Question: Retro R13.3, W1: ¿proponer al flujo que gw-reviewer revise sin anidar otro revisor?
- Recommendation: Enviarlo a Galivelop-workflow con gvsd
- Answer: ok
- Answered: 2026-12-21

## Q-115
- Refs: R13
- Status: answered
- Asked: 2026-12-21
- Question: Petición P-hbeekq de galivelop-social-manage: que los AppImage de todas tus apps vivan en ~/Desktop/galivelop-apps/. ¿a) la acepto, b) la rechazo (con qué motivo)?
- Recommendation: a: aceptar. gvrun no tiene AppImage ni instalador; cuesta anotar la regla (~/Desktop/galivelop-apps/) en la tarea R13.6, que instala la orden gvrun, y entregar ese commit
- Answer: a
- Answered: 2026-12-21

## Q-116
- Refs: R13.4
- Status: answered
- Asked: 2026-12-21
- Question: Retro de R13.4, P1: ¿el worker de un barrido de leves pasa a sonnet (opus solo si cambia cómo se leen registros, candados o esperas)? a) sí, b) no. El de R13.4 (opus) costó 3,23 M, el 56 % del total.
- Recommendation: a: sí
- Answer: a
- Answered: 2026-12-21

## Q-117
- Refs: R13.4
- Status: answered
- Asked: 2026-12-21
- Question: Retro de R13.4, S1: ¿la leve de las credenciales de GVRUN_OLLAMA_URL (salen en el error de gvrun hold y pueden ir al DNS) entra en la tarea R13.5? a) sí, b) no, se queda en pendientes.
- Recommendation: a: sí
- Answer: a
- Answered: 2026-12-21

## Q-118
- Refs: R13.4
- Status: answered
- Asked: 2026-12-21
- Question: Retro de R13.4, W1 y W2: ¿envío a Galivelop-workflow los dos fallos del gancho Stop (pide commit de cambios a medias de un worker; pide esperar el CI cuando ya se está esperando)? a) sí, b) no.
- Recommendation: a: sí
- Answer: a
- Answered: 2026-12-21

## Q-119
- Refs: R13.5
- Status: answered
- Asked: 2026-12-21
- Question: R13.5 está en 0.8 en el roadmap, pero la bitácora manda hacerla desde release/0.7. a) cerrar antes 0.7 (PR release/0.7 → main, se pide confirmación antes de fusionar) y hacer R13.5 en release/0.8; b) meter R13.5 en 0.7 y cerrar después.
- Recommendation: a: las cuatro tareas de 0.7 (R13.1-R13.4) están fusionadas en release/0.7 y AGENTS.md la sube a main al cerrar la versión; R13.5 figura en 0.8 en el roadmap, así que no debe entrar en release/0.7
- Answer: a
- Answered: 2026-12-21

## Q-120
- Refs: R13.6
- Status: answered
- Asked: 2026-12-21
- Question: Petición P-6vq9c6 de galivelop-models: que gvrun lea el perfil de máquina de gmod (commit en main con test sobre un ejemplo de la salida). ¿a) la acepto, b) la rechazo (con qué motivo)?
- Recommendation: a: aceptar, como tarea nueva de 0.8 o posterior (sustituir el ProfileLoader, D-12, por la lectura de gmod), comprobando antes si gmod ya pasó a gmod.machine/1
- Answer: a
- Answered: 2026-12-21

## Q-121
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Retro R13.7, P1: ¿apunto en .claude/gw/gw-orchestrate-dealer.md que la sesión principal trate el worktree de un worker con git -C y rutas absolutas, sin cd? Recomiendo sí.
- Answer: sí
- Answered: 2026-12-21

## Q-122
- Refs:
- Status: answered
- Asked: 2026-12-21
- Question: Retro R13.7, W1: ¿propongo la misma regla a Galivelop-workflow (Petición con gvsd send)? Recomiendo sí.
- Answer: sí
- Answered: 2026-12-21

## Q-123
- Refs: R13.8
- Status: answered
- Asked: 2026-12-21
- Question: R13.8: gmod.machine/0 (lo que imprime `gmod detect --json`) solo describe el hardware (CPU, RAM, GPU, API, SO); no trae timeoutS, minFreeMemoryMb ni engine, así que no puede sustituir al ProfileLoader, y H6 (paso a /1) sigue abierto. ¿a) gvrun gana un lector de gmod.machine/0, lo muestra en gvrun doctor y el ProfileLoader sigue dando los límites; b) como a) y además doctor avisa si el perfil pide más memoria de la que tiene la máquina; c) esperar a H6 y cerrar 0.8 sin R13.8?
- Recommendation: a: cumple la Petición (un commit en main que lee el contrato, con test sobre un ejemplo) sin inventar límites que gmod no da; un schema distinto de gmod.machine/0 se rechaza diciendo cuál llegó
- Answer: a
- Answered: 2026-12-21

## Q-124
- Refs: R13.8
- Status: answered
- Asked: 2026-12-21
- Question: R13.8: gmod no está instalado en el PATH. ¿a) gvrun llama a la CLI `gmod detect --json` y, si no está, doctor lo dice y sigue; b) vendorizar gmod v0.7.2 en este repo con gmod.export --with-code (funciona sin instalar nada, pero hay que actualizar la copia)?
- Recommendation: a: catalog/README.md de gmod dice que gvrun lee el hardware con la CLI, y no añade código ajeno al repo
- Answer: a
- Answered: 2026-12-21

## Q-125
- Refs: R13.8
- Status: answered
- Asked: 2026-12-21
- Question: Retro R13.8, P1: ¿añado a REVIEW.md que un doble puesto para toda la suite en tests/isolate.py lleva en tests/test_isolation.py un caso que falla si se quita?
- Recommendation: sí
- Answer: sí
- Answered: 2026-12-21

## Q-126
- Refs: R13.8
- Status: answered
- Asked: 2026-12-21
- Question: Retro R13.8, S1: ¿creo la tarea R13.9 (siguiente versión) para las dos leves de gvrun/registry.py (alta escrita antes del try; port= acepta cualquier valor)?
- Recommendation: sí
- Answer: sí
- Answered: 2026-12-21

## Q-127
- Refs: R15.1
- Status: answered
- Asked: 2026-12-22
- Question: Retro R15.1, P1: añadir en R15.2 un tests/coverage.sh que guarde la salida entera y falle por debajo del 90 % de líneas (a: sí; b: no)
- Recommendation: a
- Answer: a
- Answered: 2026-12-22

## Q-128
- Refs: P-rw3xen
- Status: answered
- Asked: 2026-12-22
- Question: Petición P-rw3xen de galivelop-social-manage: montar la skill gw-media-video 0.3.1 y generar docs/marca.md (a: aceptar y hacerla tras R15.2; b: aceptar y hacerla antes de R15.2; c: rechazar)
- Recommendation: a
- Answer: a
- Answered: 2026-12-22

## Q-129
- Refs: R12.4
- Status: answered
- Asked: 2026-12-23
- Question: Plazas de CPU de gvrun en la Deck (~/.local/state/galivelop/resources.json, hoy sin archivo: 1). a) 2 plazas; b) dejar 1
- Recommendation: a: 2 plazas; la máquina tiene 8 hilos y con 1 los checks de todos los proyectos van en fila
- Answer: a
- Answered: 2026-12-23

## Q-130
- Refs: R15.2
- Status: answered
- Asked: 2026-12-23
- Question: Retro de R15.2, P1: R15.3 barre los cuatro leves de gvrun/hold.py (mensaje de gpu.lock, tests de avisos, clave duplicada, señal con la orden ya muerta). a) esos cuatro; b) otros, dime cuáles
- Recommendation: a: son los cuatro leves de hold.py, el módulo con más
- Answer: a
- Answered: 2026-12-23

## Q-131
- Refs: R15.2
- Status: answered
- Asked: 2026-12-23
- Question: Retro de R15.2, P2: apuntar en .claude/gw/gw-opt-tokens.md la referencia medida y que instalar o avisar en varios repos se reparte a un Explore. a) sí; b) no
- Recommendation: a: solo documentación, sin riesgo
- Answer: a
- Answered: 2026-12-23

## Q-132
- Refs: R15.2
- Status: answered
- Asked: 2026-12-23
- Question: Retro de R15.2, W1 y W2: enviar al flujo con gvsd el id de tarea desde el asunto del commit (metrics.py) y la elección de sesión con --since (measure.py). a) enviar los dos; b) no enviar
- Recommendation: a: los dos fallos son del flujo y falsean las medidas
- Answer: a
- Answered: 2026-12-23

## Q-133
- Refs: P-rw3xen
- Status: answered
- Asked: 2026-12-23
- Question: Motivo de los vídeos de Galivelop Runtime (lo que se mueve en todos). a) la fila de boyas: esperan en fila, la que está en marcha se pone ámbar, sale y la fila avanza; b) la llave que pasa de mano en mano: solo trabaja quien la tiene; c) la esclusa: la compuerta deja pasar a uno y se cierra
- Recommendation: a: es la portada del proyecto en marcha y puede llevar una cifra real (cuántos esperan, cuánto tardó cada uno)
- Answer: a
- Answered: 2026-12-23

## Q-134
- Refs: P-91a8zn
- Status: answered
- Asked: 2026-12-23
- Question: Petición P-91a8zn de galivelop-image-generator: gvrun y las copias viejas de grun se rechazan resources.json. Piden que gvrun acepte los dos nombres de formato (gvrun.resources/0 y grun.resources/0), una versión etiquetada con el cambio de nombre y corregir la regla 6 del aviso. a) aceptarla y hacerla ya, antes de R15.3; b) aceptarla y hacerla después; c) rechazarla
- Recommendation: a: gvig no genera con el archivo puesto; el cambio es pequeño y devuelve las 2 plazas de CPU
- Answer: a
- Answered: 2026-12-23

## Q-135
- Refs: R15.4
- Status: answered
- Asked: 2026-12-23
- Question: Retro de R15.4, P1: regla en REVIEW.md para no cambiar un formato compartido por varios proyectos sin leerlo con las copias vendorizadas que existan. a) aplicarla; b) no
- Recommendation: a: habría evitado P-91a8zn y no cuesta nada
- Answer: a
- Answered: 2026-12-23

## Q-136
- Refs: R15.4
- Status: answered
- Asked: 2026-12-23
- Question: Retro de R15.4, P2: regla en AGENTS.md: tras tocar gvrun/, schemas/ o tests/, correr también tests.test_old_name y guardar la salida entera. a) aplicarla; b) no
- Recommendation: a: evita repetir el push rechazado y el fallo sin nombre
- Answer: a
- Answered: 2026-12-23

## Q-137
- Refs: R15.4
- Status: answered
- Asked: 2026-12-23
- Question: Retro de R15.4, P3: apuntar la medida de gasto de esta rama en .claude/gw/gw-opt-tokens.md. a) aplicarla; b) no
- Recommendation: a: solo documentación
- Answer: a
- Answered: 2026-12-23

## Q-138
- Refs: R15.4
- Status: answered
- Asked: 2026-12-23
- Question: Cuándo poner la etiqueta v0.11.0 que pide gvig para su 0.15.1. a) al cerrar la 0.11 en main, después de R15.3; b) antes: cerrar la 0.11 ya, sin R15.3, que pasaría a la 0.12
- Recommendation: a: R15.3 es corta y la etiqueta sale de main ya comprobado; gvig tiene mientras tanto el archivo con el nombre antiguo, que ya le vale
- Answer: a
- Answered: 2026-12-23
