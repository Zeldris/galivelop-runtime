# Retro: actualización del flujo 0.10.2 → 0.11.0 (2026-12-20)

Rama `claude/gw-update-0.11.0`, PR a `release/0.7`. Sesión corta: 44 llamadas, contexto medio 78k (suelo 47k, techo
102k), sin compactaciones; arranque fijo ~20k por llamada (26 %). Revisión de fase 1 en la sesión (diff trivial: 3
líneas de código con `--base origin/release/0.7`), sin hallazgos.

**Estado:** aprobada por la persona el 2026-12-20 (P1, W1…W6; Q-103…Q-109). P1 aplicada en `AGENTS.md`, fase 1; W1…W6 enviadas al flujo con gvsd (P-fgef5a).

## Del proyecto

- **P1 · La fase 1 compara con `main`, no con la rama de versión.** `review-scope.py --workflow` sin `--base` listó
  20 archivos con trabajo ya revisado de `release/0.7` y dijo «no trivial» (73 líneas); con
  `--base origin/release/0.7`, 13 archivos y 3 líneas. Cambio: en `AGENTS.md`, fase 1, «con PR a una rama de versión,
  `--base origin/release/<versión>`». Coste: una frase. Riesgo: ninguno (el PR `release/<v>` → `main` sigue con la
  base por defecto).

## Para Galivelop-workflow

- **W1 · `questions.py add` repite ids entre ramas paralelas.** Dio Q-83…Q-85 en esta rama mientras
  `claude/r13-1-quota` ya tenía Q-83…Q-99; se renumeraron a mano a Q-100…Q-102. Cambio: tomar el id más alto también de
  `git show <ref>:<questions.path>` en las ramas remotas `claude/*` y la de versión, o avisar del choque.
- **W2 · `private-check` solo corre en el `pre-push`.** Una ruta personal escrita en `docs/questions.md` se vio al
  subir: `commit --amend` y segundo push (2 llamadas de ~80k de contexto). Cambio: correrlo sobre lo preparado en el
  `pre-commit`.
- **W3 · (repetida de la retro de 0.10.2) `change-size` cuenta las copias del flujo.** 436 líneas en el commit de
  `--update` y el bloque pasó de 1000, pidiendo una revisión de bloque sobre archivos copiados. Lo excluido de
  `changeSize.exclude` (`.claude/gw/`) no cubre `.claude/skills/gw-*`, `.agents/skills/` ni `.githooks/`. Cambio: el
  mismo conjunto de copias que deja fuera `review-scope.py`.
- **W4 · `gvsd skills-install` (paso 4.7 de `gw-update`) deja `SKILL.md.bak`** y el commit sugerido (`git add -A`)
  los mete; se quitaron en otro commit. Cambio en la skill: borrar `.claude/skills/*/SKILL.md.bak` tras el paso 4.7 (y
  pedir a gvsd que no guarde copias dentro de un repo git).
- **W5 · El `merge .claude/gw.json` de `apply.py --dry-run` solo dice el cambio de versión.** Para ver las claves nuevas
  (`checkFailNames`, `testLogKeep`, `testLogMinAge`, `v/*`) hubo que leer el diff de la plantilla: 1,8k tokens
  arrastrados 55k, el resultado más caro de la sesión. Cambio: listar en la razón las claves que añade o cambia.
- **W6 · `review-scope.py` usa `origin/<protectedBranch>` como base por defecto.** Con ramas de versión (`release/*`,
  `v/*`, E176) la base del PR es la rama que sigue la de trabajo. Cambio: por defecto, el upstream de la rama cuando
  casa con `releaseCheckBranches`; o que `gw-selector` y `AGENTS.md` digan `--base` (P1 es el parche local mientras).

## Skills usadas

`gw-update` 0.11.0: el worktree en el scratchpad evitó mover el clon (estaba en una rama `ccr-…` con cambios sin
commit); sin reparto a subagente porque las plantillas solo cambiaban la marca. `gw-selector`: sin fallos.
`gw-opt-tokens`: nada que proponer fuera de W5 y W2.
