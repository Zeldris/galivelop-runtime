# Protocolo `gvrun.run/1`

El resumen de una ejecución terminada: una línea que el worker de `gvrun` añade al registro (JSONL) de la aplicación al
cerrar cada entrada. Es para quien lee medidas deterministas (GVE) y se basa solo en lo que hace `gvrun/worker.py`.
Esquema: [`schemas/gvrun.run.1.json`](../../schemas/gvrun.run.1.json). Decisión: DDD D-13 (`/1` en R6).

## Dónde está

En el `log_path` que la aplicación da al `Worker`; sin `log_path` no se escribe nada. Cada línea es un objeto JSON,
ordenado por claves, con una línea por registro (`log.append`, bajo el candado del archivo). El mismo archivo lleva
también eventos (`EntryClaimed`, `LockAcquired`…), que tienen `event` y **no** `schema`. Un lector:

- separa por `\n` (no por `splitlines()`: U+2028 es legal dentro de un texto JSON),
- se queda con las líneas cuyo `schema` es `gvrun.run/1` y salta el resto, incluidas las que no son JSON (un corte a
  medias de escritura estropea solo su línea),
- ignora los campos que no conoce.

## Campos

| Campo | Tipo | Significado |
|---|---|---|
| `schema` | `"gvrun.run/1"` | Versión. |
| `app` | texto | La aplicación del worker. |
| `entry` | texto o entero | El id de la entrada. |
| `state` | `done`, `failed` o `cancelled` | Cómo acabó. |
| `errorCode` | texto o `null` | El código de error (`engine.timeout`, `worker.unexpected`…); `null` si no hubo. |
| `lockWaitMs` | entero ≥ 0 | Espera del candado de máquina. |
| `memoryWaitMs` | entero ≥ 0 | Espera de memoria libre tras tomar el candado (0 si no esperó). |
| `runMs` | entero ≥ 0 | Desde que el worker toma la entrada hasta cerrarla (incluye las esperas). |

Cada entrada que el worker cierra deja una línea, también la cancelada o la fallida, **salvo que la escritura del
registro falle** (es best effort: se avisa por stderr) o que el worker muera entre cerrar la entrada y escribirla. Un
lector no debe suponer una línea por entrada. `lockWaitMs` y `memoryWaitMs` valen 0 si la entrada no llegó a esa etapa
**o si la espera se interrumpió** (cancelada o fallida mientras esperaba): ese tiempo solo lo recoge `runMs`. Una entrada que un worker muerto dejó huérfana y que la recuperación cierra no lleva esta línea
(solo el evento `OrphanRecovered`).

## De `/0` a `/1`

Solo cambia el valor de `schema`; los campos no cambian. Un lector que exigía `gvrun.run/0` debe aceptar `gvrun.run/1`
(y puede aceptar los dos mientras queden registros antiguos).

## Lo que no es

No es una traza por pasos: `gvrun.trace/0` no se hace (DDD D-16). Los tiempos de carga, prefill o decode del motor
son de la aplicación, no de `gvrun`.
