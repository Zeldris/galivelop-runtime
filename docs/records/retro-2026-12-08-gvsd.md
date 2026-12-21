# Retro 2026-12-08 — activar GVSDealer (`claude/gvsd`)

**Estado:** aprobada por la persona el 2026-12-08 (P1, P2); las dos van al flujo, en «For Galivelop-workflow».

## Medida (gw-opt-tokens)

- 23 llamadas, contexto medio 62 865, 1,45 M de entrada (96 % de caché), sin compactaciones; arranque fijo ~19 600
  por llamada (31 %). Un solo modelo (`claude-opus-5-5`), sin subagentes.
- Lo más caro: averiguar qué era «activar gvsd». Fueron unas 5 llamadas de búsqueda (este repo, `~/.claude`, el
  historial, el repo `galivelop-shared-dealer` y `git grep` en `release/0.7`), unos 110 000 tokens arrastrados. La
  respuesta (`gvsd.enabled: true` y `gvsd.py skills-install`) solo estaba en las skills `gw-init`/`gw-update` y en el
  esquema.

## Propuestas

### P1 (flujo) — `doctor.py` dice cómo activar gvsd

**Destino:** Galivelop-workflow. Si `gvsd` está en el PATH y `gvsd.enabled` no es `true`, `doctor.py` escribe una
línea `INFO gvsd`: «gvsd instalado y apagado; para activarlo: `gvsd.enabled: true` en `.claude/gw.json` y
`python3 .claude/gw/scripts/gvsd.py skills-install`».
**Ahorro:** unas 5 llamadas (~300 000 de entrada) cada vez que se active gvsd en un repo.
**Riesgo:** ninguno; es un aviso informativo y no bloquea nada.

### P2 (flujo) — `doctor.py` no avisa del prefijo en las skills de gvsd

**Destino:** Galivelop-workflow (ya está en `pending.md`). La comprobación «skill prefix» se salta las carpetas cuyo
`SKILL.md` lleva la marca `<!-- gvsd-skill: … -->`. Renombrarlas para callar el aviso haría que la siguiente
`gvsd skills install` diera `conflict`.
**Ahorro:** evita un aviso falso en cada `doctor` y la tentación de renombrarlas.
**Riesgo:** ninguno; solo deja de avisar de las carpetas que escribe gvsd.

## For Galivelop-workflow

- P1: `doctor.py`, línea informativa cuando `gvsd` está en el PATH y `gvsd.enabled` no es `true`.
- P2: `doctor.py`, la comprobación del prefijo de las skills se salta las que llevan la marca `gvsd-skill`.
