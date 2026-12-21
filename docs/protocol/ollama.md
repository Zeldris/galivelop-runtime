# Política de Ollama

Cómo se usa Ollama en una máquina con Galivelop, para quien lo llame desde cualquier repo (WMF, GVE, gimg, gvoice,
un script). Se basa solo en las decisiones del [DDD](../design/ddd.md) (D-7, D-15, D-23, D-24), en Q-41 y Q-80
([preguntas](../questions.md)) y en el código de `gvrun` (`gvrun/ollama.py`, `gvrun/status.py`, `gvrun/doctor.py`,
`gvrun/hold.py`).

## Las reglas

1. **Una sola instancia, en `127.0.0.1:11434`** (D-24). La instala y la arranca la unidad
   `galivelop-ollama.service` de gdev, la única de la máquina (Q-41). Quien la usa **no arranca otra**: el instalador
   de WMF usa ese Ollama cuando ya existe y `scripts/abrir-opencode.sh` no arranca uno propio.
2. **`keep_alive` en cada petición** (D-24). Cada llamada dice cuánto tiempo se queda el modelo en memoria. Nunca
   `-1` (para siempre), ni en una petición ni para todo el servidor con `OLLAMA_KEEP_ALIVE=-1`: un modelo que no se
   va nunca deja la memoria ocupada para la imagen o la voz.
3. **Para llamar a Ollama se toma `gpu`.** El turno de Ollama es tomar la plaza de `gpu`: con
   [`gvrun.lock/1`](gvrun.lock.1.md) (un `flock(2)` sobre `gpu.lock`, también con `flock(1)`) o con
   `gvrun hold gpu -- <orden>`. Se toma antes de la llamada y se suelta al acabarla.
4. **Quien toma `gpu` sin ser Ollama desaloja antes** (D-7): pide a Ollama que descargue sus modelos
   (`keep_alive: 0`) después de tomar `gpu` y antes de empezar su trabajo. Lo hacen solos el worker de `gvrun`
   (con `engine.ollama`, por defecto `unload`) y `gvrun hold gpu --evict-ollama -- <orden>`.

## Qué avisa `gvrun`

- **`gvrun status`** (`gvrun.status/0`) muestra a qué dirección pregunta, si responde y qué modelos tiene cargados.
  Si Ollama responde, tiene modelos cargados y `gpu` está libre, avisa con `status.ollama_without_gpu` (parámetro
  `models`, los nombres separados por «, »): alguien los cargó sin tomar `gpu`, o los dejó cargados con un
  `keep_alive` largo. **También salta tras una llamada correcta:** las reglas 2 y 3 permiten un `keep_alive` mayor
  que 0 y soltar `gpu` al acabar, así que el modelo sigue cargado con `gpu` libre hasta que vence su `keep_alive`. El
  aviso es una pista para mirar, no la prueba de que alguien se saltó las reglas.
- **`gvrun doctor`** da el mismo aviso, `doctor.ollama_without_gpu`, en la lista `warnings`, aparte de `problems`, y
  añade al informe el campo `ollama` con la misma forma que en `gvrun status`. El aviso **no cambia el código de
  salida** (Q-80): WMF deja el narrador cargado entre turnos a propósito.

Cuándo no avisan:

- `gpu` ocupada, o sin poder saber si lo está: no hay aviso.
- `gpu` se vuelve a mirar después de preguntar a Ollama; si alguien la tomó entre las dos lecturas, no hay aviso, y
  el informe enseña `gpu` ocupada (la segunda lectura).
- Ollama apagado, que no contesta (2 s de plazo para conectar y para cada lectura), que redirige a otra dirección, que da un error HTTP, o una dirección que no
  es local: no hay aviso; el informe dice que no responde. Una respuesta de más de 1 MiB, que no es JSON o con otra
  forma: responde, sin modelos cargados, y no hay aviso.

Ambos son solo lectura (D-15): una única `GET /api/ps`, sin seguir redirecciones ni pasar por un proxy, y solo a
`localhost`, `127.0.0.1` o `::1` (invariante 11). La dirección es `GVRUN_OLLAMA_URL` o, si no está puesta,
`http://localhost:11434`. Una dirección con `usuario@` o `usuario:clave@` no se acepta (`engine.ollama_url`, antes de
resolver ningún nombre): no se le pregunta nada. Ni ese error ni el informe (texto y JSON) llevan las credenciales:
todo lo que va antes del último `@`, tras el `esquema://`, se muestra como `***@`. Un modelo cuenta como cargado si `/api/ps` lo da con `size` mayor que 0. Los nombres de
los modelos los escribe otro proceso: en texto salen con los caracteres de control escapados; en JSON, tal cual.

## Qué no impide

`gvrun` coordina a quien pasa por él; no vigila a Ollama.

- Nada impide llamar a Ollama sin tomar `gpu`, ni arrancar otra instancia, ni poner `keep_alive: -1`. `gvrun` solo lo
  ve después, con el aviso de arriba, y solo si cuando mira hay modelos cargados y `gpu` libre.
- El aviso no detecta un `keep_alive` de `-1`: ve que hay modelos cargados, no por qué.
- Otro Ollama en otro puerto, o la misma instancia por otra dirección que no sea `GVRUN_OLLAMA_URL`, no lo ve.

## Datos de Ollama en los que se apoya

Lo que sigue sale del código de `gvrun/ollama.py`, adaptado del de gimg (`gimg/engine_sdcpp.py`), y no de una
comprobación con fecha contra la documentación de la API de Ollama
(<https://github.com/ollama/ollama/blob/main/docs/api.md>), que no se ha hecho (ni en R12.5 ni en R13.4):

- `GET /api/ps` lista los modelos en memoria con su `name` (o `model`) y su `size`. Es lo único que se comprueba
  contra un Ollama real: `tests/test_ollama_smoke.py` mira esa forma cuando hay un Ollama en
  `http://localhost:11434` y, si no lo hay, se omite y lo dice (R13.4).
- Una petición a `/api/generate` o `/api/embed` con `keep_alive: 0` descarga el modelo; `keep_alive: -1` lo deja
  cargado sin límite.
- `OLLAMA_KEEP_ALIVE` (regla 2) es la variable del servidor que fija el `keep_alive` de las peticiones que no lo
  dicen.
