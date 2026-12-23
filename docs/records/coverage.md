# Cobertura de `gvrun` (R15.1, 2026-12-22)

## Cómo se mide

`coverage` es solo de desarrollo: se instala fuera del repo y la configuración es `.coveragerc` (Coverage 7.10 o
posterior, por `patch = subprocess`; medido con 7.18.0 y Python 3.14.6). `tests/coverage.sh` corre la suite con él,
combina e informa, y sale con error si fallan los tests o si la cobertura de **líneas** (sin las ramas) baja del 90 %,
o si no puede leer el informe. El intérprete con `coverage` se da en `PYTHON` (por defecto, `python3`).

```sh
python3 -m venv /tmp/gvrun-cov && /tmp/gvrun-cov/bin/pip install coverage
PYTHON=/tmp/gvrun-cov/bin/python bash tests/coverage.sh
```

La salida entera queda en el archivo cuya ruta imprime (o en `COVERAGE_LOG`); los datos de `coverage` van a una
carpeta temporal, así que no deja nada en el árbol. En CI lo corre `.github/workflows/coverage.yml`.

Con `coverage` la suite tarda de 4 a 5 minutos con la máquina cargada (carga 30-40), frente a 2 sin él, y los tests
sensibles al tiempo de `pending.md` fallan más.

## Resultado

R15.2 (2026-12-22): **99,12 % de líneas** (3734 de 3767) y 99 % contando ramas, por encima del mínimo del 90 % del
roadmap. R15.1 había medido un 96,5 % de líneas. El CI lo comprueba en `.github/workflows/coverage.yml`.

## Lo que no se cubre

| Módulo | Líneas | Por qué |
|---|---|---|
| `hold.py` | 217, 224-232 | `_die_by` repite la señal: el proceso muere antes de guardar los datos |
| `hold.py`, `launcher.py`, `machine_lock.py`, `worker.py` | 57-58; 102-103; 49-50, 100-101; 52-53, 73-74, 120-121, 129-130 | `except` que solo evitan que un fallo secundario cambie el resultado |
| `quota.py` | 345 | inalcanzable |
| `server.py` | 231 | `BaseHTTPRequestHandler` nunca envía ese 404 |
| Ramas parciales sueltas | `server.py`, `limits.py`, `registry.py`, `vendor.py`, `quota.py`, `queue.py`, `slots.py`, `hold.py` | sin test propio |
