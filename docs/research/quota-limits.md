# Límites del nivel gratuito de seis APIs de LLM

Consultado el 2026-12-20, solo en documentación oficial de cada proveedor. Lo que no aparece en ella se marca «no encontrado». Las páginas se leyeron con WebFetch (resumen automático de la página), así que los valores conviene contrastarlos con la fuente antes de fijarlos en código.

## Cerebras (gpt-oss-120b)
Fuente: https://inference-docs.cerebras.ai/support/rate-limits (2026-12-20). Nivel «Free Trial».
- 5 peticiones/minuto; 30K tokens no cacheados/minuto; 90K tokens totales/minuto; 1M tokens/hora; 1M tokens/día.
- Alcance: organización («not the user level») y varía por modelo; un admin puede fijar límites por proyecto. Por clave: no documentado.
- Ventana: cubo de tokens (token bucket); la capacidad «replenishes continuously rather than resetting at fixed intervals». Deslizante/continua, sin reinicio fijo.
- Entrada/salida: se reserva la entrada más la salida estimada (por defecto ~16K si no se pone `max_completion_tokens`); al acabar se sustituye por el uso real y se devuelve lo no usado.

## Mistral (mistral-large-latest)
Fuente: https://docs.mistral.ai/deployment/ai-studio/tier (2026-12-20).
- La doc dice que el nivel Free «includes a monthly allowance for trying Vibe and Studio, but no API usage»: las peticiones con clave de API fallan con HTTP 402 (código 2314) hasta activar pago por uso o Pro/Team. Es decir, API gratuita: ninguna.
- Los límites (tokens/minuto y peticiones/segundo, por modelo) se ven solo en el Admin Panel (API > Rate limits); valores: no encontrado.
- Alcance: límites de completado por modelo, dentro de la organización. Ventana, reinicio, entrada/salida: no encontrado.
- A qué apunta `mistral-large-latest`: no encontrado (https://docs.mistral.ai/getting-started/models/models_overview/ no lo dice).

## SambaNova Cloud (DeepSeek-V3.1)
Fuentes: https://docs.sambanova.ai/docs/en/models/rate-limits y https://docs.sambanova.ai/docs/en/models/sambacloud-models (2026-12-20).
- DeepSeek-V3.1 no figura en ninguna de las dos páginas: no encontrado (ni límite ni disponibilidad). El nivel gratuito (cuenta sin método de pago) solo lista gpt-oss-120b y gemma-4-31B-it, cada uno con 20 RPM, 20 RPD y 200 000 TPD. Se anota como referencia, no como cuota de DeepSeek-V3.1.
- Alcance: por usuario/cuenta («each user»); por modelo: no documentado.
- Ventana y reinicio: la doc da cabeceras `x-ratelimit-reset-requests` (minuto) y `x-ratelimit-reset-requests-day` (día), sin hora de reinicio: no documentado.
- Entrada/salida en TPD: no documentado. La página dice que los modelos «have limited capacity and may be removed at short notice».

## Cloudflare Workers AI (@cf/meta/llama-3.3-70b-instruct-fp8-fast)
Fuentes: https://developers.cloudflare.com/workers-ai/platform/pricing/ y https://developers.cloudflare.com/workers-ai/platform/limits/ (2026-12-20).
- Unidad: neurons. Gratis: 10 000 neurons/día. «All limits reset daily at 00:00 UTC» (ventana fija diaria).
- Conversión de este modelo: 26 668 neurons por millón de tokens de entrada y 204 805 por millón de salida (es decir, 10 000 neurons son ~375 000 tokens de entrada o ~48 800 de salida; cálculo mío a partir de la doc). Entrada y salida se cuentan por separado con tarifa distinta.
- Límite de peticiones: texto, por defecto 300 peticiones/minuto «unless the model requires the Workers Paid plan»; para los de plan de pago, 20 RPM por cuenta y modelo. La doc no dice a cuál pertenece este modelo (la página del modelo no lo indica): no encontrado. Alcance de los 20 RPM: por cuenta y por modelo.
- Alcance de los 10 000 neurons: por cuenta (no se afirma otra cosa); no explícito en lo leído.

## Google Gemini API (gemini-flash-latest)
Fuentes: https://aistudio.google.com/docs/rate-limits (redirige desde ai.google.dev/gemini-api/docs/rate-limits) y https://aistudio.google.com/docs/models (2026-12-20).
- Dimensiones: RPM, TPM de entrada («input tokens per minute») y RPD; algunos modelos añaden IPM o TPD.
- Alcance: «per project, not per API key»; por modelo según la tabla de cada modelo.
- Reinicio: «Requests per day (RPD) quotas reset at midnight Pacific time». Los límites por minuto: reinicio no documentado.
- Valores gratis de los modelos de texto generales: no están en la doc; «can be viewed in Google AI Studio». Para gemini-flash-latest: no encontrado.
- A qué modelo apunta `gemini-flash-latest`: la doc no lo dice (solo define el alias «latest» como «the latest release for a specific model variation», con aviso por correo de dos semanas antes de cambiarlo). No encontrado.

## Groq (llama-3.3-70b-versatile)
Fuentes: https://console.groq.com/docs/rate-limits y https://console.groq.com/docs/models (2026-12-20).
- El modelo figura como de producción, pero la doc no da valores RPM/RPD/TPM/TPD para él ni etiqueta ninguna tabla como del plan gratuito; los límites exactos están «en la página de límites de tu cuenta». Valores: no encontrado.
- Alcance: organización («not individual users»).
- Ventana/reinicio: no documentado; `x-ratelimit-reset-requests` se refiere al RPD y `x-ratelimit-reset-tokens` al TPM.
- Entrada/salida: algunas organizaciones tienen ITPM y OTPM separados (se ven como «X in / Y out» en la página de límites); los tokens en caché no cuentan.

## Tabla resumen

| Proveedor | Cuota propuesta | Unidad | Ventana | Valor | Tipo de ventana | Reinicio | Fuente | Fecha |
|---|---|---|---|---|---|---|---|---|
| Cerebras | cerebras.gpt-oss-120b (rpm) | peticiones | minuto | 5 | continua (token bucket) | sin reinicio fijo | inference-docs.cerebras.ai/support/rate-limits | 2026-12-20 |
| Cerebras | cerebras.gpt-oss-120b (tpm) | tokens totales | minuto | 90 000 (30 000 no cacheados) | continua | sin reinicio fijo | ídem | 2026-12-20 |
| Cerebras | cerebras.gpt-oss-120b (tph) | tokens | hora | 1 000 000 | continua | sin reinicio fijo | ídem | 2026-12-20 |
| Cerebras | cerebras.gpt-oss-120b (tpd) | tokens | día | 1 000 000 | continua | sin reinicio fijo | ídem | 2026-12-20 |
| Mistral | mistral.mistral-large-latest | — | — | API gratuita no disponible (HTTP 402); límites: no encontrado | no documentado | no documentado | docs.mistral.ai/deployment/ai-studio/tier | 2026-12-20 |
| SambaNova | sambanova.DeepSeek-V3.1 | — | — | no encontrado (el modelo no figura) | no documentado | no documentado | docs.sambanova.ai/docs/en/models/rate-limits | 2026-12-20 |
| Cloudflare | cloudflare | neurons | día | 10 000 | fija | 00:00 UTC | developers.cloudflare.com/workers-ai/platform/pricing/ | 2026-12-20 |
| Cloudflare | cloudflare.llama-3.3-70b (rpm) | peticiones | minuto | 300 (o 20 si el modelo es de pago): no confirmado | no documentado | no documentado | developers.cloudflare.com/workers-ai/platform/limits/ | 2026-12-20 |
| Gemini | gemini.gemini-flash-latest | RPM/TPM/RPD | min/día | no encontrado (solo en AI Studio) | RPD fija | medianoche Pacífico (RPD); por minuto no documentado | aistudio.google.com/docs/rate-limits | 2026-12-20 |
| Groq | groq.llama-3.3-70b-versatile | RPM/RPD/TPM/TPD | min/día | no encontrado | no documentado | no documentado | console.groq.com/docs/rate-limits | 2026-12-20 |

## Contraste con las páginas (2026-12-20, para el tramo C)

Leídas otra vez, con la frase literal de cada dato:

- **Cerebras:** fila de la tabla del nivel gratuito «`gpt-oss-120b` | 5 | 30K | 90K | 1M | 1M» (RPM, TPM no cacheados, TPM totales, TPH y TPD); «your capacity replenishes continuously rather than resetting at fixed intervals»; «Rate limits apply at the organization level, not the user level, and vary based on the model». El nivel gratuito es un crédito de 5 $ que caduca a los 30 días, y «Hourly and daily restrictions don't apply to Developer (Pay as You Go) tier users». La tabla usa el TPM **no cacheado** (30 000): WMF no usa caché de prompts y es el más estricto.
- **Cloudflare:** «10,000 Neurons per day at no charge», «All limits reset daily at 00:00 UTC.», «204805 neurons per M output tokens» para `@cf/meta/llama-3.3-70b-instruct-fp8-fast` (pricing, modificada el 2026-12-14). 10 000 / 204 805 × 10⁶ = 48 826 tokens al día, por abajo. Los 300 RPM son el valor por defecto «unless the model requires the Workers Paid plan», y la página no dice si este modelo lo requiere (no aparece en la lista de los de pago): **no entran en la tabla**, porque son una deducción.

Valores para `gvrun/quota_table.py`:

| Nombre | Unidad | Ventana | `max` | `reset` |
|---|---|---|---|---|
| `cerebras.gpt-oss-120b` | requests | 60 | 5 | — |
| `cerebras.gpt-oss-120b` | tokens | 60 | 30 000 | — |
| `cerebras.gpt-oss-120b` | tokens | 3600 | 1 000 000 | — |
| `cerebras.gpt-oss-120b` | tokens | 86400 | 1 000 000 | — |
| `cloudflare` | tokens | 86400 | 48 826 | 00:00 `UTC` |
