# Protocolo `gvrun.slot/1`

Las plazas de los recursos de la máquina (`cpu` y los que añada la persona): cada recurso tiene N plazas y, con
capacidad N, nunca hay más de N titulares a la vez (invariante 15). Este documento es para un cliente que **no es
Python** y se basa solo en lo que hace `gvrun/slots.py`. Esquemas: [`schemas/gvrun.slot.1.json`](../../schemas/gvrun.slot.1.json)
(registro del titular) y [`schemas/gvrun.resources.0.json`](../../schemas/gvrun.resources.0.json) (capacidades).
Decisiones: DDD D-19, D-20 y D-21; ficha [`docs/tasks/R12.4.md`](../tasks/R12.4.md).

`gpu` **no cambia**: es una sola plaza, `<estado>/gpu.lock`, con el registro `gvrun.lock/1`
([`gvrun.lock.1.md`](gvrun.lock.1.md)). Lo de abajo vale para el resto de recursos. `<estado>` es el de
`gvrun.lock.1.md` (`$GALIVELOP_STATE_HOME`, etc.).

## Capacidades: `<estado>/resources.json` (`gvrun.resources/0`)

```json
{"schema": "gvrun.resources/0", "capacity": {"cpu": 2, "red": 1}}
```

- De serie, `gpu` 1 y `cpu` 1. El archivo añade recursos o cambia capacidades; un entero de 1 a 64. `gpu` solo admite 1.
- Nombre de recurso: `^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$` (no puede salir de su carpeta ni ser un archivo oculto).
- Lo escribe la persona; `gvrun` nunca. Sin archivo valen las de serie.
- **Un archivo con algo no válido no se aplica a medias**: `gvrun` no toma ningún recurso, tampoco `gpu`, y falla con
  `machine.bad_resources` (campo `field`: `file`, `json`, `schema`, `capacity` o `capacity.<nombre>`). Es no válido:
  no ser un archivo regular (un FIFO, una carpeta), pasar de 64 KiB, no ser UTF-8 ni JSON, un JSON demasiado
  profundo, claves repetidas, `schema` distinto de `gvrun.resources/0` y de `grun.resources/0`, `capacity` que no sea un objeto, un nombre no
  válido o una capacidad que no sea un entero del rango (`true`, `2.0`, `"2"`, `0`, `65`).
- Los campos desconocidos se ignoran.
- **`grun.resources/0` es el nombre antiguo del mismo formato** y se lee igual. Las copias vendorizadas de `grun` solo aceptan
  ese y, con el nuevo, no toman ningún recurso: mientras quede alguna en la máquina, el archivo lleva el antiguo.
- **La capacidad se lee al empezar a pedir.** Si se baja con titulares dentro, los que ya tienen una plaza de número
  igual o mayor que la cifra nueva la conservan hasta soltarla: durante ese rato puede haber más titulares que la
  cifra nueva (Q-75). Subirla vale para el siguiente que pida.

Un cliente que no sea `gvrun` debe leer las capacidades con estas mismas reglas o, mejor, usar `gvrun hold`.

## Archivos de las plazas

`<estado>/slots/<recurso>/<i>.lock`, con `i` de `0` a `N-1` (`N` la capacidad).

- **Nunca se borran ni se sustituyen** (ni `rm`, ni `mv` encima, ni escritura atómica por reemplazo): dos titulares
  tendrían candados sobre dos archivos distintos. Al bajar la capacidad, los de número alto se quedan y no se toman.
- `gvrun` crea la carpeta y los archivos (modo `0600`) al pedir el recurso. Los abre sin bloquear y sin seguir enlaces:
  una plaza que no es un archivo regular (un FIFO, un enlace simbólico, una carpeta) es `slots.unavailable` y no se
  toma nada.

## Tomar una plaza

1. Abrir (creándolos si faltan) los N archivos.
2. Probar cada uno, de `0` a `N-1`, con `flock` `LOCK_EX | LOCK_NB`. El primero que se consiga es la plaza; los demás
   descriptores se cierran (cerrar uno no bloqueado no suelta nada).
3. Si ninguno está libre: esperar sondeando (en `gvrun`, cada 0,05 s), cancelable. Mientras espera, `gvrun` escribe la
   espera `<estado>/waiting/<pid>-<recurso>.json` (`gvrun.wait/0`) y la borra al tomar la plaza, al cancelar o al
   fallar.
4. Con la plaza tomada, escribir (opcional) el registro del titular, en el sitio.
5. Al soltar: vaciar el archivo (truncar a 0) **antes** de cerrar el descriptor.

Con `flock(1)`, un cliente de shell puede probar las plazas una a una con `flock -n -E 75`, pero lo sencillo es
`gvrun hold cpu -- <orden>`, que hace todo lo anterior.

Un `flock` que falla por otra razón que «ocupado» (`ENOLCK`, un sistema de archivos sin bloqueos) es
`slots.lock_failed` en `gvrun`: no se toma nada y no se espera.

## Registro del titular (`gvrun.slot/1`)

Los campos de `gvrun.lock/1` más `resource` y `slot`; un objeto JSON de una línea:

| Campo | Tipo | Significado |
|---|---|---|
| `schema` | `"gvrun.slot/1"` | Versión del registro. |
| `app` | texto o `null` | Aplicación titular. |
| `pid` | entero ≥ 1 | Proceso que la tiene. |
| `entry` | texto, entero o `null` | Entrada de la cola de la aplicación. |
| `since` | texto `AAAA-MM-DDThh:mm:ssZ` | UTC, en segundos, desde que la tomó. |
| `resource` | texto | El recurso (el nombre de la carpeta). |
| `slot` | entero ≥ 0 | El número de la plaza (el del archivo). |

```json
{"schema": "gvrun.slot/1", "app": "galivelop-image", "pid": 4242, "entry": "job-1", "since": "2026-12-05T10:00:00Z", "resource": "cpu", "slot": 1}
```

Es solo información (invariante 17): lo único que decide quién tiene la plaza es el `flock`. Un lector acepta un
archivo vacío o con cualquier otro contenido como «titular sin datos». `gvrun.slots.holder(recurso, i)` da `None` si
la plaza está libre (o no se puede saber) y `{}` si está tomada y el archivo no tiene un registro válido de esa
plaza: no regular, más de 64 KiB, no JSON, otro `schema`, `resource` o `slot` que no son los del archivo, `pid` que no
es un entero de 1 a 2³¹-1, `since` con otra forma, o `app` o `entry` con caracteres de control o sustitutos sueltos.
De un registro válido devuelve solo los campos de la tabla.

## Saber si una plaza está ocupada

Abrir el archivo existente sin crearlo, sin bloquear, y pedir `LOCK_SH | LOCK_NB`: «ocupado» es tomada, si no, libre.
Sin archivo, libre. No regular, imposible de abrir o un `flock` que falla por otra razón: **desconocido**
(`gvrun.slots.busy` da `None`), que no es libre.

Dos límites de esa lectura (R13.4):

- **Solo se miran los recursos conocidos**: los de serie y los de `resources.json`. Un recurso que se quita del archivo
  mientras alguien tiene una de sus plazas no sale en `gvrun status` ni en `gvrun doctor`, ni con aviso, aunque el
  titular la siga teniendo hasta soltarla.
- **La sonda toma `LOCK_SH` un instante.** Quien pruebe esa plaza con `LOCK_EX | LOCK_NB` justo entonces la ve
  ocupada: si era la única libre (con capacidad 1, la plaza), `gvrun hold` empieza a esperar, avisa de la espera y
  escribe su registro de espera aunque no haya nadie dentro, y la toma en el sondeo siguiente (0,05 s). No se pierde
  ni se reparte nada; solo sale un aviso de espera de más. Lo mismo pasa con `gpu.lock` y la sonda de
  [`gvrun.lock/1`](gvrun.lock.1.md).

**Plazas por encima de la capacidad** (Q-77): `gvrun status` y `gvrun doctor` listan, tras las de `0` a `N-1`, las de
número `N` a `63` que sigan ocupadas tras bajar la capacidad, y `gvrun status` avisa con `status.slot_over_capacity`
(en `gvrun doctor` no es un problema: es un estado permitido, Q-75). Lectura pura: se mira cada `<i>.lock` de ese tramo
con `lstat`, sin leer la carpeta; otro nombre (`01.lock`, `x.lock`, un número de 64 o más) no se mira nunca. Una libre
no se lista; un enlace, un FIFO o una carpeta ahí no se abre ni se lista; un archivo regular que no se puede comprobar
sale como desconocido, sin aviso ni problema. No cuentan en «libres de N».

## Varios recursos: orden fijo

Quien pide varios los toma en el orden fijo `gpu`, `cpu` y después los demás por orden alfabético, sea cual sea el
orden en que se piden, y los suelta al revés (D-21). Un recurso repetido se toma una vez. Si dos procesos piden los
mismos recursos, el orden fijo evita que cada uno tenga uno y espere al otro (invariante 16).

En `gvrun.slots.hold`, un hilo que ya tiene un recurso tomado con `slots.hold` y pide otro que va antes en el orden
recibe `machine.bad_order` en vez de arriesgar un interbloqueo; pedir uno que ya tiene no toma nada más (reentrante
por hilo y recurso). Una espera cancelada, un fallo al tomar el segundo o una excepción dentro del bloque sueltan los
ya tomados. **Entre procesos anidados no se puede ver** (`gvrun hold cpu -- gvrun hold gpu` toma `gpu` después de `cpu`):
quien encadena procesos así respeta el orden él mismo, o pide todos los recursos en una sola llamada.

## Invariantes para un cliente que no es Python

1. Toma un `flock` **exclusivo** sobre una de las N plazas mientras usa el recurso, y solo mientras lo usa.
2. Nunca borra, mueve ni sustituye un archivo de plaza.
3. Con varios recursos, los toma en el orden fijo y los suelta al revés.
4. Si espera, la espera se puede cancelar sin dejar nada tomado.
5. El texto de los archivos (plazas, esperas, `apps/`) no decide nada.
6. Un `resources.json` no válido es un error que se avisa, no «valen las de serie».

## Comprobación

`tests/test_slots.py`: invariante 15 (capacidad 2 y tres subprocesos con marcas de tiempo), 16 (dos procesos que piden
`gpu` y `cpu` en órdenes distintos), 17 con `cpu` (registro, esperas y titulares rotos a mitad de una espera), un
test por caso de `resources.json` y de registro del titular hostiles, y el registro real contra su esquema. Probado
solo en Linux (SteamOS).
