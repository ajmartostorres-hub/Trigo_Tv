#!/usr/bin/env bash
# Publicar una actualización de TrigoTV. Sin nada: abre la ventana «Publicar TrigoTV».
# Sin ventana:  ./herramientas/publicar.sh "qué cambia"   (carpeta en actualizaciones/, código a GitHub y .ttu en Releases)
cd "$(dirname "$(readlink -f "$0")")/.."
PY=python3; [[ -x .venv/bin/python ]] && PY=.venv/bin/python
if [[ -z "${1:-}" && -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]] && "$PY" -c "import tkinter" 2>/dev/null; then
  exec "$PY" herramientas/publicar_app.py
fi
NOTAS="${1:-}"
[[ "$NOTAS" == "--consola" ]] && NOTAS=""
[[ -z "$NOTAS" ]] && read -rp "¿Qué cambia en esta versión? " NOTAS
[[ -z "$NOTAS" ]] && { echo "Hay que escribir qué cambia."; exit 1; }
"$PY" app/crear_actualizacion.py --notas "$NOTAS" --git --github auto
