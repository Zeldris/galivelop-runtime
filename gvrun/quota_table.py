"""The built-in API quota limits (``gvrun.quotas/0``, docs/tasks/R13.1.md point 4).

A module and not a ``.json``: `gvrun vendor` copies only ``*.py`` and ``locales/*.json``, and the table has to travel
with the copies. Only what the provider publishes, each limit with ``checked`` and ``source``; ``<state>/quotas.json``
replaces an entry whole and may add names. Loaded and validated by `gvrun.quota` with the same rules as that file.
Gemini and Groq publish no free-tier values (the person copies them from the console into ``quotas.json``), Mistral has
no free API and SambaNova does not list DeepSeek-V3.1: they have no entry (docs/research/quota-limits.md)."""

_CEREBRAS = "https://inference-docs.cerebras.ai/support/rate-limits (Free Trial, gpt-oss-120b; tokens: the not-cached TPM)"
_CLOUDFLARE = ("https://developers.cloudflare.com/workers-ai/platform/pricing/: 10,000 neurons/day, 204805 neurons per "
               "M output tokens of @cf/meta/llama-3.3-70b-instruct-fp8-fast, so 10000/204805*1e6 = 48826 tokens, rounded down")


def _limit(unit, window, top, source, reset=None):
    return {"unit": unit, "window": window, "max": top, "reset": reset, "checked": "2026-12-20", "source": source}


TABLE = {"schema": "gvrun.quotas/0", "quotas": {
    "cerebras.gpt-oss-120b": {"limits": [
        _limit("requests", 60, 5, _CEREBRAS),
        _limit("tokens", 60, 30000, _CEREBRAS),
        _limit("tokens", 3600, 1000000, _CEREBRAS),
        _limit("tokens", 86400, 1000000, _CEREBRAS),
    ]},
    # Neurons are counted in output tokens at the model's rate (never over-spends); fixed window, resets 00:00 UTC.
    "cloudflare": {"limits": [
        _limit("tokens", 86400, 48826, _CLOUDFLARE, {"at": "00:00", "tz": "UTC"}),
    ]},
}}
