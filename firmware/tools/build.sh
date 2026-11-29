#!/bin/sh
# Compila (e, se pedido, grava) o firmware das placas com o arduino-cli.
#
# O arduino-cli só compila os arquivos da pasta do sketch, então este script monta uma pasta plana
# (build/sketch) juntando app/, hal/ e core/. A pasta build/ não vai para o git.
#
# Uso:
#   tools/build.sh                         compila
#   tools/build.sh upload /dev/ttyACM0     compila e grava na porta indicada
#   CORE_DIR=/outro/core tools/build.sh    usa outro core (só para teste local)
set -eu
cd "$(dirname "$0")/.."

FQBN="esp32:esp32:esp32c6:CDCOnBoot=cdc"
CORE_DIR="${CORE_DIR:-core}"

rm -rf build/sketch
mkdir -p build/sketch
cp app/app.ino build/sketch/sketch.ino
cp app/config.h build/sketch/
cp hal/*.h hal/*.c hal/*.cpp build/sketch/
cp "$CORE_DIR"/*.h "$CORE_DIR"/*.c build/sketch/

# Versão gravada no nó (aparece no boot e no comando `info`): commit curto, com "-dirty" se há
# alteração não commitada. Fora de um repositório git fica "desconhecida".
FW_GIT="$(git describe --always --dirty 2>/dev/null || echo desconhecida)"
# So letras, numeros, '-' e '.' entram no -D (nada de espaco ou aspas na linha de comando).
FW_GIT="$(printf '%s' "$FW_GIT" | tr -c 'A-Za-z0-9.-' '_')"

arduino-cli compile --fqbn "$FQBN" \
    --build-property "compiler.cpp.extra_flags=-DFW_GIT_RAW=$FW_GIT" \
    --output-dir build/out build/sketch

if [ "${1:-}" = "upload" ]; then
    arduino-cli upload --fqbn "$FQBN" -p "${2:?informe a porta, ex.: /dev/ttyACM0}" --input-dir build/out build/sketch
fi
