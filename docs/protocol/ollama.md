# Política de Ollama

Cómo se usa Ollama en una máquina con Galivelop, para quien lo llame desde cualquier repo (WMF, GVE, gimg, gvoice,
un script). Se basa solo en las decisiones del [DDD](../design/ddd.md) (D-7, D-15, D-23, D-24), en Q-41 y Q-80
([preguntas](../questions.md)) y en el código de `grun` (`grun/ollama.py`, `grun/status.py`, `grun/doctor.py`,
`grun/hold.py`).

## Las reglas

1. **Una sola instancia, en `127.0.0.1:11434`** (D-24). La instala y la arranca la unidad
   `galivelop-ollama.service` de gdev, la única de la máquina (Q-41). Quien la usa **no arranca otra**: el instalador
   de WMF usa ese Ollama cuando ya existe y `scripts/abrir-opencode.sh` no arranca uno propio.
2. **`keep_alive` en cada petición** (D-24). Cada llamada dice cuánto tiempo se queda el modelo en memoria. Nunca
   `-1` (para siempre), ni en una petición ni para todo el servidor con `OLLAMA_KEEP_ALIVE=-1`: un modelo que no se
   va nunca deja la memoria ocupada para la imagen o la voz.
3. **Para llamar a Ollama se toma `gpu`.** El turno de Ollama es tomar la plaza de `gpu`: con
   [`grun.lock/1`](grun.lock.1.md) (un `flock(2)` sobre `gpu.lock`, también con `flock(1)`) o con
   `grun hold gpu -- <orden>`. Se toma antes de la llamada y se suelta al acabarla.
4. **Quien toma `gpu` sin ser Ollama desaloja antes** (D-7): pide a Ollama que descargue sus modelos
   (`keep_alive: 0`) después de tomar `gpu` y antes de empezar su trabajo. Lo hacen solos el worker de `grun`
   (con `engine.ollama`, por defecto `unload`) y `grun hold gpu --evict-ollama -- <orden>`.

## Qué avisa `grun`

- **`grun status`** (`grun.status/0`) muestra a qué dirección pregunta, si responde y qué modelos tiene cargados.
  Si Ollama responde, tiene modelos cargados y `gpu` está libre, avisa con `status.ollama_without_gpu` (parámetro
  `models`, los nombres separados por «, »): alguien los cargó sin tomar `gpu`, o los dejó cargados con un
  `keep_alive` largo.
- **`grun doctor`** da el mismo aviso, `doctor.ollama_without_gpu`, en la lista `warnings`, aparte de `problems`, y
  añade al informe el campo `ollama` con la misma forma que en `grun status`. El aviso **no cambia el código de
  salida** (Q-80): WMF deja el narrador cargado entre turnos a propósito.

Cuándo no avisan:

- `gpu` ocupada, o sin poder saber si lo está: no hay aviso.
- `gpu` se vuelve a mirar después de preguntar a Ollama; si alguien la tomó entre las dos lecturas, no hay aviso, y
  el informe enseña `gpu` ocupada (la segunda lectura).
- Ollama apagado, que no contesta (2 s de plazo para conectar y para cada lectura), que redirige a otra dirección, que da un error HTTP, o una dirección que no
  es local: no hay aviso; el informe dice que no responde. Una respuesta de más de 1 MiB, que no es JSON o con otra
  forma: responde, sin modelos cargados, y no hay aviso.

Ambos son solo lectura (D-15): una única `GET /api/ps`, sin seguir redirecciones ni pasar por un proxy, y solo a
`localhost`, `127.0.0.1` o `::1` (invariante 11). La dirección es `GRUN_OLLAMA_URL` o, si no está puesta,
`http://localhost:11434`. Un modelo cuenta como cargado si `/api/ps` lo da con `size` mayor que 0. Los nombres de
los modelos los escribe otro proceso: en texto salen con los caracteres de control escapados; en JSON, tal cual.

## Qué no impide

`grun` coordina a quien pasa por él; no vigila a Ollama.

- Nada impide llamar a Ollama sin tomar `gpu`, ni arrancar otra instancia, ni poner `keep_alive: -1`. `grun` solo lo
  ve después, con el aviso de arriba, y solo si cuando mira hay modelos cargados y `gpu` libre.
- El aviso no detecta un `keep_alive` de `-1`: ve que hay modelos cargados, no por qué.
- Otro Ollama en otro puerto, o la misma instancia por otra dirección que no sea `GRUN_OLLAMA_URL`, no lo ve.

## Datos de Ollama en los que se apoya

A 2026-12-05, según la documentación de la API de Ollama
(<https://github.com/ollama/ollama/blob/main/docs/api.md>) y el código de `grun/ollama.py`, que se escribió con ella:
`GET /api/ps` lista los modelos en memoria con su `name` (o `model`) y su `size`; una petición a `/api/generate` o
`/api/embed` con `keep_alive: 0` descarga el modelo; `keep_alive: -1` lo deja cargado sin límite. No se ha vuelto a
comprobar contra la documentación en esta tarea (R12.5).
