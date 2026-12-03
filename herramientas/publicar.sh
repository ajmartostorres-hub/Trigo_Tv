#!/usr/bin/env bash
# Publicar una actualización de TrigoTV: carpeta nueva en actualizaciones/ con el .ttu, código a GitHub
# (git add, commit y push) y el .ttu en Releases.   Uso: ./herramientas/publicar.sh ["qué cambia"]
cd "$(dirname "$(readlink -f "$0")")/.."
PY=python3; [[ -x .venv/bin/python ]] && PY=.venv/bin/python
NOTAS="${1:-}"
[[ -z "$NOTAS" ]] && read -rp "¿Qué cambia en esta versión? " NOTAS
[[ -z "$NOTAS" ]] && { echo "Hay que escribir qué cambia."; exit 1; }
"$PY" app/crear_actualizacion.py --notas "$NOTAS" --git --github auto
