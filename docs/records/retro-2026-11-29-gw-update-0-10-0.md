# Retro — actualización del flujo a v0.10.0

**Estado:** decidida el 2026-11-29: P1 a P5 aprobadas tal como se recomendaron. P1 sin cambio de archivos; P2 y P4 quedan para el flujo (`## For Galivelop-workflow`); P3 aplicada (rutina borrada); P5 anotada en `pending.md` para la próxima versión.

Sesión corta: relevo tras `/clear`, bitácora al día, push y CI. Medido con `gw-opt-tokens`: 16 llamadas, contexto medio
97 k, sin compactaciones; el arranque fijo (~82 k por llamada) es el 84 % de la entrada y solo baja quitando conectores
o MCP sin uso (decisión de la persona). Sin lecturas repetidas ni subagentes. Nada que recortar del entorno.

## Lo que fue bien

- `recover.py --state` y `ci-status.py` dieron el estado real en dos llamadas.
- El diff de código era trivial (`review-scope.py --trivial`, 30 líneas): se revisa en la sesión, sin subagente.

## Candidatos

**P1 — La bitácora quedó desfasada tras fusionar el PR #9** (navegación). «Siguiente paso» seguía pidiendo la fase 3 de
R6.1-R6.3, ya fusionada; se descubrió por `git log`. Salida: **proyecto**. Propuesta: al fusionar un PR, el commit de
cierre actualiza «Último punto estable» y «Siguiente paso» (ya lo dice `AGENTS.md`, «La bitácora se actualiza en el mismo
commit»); no hace falta regla nueva, solo cumplirla. Sin cambio de archivos.

**P2 — El gancho `Stop` pide commit por un cambio solo del ledger de métricas** (comprobación automática). Saltó 3 veces
en la sesión pese a que `AGENTS.md` dice que no se hace un commit solo para el ledger; cada aviso costó una llamada y un
párrafo. Salida: **flujo**. Propuesta: que el gancho ignore un árbol sucio cuyo único cambio es
`docs/metrics/ledger.jsonl`.

**P3 — Rutinas programadas sueltas de sesiones anteriores** (economía de herramientas). Llegó un aviso de la rutina
«Comprobar CI de 0773d5a» (`trig_01HopbEWUUuiXmaVsNVVbyyK`), de un subagente anterior, ya sin objeto (el CI de `main` está
en verde). Salida: **proyecto**. Propuesta: borrarla con `delete_trigger` (lo confirma la persona).

**P4 — El gancho `Stop` del CI pendiente obliga a programar un despertar** (economía de herramientas). Cada despertar cuesta
~30 k arrastrados (ya anotado en `gw-opt-tokens.md`). Salida: **flujo**. Propuesta: que el gancho no lo pida cuando el commit
no va a `main` ni cierra un bloque, como ya dice `AGENTS.md`.

## Barrido propuesto

Los leves abiertos de `pending.md` se agrupan más en `ollama.py` y `machine_lock.py` (4 líneas cada uno); el bloque no
tocó ningún script, así que no hay preferencia. Propongo una tarea `R7.x` (id con `handoff.py next-id R7.`) que limpie
los de `machine_lock.py`, o la que elija la persona; hay que listar cada leve antes de empezarla.

## Para Galivelop-workflow

- P2 y P4: el gancho `Stop` debería ignorar el ledger de métricas y no exigir comprobar el CI de un commit intermedio.
