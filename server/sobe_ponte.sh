#!/usr/bin/env bash
# Sobe a ponte para um ensaio: acha o N01 pelo endereço, impede a suspensão do notebook e guarda o
# registro em ~/testes/AAAA-MM-DD-ensaio.log. Uso (da raiz do repositório):  server/sobe_ponte.sh
# Variável opcional: N01_MAC (padrão 10:51:DB:1C:51:80). Grava no banco definido em server/.env.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
N01="${N01_MAC:-10:51:DB:1C:51:80}"
PORTA=$(ls /dev/serial/by-id/*"$N01"* 2>/dev/null | head -n 1)
if [ -z "$PORTA" ]; then
  echo "O N01 ($N01) não está no USB. Plugue o N01 (o N02 fica fora do computador) e tente de novo." >&2
  exit 1
fi
mkdir -p "$HOME/testes"
LOG="$HOME/testes/$(date -I)-ensaio.log"
echo "porta: $PORTA"
echo "registro: $LOG   (Ctrl-C para parar)"
systemd-inhibit --what=sleep:idle:handle-lid-switch --why="ensaio da ponte" \
  venv/bin/python -m server.bridge --porta "$PORTA" 2>&1 | tee -a "$LOG"
