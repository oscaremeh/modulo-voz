#!/bin/bash
# Módulo Voz · instalación en un paso (solo Mac).
set -euo pipefail
cd "$(dirname "$0")"

MODELO="${MODULO_VOZ_TAMANO:-small}"   # small (466 MB, mejor español) o base (148 MB, más rápido)
URL="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-${MODELO}.bin"

ok()   { printf "  ✓ %s\n" "$1"; }
falla(){ printf "  ✗ %s\n" "$1"; exit 1; }

# Tamaño exacto y huella SHA-256 oficiales de cada modelo, para saber que bajó completo.
case "$MODELO" in
  small) BYTES=487601967; SHA=1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b ;;
  base)  BYTES=147951465; SHA=60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe ;;
  *)     falla "MODULO_VOZ_TAMANO solo puede ser small o base (pusiste «${MODELO}»)." ;;
esac
ARCHIVO="modelos/ggml-${MODELO}.bin"

modelo_completo() {
  [ -f "$1" ] || return 1
  [ "$(stat -f%z "$1")" = "$BYTES" ] || return 1
  [ "$(shasum -a 256 "$1" | cut -d' ' -f1)" = "$SHA" ]
}

echo "Módulo Voz · instalando"

[ "$(uname)" = "Darwin" ] || falla "Módulo Voz solo funciona en Mac."
command -v python3 >/dev/null || falla "Falta python3. Corre: xcode-select --install"
command -v claude  >/dev/null || falla "Falta Claude Code. Instálalo desde https://claude.com/claude-code y entra con tu cuenta."
ok "Claude Code"

if ! command -v swiftc >/dev/null; then
  falla "Faltan las herramientas de Apple. Corre: xcode-select --install y vuelve a correr ./instalar.sh"
fi

if ! command -v whisper-cli >/dev/null && [ ! -x /opt/homebrew/bin/whisper-cli ]; then
  command -v brew >/dev/null || falla "Falta Homebrew (https://brew.sh) para instalar Whisper."
  echo "  … instalando Whisper (gratis, corre en tu Mac)"
  brew install whisper-cpp
fi
ok "Whisper"

mkdir -p modelos
if ! modelo_completo "$ARCHIVO"; then
  [ -f "$ARCHIVO" ] && echo "  … el modelo que había está incompleto o dañado; lo bajo otra vez"
  echo "  … bajando el modelo de voz «${MODELO}» (gratis, una sola vez)"
  rm -f "$ARCHIVO" "$ARCHIVO.part"
  curl -L --fail --retry 3 --progress-bar -o "$ARCHIVO.part" "$URL" \
    || falla "No se pudo bajar el modelo. Revisa tu internet y vuelve a correr ./instalar.sh"
  if ! modelo_completo "$ARCHIVO.part"; then
    rm -f "$ARCHIVO.part"
    falla "El modelo bajó incompleto o dañado. Vuelve a correr ./instalar.sh"
  fi
  mv "$ARCHIVO.part" "$ARCHIVO"
fi
ok "Modelo de voz (${MODELO})"

mkdir -p mac/bin
swiftc -O mac/tecla.swift -o mac/bin/tecla
swiftc -O mac/ventanita.swift -o mac/bin/ventanita
ok "Tecla para hablar y ventanita"

echo
python3 voz.py --revisar --sin-permisos
echo
echo "Listo. Arráncalo con:  python3 voz.py"
echo "La primera vez tu Mac te pide permiso de Micrófono y de Accesibilidad: dale que sí."
