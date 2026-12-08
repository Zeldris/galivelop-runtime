# Retro: actualización del flujo 0.10.0 → 0.10.2 (2026-12-08)

**Estado:** aprobada y aplicada (P1, P2); W1-W4 aprobadas y dejadas en esta retro para `gw-harvest`.

Sesión medida con `measure.py`: 28 llamadas, contexto medio 106 k, sin compactación, 77 % de la entrada es el arranque
fijo. Sin gasto evitable en la sesión (`gw-opt-tokens`: nada que proponer). Desviaciones de `task.py deviations`: ninguna.
No cierra bloque ni versión: sin barrido de leves.

## Proyecto

- **P1 · `workflowClone` apunta a una ruta que no existe** (navegación). `config.py get workflowClone` da `../Galivelop-workflow`
  y `workflowCloneAlso` imprime `{owner}/{repo}` sin sustituir; el clon real está en
  `/home/user/zeldris/galivelop-workflow` y costó un `ls /home/user`. Parche: añadir esa ruta a `workflowCloneAlso` en
  `.claude/gw.json`. Riesgo: ninguno.
- **P2 · `AGENTS.md` pasa de 150 líneas** (`doctor.py` WARN: 151). Las dos líneas locales del paso 2 de «Al empezar»
  (no repetir `recover.py --state`; `roadmap.py` y `pending.md`) ya están en `.claude/gw/gw-opt-tokens.md`, «Costes
  conocidos». Parche: quitarlas de `AGENTS.md`. Riesgo: `gw-opt-tokens.md` solo lo lee esa skill, no cada sesión; lo
  contrarresta que el gancho de inicio ya imprime ese estado. Se conservaron en la actualización por decisión de la persona.

## Para Galivelop-workflow

- **W1 · `gw-update` paso 1 ofrece `merge-main.py` como alternativa a la rama nueva, pero el script fusiona ya** (lo
  corrí creyendo que solo apartaba el ledger; hubo un conflicto en `docs/handoff.md` y se deshizo con `git merge --abort`).
  Cambio en la skill: «`merge-main.py` fusiona al momento; para una rama nueva, `git commit` del ledger a mano y luego
  `git checkout -b <rama> origin/<protegida>`», o un `merge-main.py --ledger-only`.
- **W2 · El gancho `Stop` pide commit y push con solo el ledger de métricas sin commit**, contra la regla de `AGENTS.md`
  («no se hace un commit solo para el ledger»). Cambio en el gancho: ignorar el ledger al contar cambios sin commit.
- **W3 · `change-size` avisa de 537 líneas en el commit de `apply.py --update`** (115 archivos copiados). Cambio:
  no contar los archivos vendorizados (los mismos que deja fuera `review-scope.py`).
- **W4 · `gw-update` no dice dónde mirar si `workflowClone` no existe**: buscar en `/home/user/*/` por nombre
  (`galivelop-workflow`, sin distinguir mayúsculas) antes de preguntar.

## Skills usadas

`gw-update`: bien, el reparto de lectura al subagente `haiku` funcionó (5 llamadas, tablas con líneas) salvo W1 y W4.
`gw-selector` y `gw-orchestrate-dealer`: sin fallos.
