<!-- galivelop-workflow v0.10.0 -->
# gw-orchestrate-dealer — notas del proyecto

- La revisión de un barrido de leves, de bloque o la fase 1 antes de `main`, se lanza con `model: sonnet`; con `opus` si el diff toca ganchos,
  guardas, seguridad, o candados y concurrencia entre procesos. El subagente que `/code-review` lanza dentro hereda el
  modelo del revisor, así que se paga dos veces (retro de R7.2, P1, y de R8.1, P1). Manda sobre la fila «Review before the protected branch» de `gw-selector`.
- En un barrido, la sesión principal lee solo las entradas de `pending.md` y el encargo apunta a archivo y función:
  el código lo lee el worker. La principal lee la función cuando el arreglo exige decidir (retro de R8.2, P1).
