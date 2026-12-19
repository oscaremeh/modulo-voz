# Módulo Piloto: un comando por tarea. Todo queda dentro de esta carpeta (.venv, app/build, modelos/).
PY := .venv/bin/python
CLI := $(PY) -m piloto.cli

# Modelo de Whisper que bajó ./instalar.sh: small si está, si no base.
WHISPER_MODELO ?= $(firstword $(wildcard modelos/ggml-small.bin) $(wildcard modelos/ggml-base.bin) modelos/ggml-small.bin)

.PHONY: app app-debug app-adhoc forget-signing brain-only open brain whisper doctor demo test test-python test-swift clean help

help:
	@echo "./instalar.sh    instala todo en un paso (herramientas, Whisper, modelo, cerebro, app, revisión)"
	@echo "make app         cerebro (Python) + Piloto.app con firma local fija: macOS conserva"
	@echo "                 los permisos cuando recompilas"
	@echo "make app-debug   lo mismo, con una compilación de prueba más rápida"
	@echo "make app-adhoc   lo mismo que make app, con firma simple (adhoc): macOS vuelve a pedir"
	@echo "                 permisos en cada recompilación"
	@echo "make forget-signing  borra la identidad de firma local que creó make app"
	@echo "make open        abre app/build/Piloto.app"
	@echo "make whisper     prende Whisper en tu Mac (127.0.0.1:8178, español) con el modelo de modelos/"
	@echo "make doctor      revisa permisos, Claude, Whisper y modelos, y dice cómo arreglar cada cosa"
	@echo "make demo        prueba segura en la terminal, en modo solo mirar, con un modelo de demostración"
	@echo "make brain       corre el cerebro en ws://127.0.0.1:8765 (la app lo arranca sola)"
	@echo "make test        pruebas de Python y de Swift"
	@echo "make test-python solo las pruebas de Python"
	@echo "make test-swift  solo las pruebas de Swift"
	@echo "make clean       borra .venv y lo compilado (no borra modelos/)"

app:
	PILOTO_SIGNING=stable scripts/install.sh

app-debug:
	PILOTO_SIGNING=stable scripts/install.sh --debug

app-adhoc:
	PILOTO_SIGNING=adhoc scripts/install.sh

# Borra solo lo que hizo app/scripts/local-identity.sh. Después macOS vuelve a
# pedir los permisos en la siguiente compilación.
forget-signing:
	-security delete-keychain "$(HOME)/Library/Keychains/piloto-signing.keychain-db"
	rm -f "$(HOME)/Library/Application Support/Piloto/signing-keychain.pass"
	@echo "Listo: se borró la identidad de firma local. El siguiente make app crea otra, o usa make app-adhoc."

brain-only:
	scripts/install.sh --brain

open:
	open app/build/Piloto.app

$(PY):
	scripts/install.sh --brain

brain: $(PY)
	$(CLI) serve

# Whisper escucha solo en tu Mac (127.0.0.1). Déjalo corriendo en una ventana de Terminal.
whisper:
	@command -v whisper-server >/dev/null 2>&1 || { echo "Falta Whisper: corre ./instalar.sh (o brew install whisper-cpp)"; exit 1; }
	@[ -f "$(WHISPER_MODELO)" ] || { echo "Falta el modelo de Whisper en modelos/: corre ./instalar.sh"; exit 1; }
	whisper-server --host 127.0.0.1 --port 8178 --inference-path /v1/audio/transcriptions -l es -m "$(WHISPER_MODELO)"

doctor: $(PY)
	$(CLI) doctor --stt whisper-local --stt-language es

demo: $(PY)
	$(CLI) run --provider fake:demo --decider local --text "show me a dry run"

test: test-python test-swift

test-python: $(PY)
	$(PY) -m pip install --quiet --disable-pip-version-check -e '.[dev]' 2>/dev/null || uv pip install --quiet --python $(PY) -e '.[dev]'
	$(PY) -m pytest -p no:cacheprovider

test-swift:
	app/scripts/test.sh

clean:
	rm -rf .venv app/build app/.build build
