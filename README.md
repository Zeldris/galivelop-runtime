# galivelop-runtime

Núcleo común de ejecución local para los generadores de Galivelop (`gvrun`): cola, worker, candado de máquina
compartido y turno de Ollama. Estado: `0.1.0` publicada (el paquete `gvrun`); en `main`, hasta `0.4` y el protocolo `gvrun.lock/1`; en esta rama, también `gvrun.run/1`; ver el [roadmap](docs/roadmap.md). Ver el [DDD](docs/design/ddd.md) y la [bitácora](docs/handoff.md).

`gvrun doctor` enseña además el hardware que describe `gmod detect --json` (galivelop-models, contrato `gmod.machine/0`,
provisional (2026-12-21, `catalog/README.md` de galivelop-models)), si hay un `gmod` en el `PATH`. Sin él lo dice y sigue; si `gmod` falla o responde otra cosa, es un aviso.
Los límites siguen saliendo de los `machine_profiles/` de cada aplicación.

## Instalar la orden `gvrun`

Desde la raíz del repo (Python 3.10 o posterior, sin dependencias):

```sh
python3 -m gvrun install             # escribe ~/.local/bin/gvrun
python3 -m gvrun install --dir DIR   # o en otra carpeta
```

Escribe un `sh` que llama a `python3` (el del `PATH` de quien lo ejecuta) con el paquete **de la copia del repo desde la
que se instaló**: actualizar esa copia actualiza la orden; si se mueve o se borra, deja de funcionar y hay que volver a
instalar. Repetirlo reemplaza la orden; si en esa ruta hay algo que no escribió `gvrun install` (un archivo, un enlace o
una carpeta), falla sin tocarlo. Avisa si la carpeta no está en el `PATH`. No hay desinstalación: se borra el archivo.
Sale con 0 si la escribe, 1 si no puede y 2 si el uso es incorrecto. Probado solo en Linux (SteamOS).

### Si hay un AppImage

`gvrun` no tiene AppImage. Si algún día lo tiene, queda en `~/Desktop/galivelop-apps/` (creando la carpeta); la entrada de
menú, el icono y la actualización apuntan ahí, y actualizar reemplaza el archivo sin dejar copias.

## Licencia

El código va bajo [MIT](LICENSE) y el contenido (documentación, textos, datos) bajo
[CC BY-NC-SA 4.0](LICENSE-content.md). El material de terceros conserva su licencia: ver [THIRD-PARTY.md](THIRD-PARTY.md).
