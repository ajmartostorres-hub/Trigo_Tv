#!/usr/bin/env bash
# ==================================================================
#  TrigoTV - Instala lo necesario para usarlo en Linux sin compilar
#  (Ubuntu, Debian, Linux Mint, Raspberry Pi OS). Lo llama solo
#  TrigoTV.sh la primera vez.
#
#   1. Paquetes del sistema (Python, tkinter, icono de la bandeja)
#   2. Entorno propio en la carpeta .venv
#   3. Librerías de herramientas/requisitos.txt
#   4. Navegador para la descarga de Raíces
#   5. Acceso en el menú de aplicaciones
# ==================================================================
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
RAIZ="$(pwd)"
DESDE_TRIGOTV=0; [[ "${1:-}" == "--desde-trigotv" ]] && DESDE_TRIGOTV=1
fallo() { echo; echo "  *** $1"; [[ -t 0 ]] && read -rp "Pulsa Intro para salir…" _; exit 1; }

echo
echo " ==============================================="
echo "  TrigoTV - Instalación de dependencias (Linux)"
echo " ==============================================="

echo; echo "[1/5] Paquetes del sistema…"
PAQ="python3 python3-venv python3-pip python3-tk python3-gi gir1.2-ayatanaappindicator3-0.1"
falta=""
for p in $PAQ; do dpkg -s "$p" >/dev/null 2>&1 || falta="$falta $p"; done
if [[ -n "$falta" ]]; then
    echo "  Faltan:$falta (se piden permisos de administrador)"
    sudo apt-get update -q && sudo apt-get install -y $falta || \
        echo "  AVISO: no se ha podido instalar todo; se sigue (el icono de la bandeja puede verse en modo básico)."
fi
python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" || \
    fallo "Hace falta Python 3.10 o superior (actualiza el sistema)."
python3 -c "import tkinter" 2>/dev/null || fallo "Falta tkinter: sudo apt install python3-tk"

echo; echo "[2/5] Preparando el entorno .venv…"
# --system-site-packages: así se ven tkinter y gi (icono de la bandeja), que vienen del sistema
[[ -x .venv/bin/python ]] || python3 -m venv --system-site-packages .venv || fallo "No se pudo crear .venv"
VPY=".venv/bin/python"

echo; echo "[3/5] Instalando librerías (playwright, pystray, openpyxl, pillow, keyring, pdfplumber…)"
"$VPY" -m pip install --upgrade pip -q --disable-pip-version-check || fallo "Sin conexión a internet (o un proxy bloquea pypi.org)."
grep -v -i '^pyinstaller' herramientas/requisitos.txt > /tmp/trigotv_req.txt      # pyinstaller solo hace falta para compilar
"$VPY" -m pip install -r /tmp/trigotv_req.txt --disable-pip-version-check || fallo "No se han podido descargar las librerías."
"$VPY" -c "import playwright, pystray, openpyxl, PIL, keyring, tkinter" || fallo "Algo ha fallado (mira los mensajes de arriba)."

echo; echo "[4/5] Navegador para Raíces…"
if command -v google-chrome >/dev/null || command -v chromium >/dev/null || command -v chromium-browser >/dev/null; then
    echo "  Hay Chrome/Chromium: se usará ese."
else
    "$VPY" -m playwright install --with-deps chromium || \
        echo "  AVISO: no se pudo instalar el navegador. Instala Chromium: sudo apt install chromium (en Raspberry Pi: chromium-browser)"
fi

echo; echo "[5/5] Acceso en el menú de aplicaciones…"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/trigotv.desktop" <<EOD
[Desktop Entry]
Type=Application
Name=TrigoTV
Comment=Tablón informativo y parte de guardias
Exec=$RAIZ/TrigoTV.sh
Icon=$RAIZ/app/icono.png
Terminal=false
Categories=Education;
EOD
chmod +x TrigoTV.sh herramientas/*.sh 2>/dev/null

echo
echo " ==============================================="
echo "  LISTO. Para abrir TrigoTV: ./TrigoTV.sh"
echo "  (o búscalo como «TrigoTV» en el menú)"
echo " ==============================================="
[[ $DESDE_TRIGOTV == 1 ]] && exit 0
read -rp "¿Abrir TrigoTV ahora? [S/n] " r
[[ "${r,,}" == n* ]] || ./TrigoTV.sh
