<!-- galivelop-workflow v0.10.0 -->
# gw-orchestrate-dealer — notas del proyecto

- La revisión de bloque de un barrido de leves se lanza con `model: sonnet`; con `opus` si el diff toca ganchos,
  guardas, seguridad, o candados y concurrencia entre procesos. El subagente que `/code-review` lanza dentro hereda el
  modelo del revisor, así que se paga dos veces (retro de R7.2, P1).
