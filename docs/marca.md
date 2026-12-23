# Marca de Galivelop Runtime

Hoja madre: `docs/marca.md` del repo `portal-galivelop` (Portal). **Lo que no está aquí sale de allí**; esta página
dice solo lo que cambia en este proyecto: el acento va donde el Portal usa el alga.

## Nombre y monograma

- Nombre: **Galivelop Runtime**. La orden y el paquete son `gvrun` (antes `grun`), siempre en minúsculas y monoespaciada.
- Monograma: **GVR**, `public/marca/monogramas/galivelop-runtime.svg` del Portal (hoja madre, «J. Monogramas de los
  proyectos»). En este repo no hay copia.
- Icono de línea: el salvavidas de cuatro bandas, `public/proyectos/galivelop-runtime/icono.svg` del Portal. No sustituye al
  monograma.

## Acento

Ámbar `#E3A008`, confirmado por la persona (hoja madre, «Acento de cada proyecto», 2026-11-28). El hondo y el oscuro
los da `tonosAcento` del Portal (`src/data/tonos.ts`).

| Tono | Hex | Uso | Contraste |
|---|---|---|---|
| Vivo | `#E3A008` | filetes, puntos, barras, lo que está en marcha | tinta `#13212b` sobre él 7,26:1; blanco 2,26:1 |
| Hondo | `#9b6c0a` | texto de acento en tema claro; bloques con texto blanco | 4,50:1 sobre `#fbfcfd`; blanco sobre él 4,62:1 |
| Oscuro | `#E3A008` (el vivo) | texto de acento en tema oscuro | 8,03:1 sobre `#0d171e` |

- Sobre el vivo, el texto va en tinta, nunca en blanco. El monograma, con su trazo blanco, es la excepción de la familia.
- En claro, el texto de acento no va sobre `#f1f6f9` (4,25:1).

## Temas

Sin cambios: los de la hoja madre, claro por defecto.

## Tipografías

Sin cambios: Big Shoulders Display (títulos), Literata (texto) y JetBrains Mono (datos y órdenes). En este repo no hay
archivos de letra; el Portal las toma de `@fontsource-variable/*`.

## Formas y movimiento

Sin cambios: los de la hoja madre.

## Motivo

**La fila de boyas y la que está en marcha** (decisión de la persona, 2026-12-23, Q-133): tres o más boyas iguales, unidas
por un cabo, esperan en fila; la de delante se pone ámbar, sale cuando acaba y la fila avanza un puesto. Es la portada en
movimiento y lo que se mueve en los vídeos del proyecto.

- Representa la cola de una aplicación, que sí va por orden: cada boya es un trabajo, y el ámbar va solo en la que está en
  marcha. Entre aplicaciones que esperan una plaza el orden no está garantizado: no se promete.
- Si lleva una cifra (cuántas esperan, cuánto tardó cada una), es real.
- No puede sugerir más boyas en marcha que plazas haya, ni que una eche a otra: `gvrun` espera, no expulsa a nadie.

## Arte

La portada del proyecto en la web: `public/proyectos/galivelop-runtime/portada.webp` del Portal (1600×900). Tres boyas
iguales en fila, unidas por un cabo, en el mar grabado; la de la derecha, en ámbar, es la que está en marcha.

## Voz

La de la hoja madre. Palabras del proyecto: recurso, plaza, espera, cuota, candado, cola
([`GLOSSARY.md`](../GLOSSARY.md), [DDD §2](design/ddd.md)). «Turno» vale para el público; en lo técnico es «plaza».

## Prohibido

Nada más que lo de la hoja madre.

## Dónde se aplica

README, documentación y piezas del proyecto, vídeos incluidos (skill `gw-media-video`), y la aplicación de la `0.12`
(R16) cuando exista. La salida de `gvrun` en la terminal no lleva colores de marca.
