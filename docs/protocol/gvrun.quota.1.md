# Protocolo `gvrun.quota/1`

Las cuotas de las APIs de los proveedores: cuánto puede gastar todavía una clave en una ventana de tiempo, compartido
por todas las aplicaciones de la máquina. Con varios procesos pidiendo a la vez, lo concedido dentro de cualquier
ventana de un límite nunca pasa de su `max` (invariante 19). Este documento es para un cliente que **no es Python** y
se basa solo en lo que hacen `gvrun/quota.py` y `gvrun/quota_cli.py`. Esquemas:
[`schemas/gvrun.quotas.0.json`](../../schemas/gvrun.quotas.0.json) (límites) y
[`schemas/gvrun.quota.1.json`](../../schemas/gvrun.quota.1.json) (estado). Decisiones: DDD D-25; ficha
[`docs/tasks/R13.1.md`](../tasks/R13.1.md). `<estado>` es el de [`gvrun.lock.1.md`](gvrun.lock.1.md)
(`$GALIVELOP_STATE_HOME`, etc.).

**El contrato es la orden `gvrun quota`**, no los archivos: un cliente llama a `gvrun quota take` antes de cada llamada
al proveedor y a `gvrun quota block` cuando el proveedor contesta 429. El archivo de estado **solo se lee** (para
mostrarlo); escribirlo desde fuera rompe la invariante 19.

## Nombres y límites

- Nombre de cuota: `^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$`: el proveedor (`groq`), `proveedor.modelo` donde el proveedor
  limita por modelo, o uno por clave (`groq-tarkor`). Otro es `quota.bad_name`.
- Los límites salen de la tabla de serie de `gvrun` y de `<estado>/quotas.json` (`gvrun.quotas/0`), que escribe la
  persona y `gvrun` nunca. Una entrada del archivo sustituye entera la de la tabla con ese nombre.

```json
{"schema": "gvrun.quotas/0", "quotas": {"groq": {"limits": [
  {"unit": "requests", "window": 60, "max": 30, "reset": null, "checked": "2026-12-20", "source": "consola de Groq"},
  {"unit": "tokens", "window": 86400, "max": 500000, "reset": {"at": "00:00", "tz": "UTC"}, "checked": "2026-12-20", "source": "consola de Groq"}]}}}
```

- `unit`: `requests` (cada `take` cobra 1) o `tokens` (`--tokens N`). `window`: segundos, de 1 a 604800.
  `max`: entero ≥ 1. `checked` (`AAAA-MM-DD`) y `source`: obligatorios; un límite comprobado hace más de 90 días
  sale como `stale` y `gvrun doctor` avisa.
- Sin `reset`, la ventana es **deslizante** (lo gastado en los últimos `window` segundos). Con `reset`, **fija**: 86400 s
  que vuelven a cero a la hora `at` de la zona IANA `tz`.
- Un archivo con algo no válido (no regular, más de 64 KiB, no UTF-8 o JSON, claves repetidas, demasiado profundo,
  tipos o rangos) es `quota.bad_limits` (campo `field`) y **no se concede ninguna cuota**. Los campos desconocidos se
  ignoran.

## `gvrun quota take <nombre> [--tokens N] [--wait S] [--app A] [--json]`

Gasta 1 `requests` y N `tokens` en todos los límites de la cuota a la vez, o en ninguno. No retiene nada: lo
concedido cuenta aunque la llamada al proveedor falle (no hay devolución).

| Código | Significado |
|---|---|
| `0` | Concedida. |
| `75` | Agotada (`reason: "limit"`) o bloqueada (`reason: "block"`); `retry_after` dice en cuántos segundos cabe. |
| `125` | Cualquier otro fallo de `gvrun`: uso (`quota.usage`), `quota.unknown`, `quota.bad_name`, `quota.bad_limits`, `quota.too_big` (el coste nunca cabe), `quota.unavailable`. |
| `128+N` (el proceso muere por la señal N) | La señal N (SIGINT, SIGTERM, SIGHUP) canceló `--wait` (`quota.cancelled`): se escribe el resultado y el proceso muere por esa señal, para que un bucle de shell se corte; el código de salida visto es 128+N. |

Con `--json`, la salida estándar lleva **un solo objeto** en todos los casos (lo que no está en el ejemplo y cuándo no sale
ninguno, debajo; vale para `take`, `block` y `status`):

```json
{"granted": true, "name": "groq", "spent": {"requests": 1, "tokens": 900}, "retry_after": null, "reason": null}
{"granted": false, "name": "groq", "error": {"code": "quota.exhausted", "message": "…", "params": {…}}, "retry_after": 12, "reason": "limit"}
{"granted": false, "name": "groq", "error": {"code": "quota.unknown", "message": "…", "params": {…}}, "retry_after": null, "reason": null}
```

- Un error inesperado de `gvrun` es `125` con `error.code` `quota.internal` (`params.reason`). Un Ctrl-C (SIGINT) fuera
  de `--wait` es `quota.interrupted`: mismo objeto, y el proceso muere por SIGINT (130). Si llega después de cobrar,
  el `take` puede haber contado.
- **No sale ningún objeto** (o sale cortado) si la salida estándar está cerrada (el código de salida no cambia) o si
  el proceso muere sin tratar la señal: SIGKILL, SIGTERM o SIGHUP fuera de `--wait`, o una señal antes de que la
  orden arranque.

Sin `--json`, los fallos van a la salida de error. Con `--wait S`, si `retry_after` cabe en lo que queda de S,
`gvrun` espera (dejando `<estado>/waiting/<pid>-quota:<nombre>.json`, `gvrun.wait/0` con `resource: "quota:<nombre>"`)
y vuelve a probar; si no cabe, falla ya sin dormir. Un cliente trata el `125` como `gvrun` sin instalar (avisa y
sigue) y solo el `75` como «pasa al siguiente proveedor».

## `gvrun quota block <nombre> --for S [--json]`

La cuota se ve agotada para todos hasta `ahora + S` (S entero de 1 a 86400); solo alarga un bloqueo vigente, nunca lo
acorta. `0` con `{"name", "blocked_until"}` (segundos desde 1970, UTC); `125` con `{"error": {…}}`.

## `gvrun quota status [<nombre>] [--json]`

Lectura pura: no crea nada. `0` con `{"quotas": {<nombre>: {"limits": [{"unit", "window", "max", "reset",
"checked", "source", "used", "stale"}], "blocked_until", "spent", "state_reset"}}, "warnings": [{"code",
"params"}]}`; `125` con `{"error": {…}}`. `gvrun status --json` lleva lo mismo en `quotas` (más las esperas de cada
cuota) y `gvrun doctor` da `doctor.bad_quotas` (problema) y `doctor.quota_stale` (aviso).

## Cliente de referencia en TypeScript

Sin dependencias (solo módulos de Node) y con tipos borrables. Se copia tal cual en la aplicación (en WMF, junto a
`backend/src/lib/aiProviders/orchestrator.ts`, como `gvrunQuota.ts`). Llama a la orden `gvrun` del `PATH`; `gvrun` no se
instala solo: en cada máquina se ejecuta una vez `python3 -m gvrun install` desde el repo de `gvrun`, que escribe esa orden
en `~/.local/bin` ([cómo se instala](../../README.md#instalar-la-orden-gvrun)). Sin ella el cliente avisa y deja llamar.

```ts
import { execFile } from 'node:child_process';

type Run = { code: number | null; failure: string; report: any };

function gvrunQuota(args: string[], timeoutMs: number): Promise<Run> {
  return new Promise((resolve) => {
    const options = { timeout: timeoutMs, killSignal: 'SIGKILL' as const };
    execFile('gvrun', ['quota', ...args, '--json'], options, (error: any, stdout) => {
      let report: any = null;
      try { report = JSON.parse(String(stdout)); } catch { /* sin JSON: manda el código de salida */ }
      const code = !error ? 0 : typeof error.code === 'number' ? error.code : null;
      const failure = !error ? '' : error.killed ? `sin respuesta en ${timeoutMs} ms`
        : error.signal ? `muerto por ${error.signal}`
          : report?.error?.code ? `${report.error.code}: ${report.error.message}` : String(error.code);
      resolve({ code, failure, report });
    });
  }).catch((error: unknown) => ({ code: null, failure: String(error), report: null })) as Promise<Run>;
}

/** `false`: cuota agotada o bloqueada (75), pasa al siguiente proveedor. Cualquier otro fallo avisa y deja llamar. */
export async function takeQuota(name: string, tokens = 0, timeoutMs = 5000): Promise<boolean> {
  const { code, failure, report } = await gvrunQuota(['take', name, '--tokens', String(Math.ceil(tokens))], timeoutMs);
  if (code === 75) {
    console.warn(`[gvrun] ${name} sin cuota (${failure}); reintentar en ${report?.retry_after ?? '?'} s`);
    return false;
  }
  if (code !== 0) console.warn(`[gvrun] sin contador para ${name}, se sigue: ${failure}`);
  return true;
}

/** `Retry-After` (segundos o fecha HTTP) a segundos de `--for`: de 1 a 86400; si no se entiende, 60. */
export function retryAfterSeconds(header: string | null, now = Date.now()): number {
  const text = (header ?? '').trim();
  let seconds = 60;
  if (/^\d+$/.test(text)) seconds = Number(text);
  else if (/^[A-Za-z]{3}.* GMT$/.test(text) && !Number.isNaN(Date.parse(text))) {
    seconds = Math.ceil((Date.parse(text) - now) / 1000);
  }
  return Math.min(86400, Math.max(1, seconds));
}

/** Tras un 429 del proveedor: nadie más en la máquina lo llama durante ese tiempo. Nunca lanza. */
export async function blockQuota(name: string, retryAfter: string | null, timeoutMs = 5000): Promise<void> {
  const seconds = String(retryAfterSeconds(retryAfter));
  const { code, failure } = await gvrunQuota(['block', name, '--for', seconds], timeoutMs);
  if (code !== 0) console.warn(`[gvrun] no se pudo bloquear ${name}: ${failure}`);
}
```

Cómo se conecta al orquestador de WMF (`completeWithFallback` y `completeCloudOnly`):

1. Cada `AiClient` gana un `quotaName` con las reglas de «Nombres y límites» (`groq`, `cerebras.gpt-oss-120b`,
   `cloudflare`…). Un nombre sin límites escritos es `quota.unknown`: se avisa y se llama igual.
2. En el bucle, antes de `cliente.complete`, se cobra una estimación por arriba del prompt más el máximo de salida
   **efectivo** que envía ese cliente, que no siempre es `maxTokens` (a 2026-12-21, `cerebrasClient` y `geminiClient`
   envían `Math.max(maxTokens * 2, 1500)`): cada `AiClient` lo expone, p. ej. con `maxOutputTokens(maxTokens)`, y usa
   ese mismo método en `complete`.

   `const tokens = (systemPrompt.length + userContent.length) / 3 + cliente.maxOutputTokens(maxTokens);`
   `if (!(await takeQuota(cliente.quotaName, tokens))) continue;`
3. Hoy `callOpenAiCompatible` convierte el 429 en un `Error` de texto y pierde la cabecera: los clientes tienen que
   lanzar un error que lleve `response.headers.get('retry-after')`, y el `catch` del bucle llama a
   `await blockQuota(cliente.quotaName, retryAfter)` solo para ese error, antes de pasar al siguiente.

## Archivos

- `<estado>/quota/<nombre>.lock`: el `flock` de la cuota. Nunca se borra ni se sustituye (invariante 5).
- `<estado>/quota/<nombre>.json` (`gvrun.quota/1`): cubos por límite, contador de las ventanas fijas, `blocked_until`
  y totales. Lo escribe solo `gvrun`, con reemplazo atómico bajo el candado. **Un estado ilegible o corrupto se
  reescribe desde cero** en el siguiente `take` o `block`, y `gvrun status` avisa con `status.quota_state_reset`: su
  gasto anterior no cuenta (el 429 compartido con `block` cubre el hueco).

Probado solo en Linux (SteamOS).
