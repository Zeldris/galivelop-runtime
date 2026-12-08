# Retro: lo propio de galivelop-runtime

- **Propuestas al flujo:** al aprobar una retro, cada propuesta de `## For Galivelop-workflow` sale con
  `gvsd send gw --type otro` (skill `gvsd-send`), y el id (`P-…`) se escribe junto a la propuesta en la retro.
- **Tareas externas:** al cerrar una versión, cada tarea externa del roadmap («Tareas externas») sale como Petición a
  su repo, y el id se escribe en su línea del roadmap. Lo que no tiene repo (p. ej. `Desarrollos/scripts/`) se dice a
  la persona.
- Si gvsd falla por red, la Petición se apunta como pendiente en la bitácora y se envía en la sesión siguiente.
- «Qué nos falta de otros repos» se responde con `gvsd list` y la sección «Peticiones abiertas» de la bitácora, sin
  recorrer los repos.
