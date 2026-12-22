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

96 % (líneas y ramas juntas); 3634 de 3767 líneas (96,5 %), por encima del mínimo del 90 % del roadmap.

```
Name                    Stmts   Miss Branch BrPart  Cover   Missing
-------------------------------------------------------------------
gvrun/__init__.py           1      0      0      0   100%
gvrun/__main__.py          16      1     12      1    93%   15
gvrun/doctor.py           200      3     74      3    98%   224, 258, 262
gvrun/engine.py            18      0      0      0   100%
gvrun/errors.py            12      0      0      0   100%
gvrun/fsutil.py           116      5      8      1    95%   35-37, 53-54
gvrun/gmod.py              91      2     22      0    98%   58-59
gvrun/hold.py             223     23     68      3    90%   57-58, 87-88, 97, 128->124, 201-202, 217, 224-232, 314-321
gvrun/i18n.py              48      4     14      0    94%   48-49, 69-70
gvrun/install.py           61      0     12      0   100%
gvrun/launcher.py          73      2     18      0    98%   102-103
gvrun/limits.py            39      0     10      2    96%   68->73, 69->68
gvrun/log.py               34      0      8      0   100%
gvrun/machine_lock.py      92      4     12      0    96%   49-50, 100-101
gvrun/ollama.py            93      0     32      0   100%
gvrun/paths.py             92      2     36      0    98%   170-171
gvrun/profile.py           65      0     26      0   100%
gvrun/queue.py            374      7    132      3    98%   166, 171-172, 230-232, 410->407, 520
gvrun/quota.py            446      7    190      5    98%   216, 299, 345, 458-459, 490->484, 516-517, 573->575
gvrun/quota_cli.py        156      9     40      1    94%   66-67, 108-109, 127-129, 180-181
gvrun/quota_table.py        5      0      0      0   100%
gvrun/registry.py         158      3     46      2    98%   67-68, 79, 191->186, 225->exit
gvrun/server.py           475     32    148     12    93%   153, 160-161, 163, 178-181, 200-201, 212, 230-234, 239-240, 258->261, 301-302, 304, 321, 327, 329-330, 366->368, 444, 451-452, 548-549, 553, 614, 621
gvrun/slots.py            309     12    102      4    96%   184-185, 203-204, 222->243, 263-264, 334, 348-349, 385, 396, 407
gvrun/status.py           179      5     68      2    96%   213, 216-221
gvrun/vendor.py           167      4     54      4    96%   45->44, 63, 65-66, 110, 134->136
gvrun/worker.py           224      8     52      0    97%   52-53, 73-74, 120-121, 129-130
-------------------------------------------------------------------
TOTAL                    3767    133   1184     43    96%
```

## Lo que no se cubre

**No se puede medir** (se ejecuta, pero el proceso muere antes de guardar los datos): `hold.py` 217 y 224-232
(`_die_by`, que repite la señal de la orden). No piden test nuevo.

**Para R15.2** (caminos de error que un test puede provocar):

| Módulo | Líneas | Qué es |
|---|---|---|
| `server.py` | 153-181, 200-201, 212, 230-240, 301-330, 444, 451-452 | peticiones HTTP mal formadas, códigos 404/4xx propios, cortes y esperas agotadas, vista previa demasiado grande |
| `slots.py` | 184-185, 203-204, 263-264, 334, 348-349, 385, 396, 407 | registro de huecos ilegible o que no se puede abrir |
| `hold.py` | 87-88, 97, 201-202, 314-321 | titular desconocido o ilegible, `flock` que falla sin estar ocupado |
| `quota.py`, `quota_cli.py` | 216, 299, 458-459, 516-517; 66-67, 108-109, 127-129, 180-181 | estado ilegible, salto de día, cancelación por señal, avisos en `status` |
| `status.py`, `doctor.py`, `__main__.py` | 213-221; 224, 258-262; 15 | textos de GPU ocupada o desconocida, cola en `doctor`, subcomando `status` |
| `queue.py` | 166, 171-172, 230-232, 520 | errores con huecos raros y candado que no se puede tomar |
| `registry.py`, `fsutil.py`, `paths.py` | 67-68, 79; 35-37, 53-54; 170-171 | archivos que no se pueden leer o rutas que no se resuelven |
| `vendor.py`, `gmod.py`, `i18n.py` | 63-66, 110; 58-59; 48-49, 69-70 | sin `git`, vendorizar sobre sí mismo, `gmod` que no contesta, catálogo roto |

**Se queda sin cubrir:** los `except` que solo evitan que un fallo secundario cambie el resultado (`hold.py` 57-58,
`launcher.py` 102-103, `machine_lock.py` 49-50 y 100-101, `worker.py` 52-53, 73-74, 120-121 y 129-130),
`quota.py` 345 (inalcanzable) y las ramas parciales sueltas.
