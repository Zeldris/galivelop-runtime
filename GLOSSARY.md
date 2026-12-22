<!-- galivelop-workflow v0.11.0 -->
# Glosario

Vocabulario de galivelop-runtime. Primero van los términos del flujo; el proyecto añade debajo los de su dominio y los
mantiene al día (skill `domain-modeling`). El flujo nunca sobrescribe este archivo una vez creado.

## Términos del flujo

- **Bitácora**: `docs/handoff.md`, el estado del trabajo para la siguiente sesión: rama, tarea en curso, siguiente paso,
  check.
- **Relevo**: una sesión que se acaba y otra que sigue desde la bitácora, sin preguntar por dónde iba.
- **Punto estable**: un estado con el check en verde, con commit y subido.
- **Check**: las órdenes del proyecto que tienen que pasar en cada commit que se sube: `python3 -m unittest discover -s tests`, `python3 .claude/gw/scripts/tests-after-main.py`.
- **Commit `WIP:`**: un commit subido con algo a medias o en rojo; la bitácora dice qué falla y por qué.
- **Rama protegida**: `main`, lo publicado; solo recibe trabajo revisado, con confirmación
  de la persona.
- **Marca de revisión**: `docs/records/reviewed.txt`, el archivo versionado con el sha del último commit revisado; los ganchos
  aceptan código hasta él.
- **Contenido frente a código**: el contenido (lo que casa con `content` de `.claude/gw.json`) no necesita revisión
  de código; todo lo demás es código.
- **Encargo a un subagente**: lo que recibe un subagente: objetivo, rutas, restricciones, el check que debe pasar y
  qué tiene que devolver.
- **Retro**: la retrospectiva de la sesión antes de ir a la rama protegida; sus propuestas se presentan a la persona y
  lo que confirme se aplica en la rama.
- **Propuesta (`.gw-new`)**: un archivo del flujo que la actualización no pudo aplicar sin perder cambios locales;
  se fusiona a mano y luego se borra.

## Términos del proyecto

<!-- **Término**: definición, y dónde vive en el código. -->

Los términos de la cola, el worker y el candado (pedido, intento, entrada, titular…) están en el
[DDD, §2](docs/design/ddd.md). Estos son los de la ampliación a toda la máquina (DDD §9, borrador 3) y las cuotas
([`gvrun.quota/1`](docs/protocol/gvrun.quota.1.md)).

- **Recurso** (`Resource`): algo de la máquina que no admite a todos a la vez: `gpu`, `cpu` o una cuota. Tiene
  nombre y capacidad. Código: `gvrun/slots.py`.
- **Plaza** (`Slot`): uno de los N archivos de candado de un recurso (`<state>/slots/<recurso>/<i>.lock`); la de
  `gpu` es `gpu.lock`. No se dice «turno de GPU»: el turno de Ollama es tomar la plaza de `gpu`. Código:
  `gvrun/slots.py`, `schemas/gvrun.slot.1.json`.
- **Capacidad**: cuántas plazas tiene un recurso en esta máquina (`<state>/resources.json`). Código: `slots.capacities`,
  `schemas/gvrun.resources.0.json`.
- **Cuota** (`Quota`): un recurso que se mide en gasto por ventana de tiempo de un proveedor de API, no en plazas.
  Se gasta al instante (`take`) y no se retiene ni se devuelve. Nombre: el proveedor, `proveedor.modelo` o uno por
  clave. Código: `gvrun/quota.py`, `gvrun quota`, `schemas/gvrun.quota.1.json`.
- **Límite** (`Limit`): cuánto admite una cuota en una ventana: unidad (`requests` o `tokens`), `window`, `max`,
  `checked` y `source`. Sale de la tabla de serie o de `<state>/quotas.json`. Código: `quota.limits`,
  `schemas/gvrun.quotas.0.json`.
- **Límite caducado** (`stale`): uno con `checked` de hace más de 90 días; `gvrun doctor` avisa sin cambiar su código.
- **Ventana deslizante**: lo gastado en los últimos `window` segundos, en cubos de 1 s o de 60 s; la de serie.
- **Ventana fija**: 86400 s que vuelven a cero a una hora de una zona (`reset`), solo cuando el proveedor lo documenta.
- **Bloqueo** (`block`): la cuota se ve agotada para todos durante unos segundos; lo pide quien recibe un 429.
  Solo alarga. Código: `quota.block`, `gvrun quota block`.
- **Agotada**: un `take` que no cabe en algún límite o choca con un bloqueo: `quota.exhausted`, código 75, con
  `retry_after`.
- **Registro** (`Registry`): las aplicaciones registradas (`<state>/apps/`) y las esperas (`<state>/waiting/`).
  Solo informa; nunca decide quién toma una plaza. Código: `gvrun/registry.py`.
- **Espera** (`Waiter`): un proceso que pide una plaza (o una cuota, `quota:<nombre>`) y aún no la tiene. Código: `registry.write_wait`,
  `gvrun.wait/0`.
- **Tarea externa**: lo que otro repo tiene que hacer para entrar en la coordinación; se apunta en el roadmap y no
  se hace desde aquí. No se llama «pedido»: pedido es el `Order` de una aplicación.
