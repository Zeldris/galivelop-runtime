# galivelop-runtime

Shared local execution core for Galivelop generators (`grun`): job queue, worker, machine-wide lock and Ollama
turn-taking. Status: `0.1.0` published (the `grun` package); `main` includes up to `0.4` and the `grun.lock/1`
protocol; this branch also adds `grun.run/1`. See the [roadmap](docs/roadmap.md), the [DDD](docs/design/ddd.md) and the
[work log](docs/handoff.md) (the internal docs are written in Spanish).

## Licence

The code is under the [MIT](LICENSE) licence and the content (documentation, texts, data) under
[CC BY-NC-SA 4.0](LICENSE-content.md). Third-party material keeps its own licence: see [THIRD-PARTY.md](THIRD-PARTY.md).

---

## Español

Núcleo común de ejecución local para los generadores de Galivelop (`grun`): cola, worker, candado de máquina
compartido y turno de Ollama. Ver el [roadmap](docs/roadmap.md), el [DDD](docs/design/ddd.md) y la
[bitácora](docs/handoff.md). El código va bajo [MIT](LICENSE) y el contenido bajo [CC BY-NC-SA 4.0](LICENSE-content.md).
