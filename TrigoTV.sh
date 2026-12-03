#!/usr/bin/env bash
# Abre TrigoTV en Linux (Ubuntu, Debian, Linux Mint, Raspberry Pi OS).
# La primera vez prepara Python y las librerías (solo una vez, tarda unos minutos y necesita internet).
#   Uso:  ./TrigoTV.sh        (o doble clic › «Ejecutar»)
cd "$(dirname "$(readlink -f "$0")")"

if [[ ! -x .venv/bin/python ]]; then
    bash herramientas/instalar_dependencias.sh --desde-trigotv || exit 1
fi

# Carpeta de una versión anterior (archivos sueltos): se ordena sola una vez
if [[ -e iniciar_trigotv.bat || -e kiosko_app.py ]]; then
    .venv/bin/python herramientas/ordenar_carpeta.py || read -rp "Pulsa Intro para seguir…" _
fi

nohup .venv/bin/python app/kiosko_app.py "$@" >/dev/null 2>&1 &
disown
