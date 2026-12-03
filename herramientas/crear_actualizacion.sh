#!/usr/bin/env bash
# Crea una actualización en una carpeta nueva: actualizaciones/<fecha> - <qué cambia>/ (con el .ttu y CAMBIOS.txt).
#   Uso:  ./herramientas/crear_actualizacion.sh ["qué cambia"] [usuario/repositorio de GitHub]
cd "$(dirname "$(readlink -f "$0")")/.."
PY=python3; [[ -x .venv/bin/python ]] && PY=.venv/bin/python
NOTAS="${1:-}"
[[ -z "$NOTAS" ]] && read -rp "¿Qué cambia en esta versión? " NOTAS
if [[ -n "${2:-}" ]]; then
    "$PY" app/crear_actualizacion.py --notas "$NOTAS" --github "$2"
else
    "$PY" app/crear_actualizacion.py --notas "$NOTAS"
fi
