<!-- galivelop-workflow v0.10.0 -->
# gw-orchestrate-dealer — notas del proyecto

- La revisión de un barrido de leves, de bloque o la fase 1 antes de `main`, se lanza con `model: sonnet`; con `opus` si el diff toca ganchos,
  guardas, seguridad, o candados y concurrencia entre procesos. El subagente que `/code-review` lanza dentro hereda el
  modelo del revisor, así que se paga dos veces (retro de R7.2, P1, y de R8.1, P1). Manda sobre la fila «Review before the protected branch» de `gw-selector`.
- En un barrido, la sesión principal lee solo las entradas de `pending.md` y el encargo apunta a archivo y función:
  el código lo lee el worker. La principal lee la función cuando el arreglo exige decidir (retro de R8.2, P1).
- El cierre de un bloque cuyos tramos ya se revisaron todos con `opus` se revisa con `model: sonnet`; si el cierre
  trae código sin revisar, `opus` (retro de R12.4, T1; Q-78).
- Un lector de archivos que escriben otros procesos (registro, candados, esperas) va a un worker `opus` (fila de
  `selector.cases`), y su encargo pide **registros hostiles** con su test cada uno: archivo regular, tope de tamaño,
  apertura sin bloquear (un FIFO), tipos y rangos validados (pid, puerto, listas), y lo que no vale cuenta como
  registro corrupto, sin excepción (retro de R12.3, R1: el tramo B, `sonnet`, salió con 5 hallazgos de esta clase).
- Una tarea en tramos: tras revisar y subir cada tramo, con la ficha y la bitácora al día, se pide `/clear` antes del
  siguiente (retro de R12.3, T1).
- Con menos de ~200 líneas de código cambiadas, el encargo del revisor dice «revisa tú el diff, sin lanzar
  `/code-review` ni otro subagente» (retro de R13.3, P1: el anidado costó 0,70 M y no encontró nada nuevo). Se vuelve
  atrás si una revisión posterior encuentra algo que se le pasó.
- El worker de un barrido de leves es `sonnet medium`; `opus` solo si el barrido cambia cómo se leen registros, candados
  o esperas. La revisión de un barrido hecho con `sonnet` va en `opus` (retro de R13.4, P1; Q-116). Se vuelve atrás si
  uno sale con algo grave o medio.
- Aquí los subagentes corren en segundo plano: el que escribe va **siempre** en un worktree (`isolation: "worktree"`),
  aunque sea uno solo (retro de R13.6, P1).
- La sesión principal mira y corrige el worktree de un worker con `git -C <ruta>` y rutas absolutas, sin `cd` dentro:
  la fusión se hace desde el checkout principal (retro de R13.7, P1; Q-121).
- El encargo de un barrido pide que cada test nuevo diga en su docstring si prueba el arreglo o un invariante que ya se cumplía; este último pasa también sin el arreglo y `red-without-fix.sh` no lo cuenta como fallo (retro de R13.9, P1).
