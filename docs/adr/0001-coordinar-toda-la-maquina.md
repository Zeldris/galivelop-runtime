# ADR 0001: `gvrun` coordina todo lo que corre en la máquina

- **Estado:** aceptada por la persona (2026-12-05; Q-35..Q-39).
- **Cambia:** el alcance del DDD (§6) y sus decisiones D-1..D-17, que siguen valiendo; añade D-18..D-26.

## Contexto

`gvrun` nació para que imagen, voz y texto no ocupen la GPU a la vez: una cola por aplicación, un candado de máquina
(`gpu.lock`) y el turno de Ollama. El [inventario](../design/inventario-ejecucion.md) de 2026-12-05 muestra que la
máquina tiene más recursos en disputa y que casi nadie se coordina:

- solo gvoice y gworld toman `gpu.lock`; gimg, gdev, WMF y GVE no;
- cada aplicación trata Ollama a su manera, y sus políticas se anulan entre sí;
- las compilaciones pesadas, los checks y las APIs con cuota no tienen ningún turno entre repos;
- dos aplicaciones ya chocan en un puerto (8765), y nadie sabe qué servicios hay levantados;
- el ADE y GVTerm planean ver y gestionar justo esto, y forge espera la cola de `gvrun`.

La persona quiere que `gvrun` controle todas las colas de ejecución de todos los proyectos, no solo los modelos locales.

## Decisión

1. **Alcance: la máquina.** `gvrun` coordina todo lo que corre en esta máquina y compite por un recurso: GPU,
   Ollama, CPU pesada y cuotas de APIs que se llaman desde aquí. Lo que corre fuera (GitHub Actions, Render,
   sesiones en la nube) tiene su propia cola: `gvrun`, como mucho, lo muestra.
2. **Sin servicio central.** Cada recurso tiene sus **plazas** como archivos de candado en el estado común
   (`~/.local/state/galivelop/`), como ya es `gpu.lock`, y un **registro** común dice qué aplicaciones hay, en qué
   puerto y quién espera. Ningún proceso es imprescindible: si uno muere, el sistema operativo suelta lo que tenía.
3. **Orden de entrada:** primero la GPU en todas las aplicaciones, después una política única de Ollama, después
   la CPU pesada y por último las cuotas de APIs. El gasto de Claude Code se mide; no se pone en cola.
4. **Protocolo por recurso.** Cada recurso nuevo se publica como `gvrun.*/N` con su esquema y su documento, como
   `gvrun.lock/1`, para que lo sigan WMF (TypeScript), el instalador y el ADE (Rust) y GVTerm sin vendorizar `gvrun`.
   Para el resto, una orden: `gvrun hold <recurso> -- <orden>`.
5. **`gvrun` da los datos y no pinta.** `gvrun status` (texto y JSON) dice el estado de la máquina; el ADE (T18, T27)
   y GVTerm (T23) lo muestran.

## Consecuencias

- Siguen fuera: los servicios en la nube, las prioridades entre aplicaciones (D-4: el primero que llega; las
  prioridades son de forge) y Windows (el ADE pide una versión de `gvrun.lock/1` para Windows: pendiente).
- Sigue la invariante 11: `gvrun` no llama a ninguna API de fuera. Una cuota la cuenta `gvrun`, pero la llamada la
  hace la aplicación.
- Las invariantes 5 y 6 siguen intactas: `gpu.lock` no cambia de ruta ni de forma; es la plaza única del recurso
  `gpu`.
- Gran parte del trabajo está en otros repos (gimg, gdev, WMF, GVE, el flujo), que `gvrun` no modifica: se
  apunta como tarea externa en el roadmap, en la versión de `gvrun` que lo hace posible.
- El trabajo de R2-R5 que quedaba en los consumidores (gimg con el candado, WMF con `gvrun.lock/1`) entra en el
  primer bloque, el de la GPU.
