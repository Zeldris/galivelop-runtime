# Retro 2026-12-08 — Segunda revisión de Peticiones de gvsd (`claude/peticiones-gvsd-2`)

**Estado:** aprobada por la persona el 2026-12-08 (R1, R2, R3). R1 y R2 aplicadas en `.claude/gw/gw-opt-tokens.md`,
`.claude/gw/retro.md` y `docs/design/inventario-ejecucion.md`; R3 enviada al flujo con gvsd (P-qga42k).

## Medida (gw-opt-tokens)

- Sesión principal: 42 llamadas, contexto medio 78 100, 3,28 M de entrada (97 % de caché), sin compactaciones; arranque
  fijo ~19 600 por llamada (25 %). Un subagente `Explore` en `sonnet`: 7 llamadas, 0,23 M. Total: 49 llamadas, 3,51 M
  (la primera revisión, esta mañana: 67 llamadas, 4,38 M).
- Lo caro: ~5 llamadas para conocer la CLI de gvsd (`--version` y `status`, que no existen, `-h`, `list -h`,
  `repo -h`), y `gvsd list` sin filtro, que lista los mensajes de todos los repos (2 264 tokens, 88 k arrastrados).
  `gvsd list --from runtime` da solo los nuestros.
- `review-scope.py --trivial` sin `--base` compara con `origin/main` y dio «not trivial: 6 code files». Contra
  `origin/release/0.7`, que es el destino del PR, el diff son 4 documentos. Leído al pie de la letra, habría lanzado un
  revisor sobre código ya revisado en otros PR.
- Calidad: el diff es solo de documentos, el check del `pre-push` y el CI de `cde53ea` están en verde y la revisión en
  sesión no encontró nada.

## Lo que encontró la revisión

`.claude/gw/retro.md` dice que «qué nos falta» se responde con `gvsd list` y la bitácora, sin recorrer los repos. Eso da
el estado de lo enviado, pero no lo que nunca se envió. Las 3 Peticiones nuevas salieron de dos sitios que la primera
revisión no miró:
- los repos dados de alta en gvsd sin ningún mensaje nuestro (`gvsd repo list` frente a `gvsd list --from runtime`);
- lo que este repo da por sabido de otros repos y ha caducado: «gmod está vacío» (`estado-actual.md:99`,
  `ddd.md:28`), cuando gmod ya está en 0.3.2, y la lista «Sin revisar a fondo» del inventario.

## Propuestas

### R1 (proyecto) — órdenes de gvsd a mano

**Qué:** en `.claude/gw/gw-opt-tokens.md`, una línea con las órdenes de gvsd que se usan aquí: `gvsd inbox` (lo
que nos llega), `gvsd list --from runtime` (lo nuestro; sin filtro salen todos los repos), `gvsd show <id>` y
`gvsd repo list`; `status` no existe. En `.claude/gw/retro.md`, cambiar `gvsd list` por `gvsd list --from runtime`.
**Ahorro:** ~5 llamadas de ~78 k de contexto y ~88 k arrastrados en cada sesión que consulta gvsd.
**Riesgo:** ninguno.

### R2 (proyecto) — qué mirar cuando la persona pide buscar lo que falta

**Qué:** en `.claude/gw/retro.md`, completar la última regla: el estado se ve con `gvsd list --from runtime`, pero
si la persona pide **buscar lo que falta**, un subagente de lectura mira (a) los repos de `gvsd repo list` sin
mensajes nuestros y (b) lo que nuestros documentos dicen de otros repos con fecha antigua (`docs/design/`,
«Sin revisar a fondo» del inventario). Y en `docs/design/inventario-ejecucion.md`, quitar de «Sin revisar a fondo» la
numeración de client-center y el candado de gvoice, que ya están comprobados (A-ha6cm0, P-pr8qdt).
**Ahorro:** evita la siguiente revisión completa de 12 repos (~1,4 M esta mañana). La de hoy costó 0,23 M.
**Riesgo:** bajo: un repo con mensajes también puede tener huecos nuevos. Lo compensa la regla de enviar las
tareas externas al cerrar cada versión.

### R3 (flujo) — `review-scope.py` compara con la rama de destino del PR

**Qué:** con ramas de versión (`release/<v>`), `review-scope.py` toma por defecto `origin/<protectedBranch>`. Que tome
la rama de destino del PR (la de versión de la que sale la rama de trabajo, o una clave `reviewBase` en
`.claude/gw.json`), o que la fase 1 de `AGENTS.md` diga `--base origin/release/<v>`.
**Ahorro:** una llamada y, sobre todo, un revisor lanzado por error sobre código ya revisado (~0,2-0,5 M).
**Riesgo:** ninguno, porque el PR fusiona justo ese diff. La revisión completa contra `main` sigue haciéndose en el
PR `release/<v>` → `main`.

## For Galivelop-workflow

- R3: `review-scope.py` (y `--trivial`) con la rama de versión como base por defecto cuando se trabaja con
  `release/<v>`. Enviada: P-qga42k.
