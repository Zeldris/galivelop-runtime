# Retro 2026-12-08 — Peticiones de gvsd a otros repos (`claude/peticiones-gvsd`)

**Estado:** aprobada por la persona el 2026-12-08 (P1, P2). P1 aplicada en `.claude/gw/retro.md`; P2 enviada al flujo con gvsd (P-bx0hdb).

## Medida (gw-opt-tokens)

- Sesión principal: 31 llamadas, contexto medio 95 736, 2,97 M de entrada (97 % de caché), sin compactaciones;
  arranque fijo ~19 800 por llamada (21 %). Dos subagentes `Explore` en `sonnet`: 36 llamadas, 1,42 M de entrada.
  Total: 67 llamadas, 4,38 M.
- Lo caro fue reconstruir **qué faltaba en otros repos**. Dos subagentes recorrieron 12 repos y el flujo (1,42 M) y
  la principal leyó `pending.md`, el roadmap y las secciones «For Galivelop-workflow» de 24 retros (~480 k
  arrastrados). Faltaba porque nada de eso se había enviado nunca: las tareas externas de 0.2 a 0.6 y las propuestas
  al flujo desde 2026-11-26 se fueron acumulando en archivos de este repo.
- Sin errores de calidad: el diff es solo de documentos (`review-scope.py --trivial` sale en 0) y el CI de
  `b22421f` está en verde.

## Propuestas

### P1 (proyecto) — enviar al momento, no acumular

**Qué:** crear `.claude/gw/retro.md` (lo lee la skill `retro` de este proyecto) con dos reglas:
1. Al aprobar una retro, sus propuestas «For Galivelop-workflow» salen con `gvsd send gw --type otro`, y el id
   (`P-…`) se escribe junto a la propuesta.
2. Al cerrar una versión con tareas externas («Tareas externas» del roadmap), cada una sale como Petición a su repo,
   y el id se escribe en esa fila del roadmap.

**Ahorro:** la próxima revisión de «qué nos falta» se reduce a `gvsd list`, en lugar de dos subagentes (~1,4 M) y
~5 llamadas de la principal con ~95 k de contexto cada una.
**Coste:** un archivo nuevo de unas 10 líneas, sin coste fijo (no va en `AGENTS.md`).
**Riesgo:** ninguno. Si gvsd falla por red, la Petición queda apuntada en la bitácora como pendiente, como ya dice
la skill `gvsd-send`.

### P2 (flujo) — la skill `retro` envía las propuestas al flujo con gvsd

**Qué:** en la skill `retro` del flujo, con `gvsd.enabled: true`, las propuestas generales aprobadas se envían con
`gvsd send <flujo>` en lugar de quedarse solo bajo `## For Galivelop-workflow` esperando a `gw-harvest`.
Es la versión general de P1.
**Ahorro:** el mismo en todos los repos con gvsd. Además, el flujo ve la propuesta en su Buzón sin pasar por la
cosecha.
**Riesgo:** ninguno. La sección de la retro se mantiene como registro.

## For Galivelop-workflow

- P2: skill `retro`, con `gvsd.enabled`, envía las propuestas generales aprobadas con `gvsd send` y apunta el id. Enviada: P-bx0hdb.
