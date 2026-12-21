# 2026-12-05 · gw-orchestrate-dealer · done · R12.4

## Why

Punto 5 (tramo B, parte 2): `gvrun status` y `gvrun doctor` muestran `gpu` con `capacity` y cada recurso conocido con
sus plazas y esperas, en una sola implementación (`status.resources`).

## Alternatives

Poner la lectura en `gvrun/slots.py`: se descartó porque la forma de las esperas ya vive en `gvrun/status.py`.
Listar también las plazas por encima de la capacidad: queda como pregunta a la persona.

## Changed because

—
