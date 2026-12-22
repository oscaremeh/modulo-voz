# CLAUDE.md · Módulo Piloto

Guía corta para Claude Code cuando trabaja en este repo. Escribe para el usuario en español sencillo.

## Qué es

App de Mac (macOS 14+, chip Apple): mantienes la tecla Option de la derecha, hablas en español, Whisper
(whisper.cpp, local) pasa la voz a texto, Claude ve la pantalla y un cursor visible hace clic, escribe o
se desplaza. Contesta en voz alta con una voz de macOS (`MODULO_PILOTO_VOZ`, por defecto Mónica).

## Cómo está organizado

| Carpeta | Qué hay |
|---|---|
| `app/` | La app en Swift (Swift Package, se compila solo con Command Line Tools). `PilotoApp` (interfaz), `PilotoClient` (captura, audio, ejecutor de clics, tecla), `PilotoCore` (protocolo, seguridad, ajustes), `piloto-client` (cliente de línea de comandos), `FixtureApp` (app de prueba). Pruebas en `app/Tests`. |
| `src/piloto/` | El cerebro en Python: `cli.py` (comandos `run`, `serve`, `doctor`…), `server/` (sesiones de la app por WebSocket en 127.0.0.1:8765), `providers/` (Claude por `ANTHROPIC_API_KEY` por defecto, o por Claude Code CLI si el usuario lo elige), `safety/` (la compuerta de seguridad), `capture/`, `audio/`, `telemetry.py` (bitácora local en `runs/`). |
| `tests/` | Pruebas de Python (pytest). |
| `protocol/` | Contrato app-cerebro en JSON Schema (`piloto-protocol.v1.json`). |
| `scripts/install.sh` | Arma `.venv` y `app/build/Piloto.app`. `./instalar.sh` (raíz) lo llama después de preparar Homebrew, uv, whisper-cpp y el modelo en `modelos/`. |
| `docs/` | Imágenes del README (`hero.jpg`). |

## Compilar y probar

```bash
./instalar.sh          # todo en un paso (sin sudo, se puede repetir)
make app               # cerebro + app, firma local fija (conserva permisos)
make app-adhoc         # igual, firma simple
make whisper           # Whisper local en 127.0.0.1:8178, español
make doctor            # revisa permisos, Claude, Whisper
make demo              # prueba en solo mirar, sin llave
make test              # make test-python + make test-swift
```

Las pruebas de Python necesitan el extra `[dev]` (pytest y compañía). `make test-python` lo instala solo; para correr
pytest a mano: `uv pip install --python .venv/bin/python -e '.[dev]'` y luego
`.venv/bin/python -m pytest -p no:cacheprovider tests/<archivo>`.

Corre `make test` (o al menos la parte que tocaste) antes de decir que algo quedó.

## Reglas de seguridad (no negociables)

- **Nunca debilites la compuerta** (`src/piloto/safety/`, `app/Sources/PilotoCore/Safety.swift`): siempre pregunta
  antes de mandar, borrar o pagar; se niega en Terminal y en Acceso a Llaveros; Esc dos veces detiene todo; tocar
  el mouse o el teclado pausa; «para» cancela. Si una prueba de seguridad falla, arregla el código, no la prueba.
- **Solo mirar (dry-run) es el modo por defecto.** No cambies eso.
- **Nunca guardes fotos de la pantalla en disco.** Viven en memoria (JPEG, máx. 4 por segundo) y solo van a Claude.
  La bitácora de `runs/` guarda texto y tamaños, nunca imágenes, y de lo que Piloto escribe solo el largo
  (`typed_text.py`). Los campos de contraseña siempre se tapan.
- **La voz se queda en la Mac**: Whisper solo en 127.0.0.1.
- Nunca imprimas, guardes ni subas llaves o secretos.

## Estilo del repo

- Textos para el usuario en español de México, palabras sencillas.
- El producto se llama **Módulo Piloto** (la app, `Piloto.app`; el paquete, `piloto`).
- No hagas commit ni push sin que Oscar lo pida.
