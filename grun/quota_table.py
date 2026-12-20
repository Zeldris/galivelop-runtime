"""The built-in API quota limits (``grun.quotas/0``, docs/tasks/R13.1.md point 4).

A module and not a ``.json``: `grun vendor` copies only ``*.py`` and ``locales/*.json``, and the table has to travel
with the copies. Only what the provider publishes, each limit with ``checked`` and ``source``; ``<state>/quotas.json``
replaces an entry whole and may add names. Loaded and validated by `grun.quota` with the same rules as that file.
Empty until tramo C of R13.1 fills it."""

TABLE = {"schema": "grun.quotas/0", "quotas": {}}
