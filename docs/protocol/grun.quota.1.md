# Protocolo `grun.quota/1`

Las cuotas de las APIs de los proveedores: cuánto puede gastar todavía una clave en una ventana de tiempo, compartido
por todas las aplicaciones de la máquina. Con varios procesos pidiendo a la vez, lo concedido dentro de cualquier
ventana de un límite nunca pasa de su `max` (invariante 19). Este documento es para un cliente que **no es Python** y
se basa solo en lo que hacen `grun/quota.py` y `grun/quota_cli.py`. Esquemas:
[`schemas/grun.quotas.0.json`](../../schemas/grun.quotas.0.json) (límites) y
[`schemas/grun.quota.1.json`](../../schemas/grun.quota.1.json) (estado). Decisiones: DDD D-25; ficha
[`docs/tasks/R13.1.md`](../tasks/R13.1.md). `<estado>` es el de [`grun.lock.1.md`](grun.lock.1.md)
(`$GALIVELOP_STATE_HOME`, etc.).

**El contrato es la orden `grun quota`**, no los archivos: un cliente llama a `grun quota take` antes de cada llamada
al proveedor y a `grun quota block` cuando el proveedor contesta 429. El archivo de estado **solo se lee** (para
mostrarlo); escribirlo desde fuera rompe la invariante 19.

## Nombres y límites

- Nombre de cuota: `^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$`: el proveedor (`groq`), `proveedor.modelo` donde el proveedor
  limita por modelo, o uno por clave (`groq-tarkor`). Otro es `quota.bad_name`.
- Los límites salen de la tabla de serie de `grun` y de `<estado>/quotas.json` (`grun.quotas/0`), que escribe la
  persona y `grun` nunca. Una entrada del archivo sustituye entera la de la tabla con ese nombre.

```json
{"schema": "grun.quotas/0", "quotas": {"groq": {"limits": [
  {"unit": "requests", "window": 60, "max": 30, "reset": null, "checked": "2026-12-20", "source": "consola de Groq"},
  {"unit": "tokens", "window": 86400, "max": 500000, "reset": {"at": "00:00", "tz": "UTC"}, "checked": "2026-12-20", "source": "consola de Groq"}]}}}
```

- `unit`: `requests` (cada `take` cobra 1) o `tokens` (`--tokens N`). `window`: segundos, de 1 a 604800.
  `max`: entero ≥ 1. `checked` (`AAAA-MM-DD`) y `source`: obligatorios; un límite comprobado hace más de 90 días
  sale como `stale` y `grun doctor` avisa.
- Sin `reset`, la ventana es **deslizante** (lo gastado en los últimos `window` segundos). Con `reset`, **fija**: 86400 s
  que vuelven a cero a la hora `at` de la zona IANA `tz`.
- Un archivo con algo no válido (no regular, más de 64 KiB, no UTF-8 o JSON, claves repetidas, demasiado profundo,
  tipos o rangos) es `quota.bad_limits` (campo `field`) y **no se concede ninguna cuota**. Los campos desconocidos se
  ignoran.

## `grun quota take <nombre> [--tokens N] [--wait S] [--app A] [--json]`

Gasta 1 `requests` y N `tokens` en todos los límites de la cuota a la vez, o en ninguno. No retiene nada: lo
concedido cuenta aunque la llamada al proveedor falle (no hay devolución).

| Código | Significado |
|---|---|
| `0` | Concedida. |
| `75` | Agotada (`reason: "limit"`) o bloqueada (`reason: "block"`); `retry_after` dice en cuántos segundos cabe. |
| `125` | Cualquier otro fallo de `grun`: uso (`quota.usage`), `quota.unknown`, `quota.bad_name`, `quota.bad_limits`, `quota.too_big` (el coste nunca cabe), `quota.unavailable`. |
| `128+N` (el proceso muere por la señal N) | La señal N (SIGINT, SIGTERM, SIGHUP) canceló `--wait` (`quota.cancelled`): se escribe el resultado y el proceso muere por esa señal, para que un bucle de shell se corte; el código de salida visto es 128+N. |

Con `--json`, la salida estándar lleva **un solo objeto** en todos los casos:

```json
{"granted": true, "name": "groq", "spent": {"requests": 1, "tokens": 900}, "retry_after": null, "reason": null}
{"granted": false, "name": "groq", "error": {"code": "quota.exhausted", "message": "…", "params": {…}}, "retry_after": 12, "reason": "limit"}
{"granted": false, "name": "groq", "error": {"code": "quota.unknown", "message": "…", "params": {…}}, "retry_after": null, "reason": null}
```

Sin `--json`, los fallos van a la salida de error. Con `--wait S`, si `retry_after` cabe en lo que queda de S,
`grun` espera (dejando `<estado>/waiting/<pid>-quota:<nombre>.json`, `grun.wait/0` con `resource: "quota:<nombre>"`)
y vuelve a probar; si no cabe, falla ya sin dormir. Un cliente trata el `125` como `grun` sin instalar (avisa y
sigue) y solo el `75` como «pasa al siguiente proveedor».

## `grun quota block <nombre> --for S [--json]`

La cuota se ve agotada para todos hasta `ahora + S` (S entero de 1 a 86400); solo alarga un bloqueo vigente, nunca lo
acorta. `0` con `{"name", "blocked_until"}` (segundos desde 1970, UTC); `125` con `{"error": {…}}`.

## `grun quota status [<nombre>] [--json]`

Lectura pura: no crea nada. `0` con `{"quotas": {<nombre>: {"limits": [{"unit", "window", "max", "reset",
"checked", "source", "used", "stale"}], "blocked_until", "spent", "state_reset"}}, "warnings": [{"code",
"params"}]}`; `125` con `{"error": {…}}`. `grun status --json` lleva lo mismo en `quotas` (más las esperas de cada
cuota) y `grun doctor` da `doctor.bad_quotas` (problema) y `doctor.quota_stale` (aviso).

## Archivos

- `<estado>/quota/<nombre>.lock`: el `flock` de la cuota. Nunca se borra ni se sustituye (invariante 5).
- `<estado>/quota/<nombre>.json` (`grun.quota/1`): cubos por límite, contador de las ventanas fijas, `blocked_until`
  y totales. Lo escribe solo `grun`, con reemplazo atómico bajo el candado. **Un estado ilegible o corrupto se
  reescribe desde cero** en el siguiente `take` o `block`, y `grun status` avisa con `status.quota_state_reset`: su
  gasto anterior no cuenta (el 429 compartido con `block` cubre el hueco).

Probado solo en Linux (SteamOS).
