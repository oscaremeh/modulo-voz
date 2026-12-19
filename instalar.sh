#!/bin/bash
# Módulo Piloto · instalación en un paso (solo Mac).
#
#   ./instalar.sh
#
# Qué hace, en orden (si algo ya está, se lo salta; puedes correrlo las veces que quieras):
#   1. Revisa que sea una Mac con macOS 14 o más nuevo.
#   2. Revisa las herramientas de Apple (Command Line Tools) y Homebrew.
#   3. Instala con Homebrew lo que falte: uv (Python) y whisper-cpp (Whisper, el que
#      convierte tu voz en texto dentro de tu Mac).
#   4. Baja el modelo de Whisper en español a la carpeta modelos/ de este repo
#      (una sola vez, se revisa que bajó completo).
#   5. Arma el cerebro (Python, en .venv) y la app Piloto.app (scripts/install.sh).
#   6. Corre el revisor (doctor) y te dice qué sigue.
#
# Opciones con variables de entorno:
#   MODULO_PILOTO_TAMANO=base   modelo de Whisper más chico y rápido (148 MB) en vez de small (466 MB)
#   PILOTO_SIGNING=stable       firma la app con una identidad local fija, para que macOS
#                               no vuelva a pedir permisos cada vez que la recompilas
#                               (por defecto: adhoc, la firma simple)
#
# No usa sudo y no instala nada fuera de Homebrew, este repo y
# ~/Library/Application Support/Piloto/brain.json (la ruta del cerebro, nunca llaves).
set -euo pipefail
cd "$(dirname "$0")"
RAIZ="$(pwd)"

MODELO="${MODULO_PILOTO_TAMANO:-small}"
URL="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-${MODELO}.bin"
CARPETA_MODELOS="$RAIZ/modelos"
ARCHIVO="$CARPETA_MODELOS/ggml-${MODELO}.bin"

ok()    { printf "  ✓ %s\n" "$1"; }
nota()  { printf "  … %s\n" "$1"; }
aviso() { printf "  ! %s\n" "$1"; }
falla() { printf "\n  ✗ %s\n" "$1" >&2; exit 1; }
paso()  { printf "\n== %s\n" "$1"; }

# Tamaño exacto y huella SHA-256 oficiales de cada modelo, para saber que bajó completo.
case "$MODELO" in
  small) BYTES=487601967; SHA=1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b ;;
  base)  BYTES=147951465; SHA=60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe ;;
  *)     falla "MODULO_PILOTO_TAMANO solo puede ser small o base (pusiste «${MODELO}»)." ;;
esac

modelo_completo() {
  [ -f "$1" ] || return 1
  [ "$(stat -f%z "$1")" = "$BYTES" ] || return 1
  [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$SHA" ]
}

echo "Módulo Piloto · instalando"

# ------------------------------------------------------------------ 1. la Mac
paso "Tu Mac"
[ "$(uname -s)" = "Darwin" ] || falla "Módulo Piloto solo funciona en Mac."
VERSION_MAC="$(sw_vers -productVersion)"
[ "${VERSION_MAC%%.*}" -ge 14 ] || falla "Módulo Piloto necesita macOS 14 o más nuevo (esta Mac tiene ${VERSION_MAC}). Actualiza macOS en Ajustes del Sistema > General > Actualización de software."
ok "macOS ${VERSION_MAC}"
if [ "$(uname -m)" != "arm64" ]; then
  aviso "Esta Mac no tiene chip Apple (M1 o más nuevo). Se probó en Macs con chip Apple; en Intel puede ir lento o no funcionar."
fi

# ------------------------------------------------------------------ 2. herramientas
paso "Herramientas"
if ! xcode-select -p >/dev/null 2>&1 || ! command -v swift >/dev/null 2>&1; then
  falla "Faltan las herramientas de Apple (Command Line Tools). Corre:  xcode-select --install
    Acepta la ventana que aparece, espera a que termine y vuelve a correr ./instalar.sh"
fi
ok "Herramientas de Apple (Command Line Tools)"

if ! command -v brew >/dev/null 2>&1; then
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if [ -x "$b" ]; then eval "$("$b" shellenv)"; break; fi
  done
fi
command -v brew >/dev/null 2>&1 || falla "Falta Homebrew. Instálalo siguiendo las instrucciones de https://brew.sh y vuelve a correr ./instalar.sh"
ok "Homebrew"

if ! command -v uv >/dev/null 2>&1; then
  nota "instalando uv (prepara Python para el cerebro)"
  brew install uv
fi
ok "uv"

if ! command -v whisper-server >/dev/null 2>&1; then
  nota "instalando Whisper (whisper-cpp: tu voz se convierte en texto dentro de tu Mac)"
  brew install whisper-cpp
fi
command -v whisper-server >/dev/null 2>&1 || falla "Se instaló whisper-cpp pero no aparece whisper-server. Corre: brew reinstall whisper-cpp"
ok "Whisper (whisper-server)"

# ------------------------------------------------------------------ 3. modelo de voz
paso "Modelo de Whisper en español (${MODELO})"
mkdir -p "$CARPETA_MODELOS"
if ! modelo_completo "$ARCHIVO"; then
  [ -f "$ARCHIVO" ] && nota "el modelo que había está incompleto o dañado; lo bajo otra vez"
  nota "bajando ggml-${MODELO}.bin (gratis, una sola vez)"
  rm -f "$ARCHIVO" "$ARCHIVO.part"
  curl -L --fail --retry 3 --progress-bar -o "$ARCHIVO.part" "$URL" \
    || falla "No se pudo bajar el modelo. Revisa tu internet y vuelve a correr ./instalar.sh"
  if ! modelo_completo "$ARCHIVO.part"; then
    rm -f "$ARCHIVO.part"
    falla "El modelo bajó incompleto o dañado. Vuelve a correr ./instalar.sh"
  fi
  mv "$ARCHIVO.part" "$ARCHIVO"
fi
ok "modelos/ggml-${MODELO}.bin"

# ------------------------------------------------------------------ 4. Claude
paso "Claude"
if command -v claude >/dev/null 2>&1; then
  ok "Claude Code está instalado (no hace falta llave)"
elif [ -n "${ANTHROPIC_API_KEY:-}" ]; then
  ok "Hay una llave ANTHROPIC_API_KEY en tu terminal (no se muestra)"
else
  aviso "No encontré Claude Code ni una llave ANTHROPIC_API_KEY. Sin una de las dos, Piloto no puede pensar."
  aviso "Instala Claude Code desde https://claude.com/claude-code y entra con tu cuenta."
fi

# ------------------------------------------------------------------ 5. cerebro y app
paso "Cerebro (Python) y Piloto.app"
PILOTO_SIGNING="${PILOTO_SIGNING:-adhoc}" ./scripts/install.sh
ok "Piloto.app lista en app/build/Piloto.app"

# ------------------------------------------------------------------ 6. revisión
paso "Revisión (doctor)"
if ! ./.venv/bin/python -m piloto.cli doctor --stt whisper-local --stt-language es; then
  aviso "El revisor encontró algo pendiente (arriba dice qué). Es normal antes de dar los permisos."
fi

cat <<FIN

Listo. Lo que sigue:

  1. Prende Whisper (déjalo corriendo en una ventana de Terminal):
       make whisper
  2. Abre la app:
       open app/build/Piloto.app
  3. La primera vez tu Mac te pide permisos. Dale que sí a los cuatro, en
     Ajustes del Sistema > Privacidad y seguridad:
       Grabación de pantalla, Accesibilidad, Micrófono y Monitoreo de entrada.
  4. Mantén apretada la tecla Option de la derecha, habla y suelta.

  Si algo no funciona:  make doctor
FIN
