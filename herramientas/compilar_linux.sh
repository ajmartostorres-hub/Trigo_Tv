#!/usr/bin/env bash
# ==================================================================
#  Compila TrigoTV para Linux y genera el paquete .deb
#  (Ubuntu/Debian/Linux Mint, 64 bits).
#
#  Antes, una sola vez:
#    sudo apt install python3-venv python3-tk python3-gi \
#         gir1.2-ayatanaappindicator3-0.1 binutils dpkg-dev
#
#  Uso:   ./herramientas/compilar_linux.sh
#  Resultado: dist/trigotv_<versión>_<arquitectura>.deb
#  Instalar:  sudo apt install ./dist/trigotv_*.deb
# ==================================================================
set -euo pipefail
cd "$(dirname "$0")/.."          # la carpeta trigotv (este script está en herramientas/)

VERSION="${VERSION:-1.0.0}"
ARQ="$(dpkg --print-architecture)"
PAQUETE="trigotv"
DESTINO="dist/${PAQUETE}_${VERSION}_${ARQ}.deb"

if [[ "${SALTAR_COMPILACION:-0}" != "1" ]]; then
    echo "[1/3] Entorno virtual (con acceso a tkinter y gi del sistema)…"
    [[ -d .venv ]] || python3 -m venv --system-site-packages .venv
    # shellcheck disable=SC1091
    source .venv/bin/activate
    python -m pip install --upgrade pip
    python -m pip install -r herramientas/requisitos.txt
    python -c "import tkinter" || { echo "Falta tkinter: sudo apt install python3-tk"; exit 1; }
    python -c "import gi" 2>/dev/null || echo "AVISO: sin python3-gi el icono de la bandeja usará el modo básico (Xorg)."

    echo "[2/3] Compilando con PyInstaller…"
    pyinstaller --noconfirm --clean --distpath dist --workpath build herramientas/TrigoTV.spec
fi
[[ -x dist/TrigoTV/TrigoTV ]] || { echo "No existe dist/TrigoTV/TrigoTV"; exit 1; }

echo "[3/3] Empaquetando ${DESTINO}…"
RAIZ="$(mktemp -d)"
trap 'rm -rf "$RAIZ"' EXIT
chmod 755 "$RAIZ"

install -d "$RAIZ/DEBIAN" "$RAIZ/opt/$PAQUETE" "$RAIZ/usr/bin" \
           "$RAIZ/usr/share/applications"
cp -a dist/TrigoTV/. "$RAIZ/opt/$PAQUETE/"
ln -s "/opt/$PAQUETE/TrigoTV" "$RAIZ/usr/bin/$PAQUETE"
for t in 16 24 32 48 64 128 256 512; do          # icono del menú de aplicaciones en cada tamaño
    install -d "$RAIZ/usr/share/icons/hicolor/${t}x${t}/apps"
    install -m 644 "app/iconos/trigotv_${t}.png" "$RAIZ/usr/share/icons/hicolor/${t}x${t}/apps/$PAQUETE.png"
done

cat > "$RAIZ/usr/share/applications/$PAQUETE.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=TrigoTV
GenericName=Tablón informativo
Comment=Eventos de Raíces y noticias del IES Felipe Trigo en pantallas y en la web
Exec=/usr/bin/$PAQUETE
Icon=$PAQUETE
Terminal=false
Categories=Education;Network;
StartupNotify=false
EOF

TAM_KB="$(du -sk "$RAIZ/opt" | cut -f1)"
cat > "$RAIZ/DEBIAN/control" <<EOF
Package: $PAQUETE
Version: $VERSION
Section: education
Priority: optional
Architecture: $ARQ
Installed-Size: $TAM_KB
Maintainer: IES Felipe Trigo <informatica@iesfelipetrigo.local>
Depends: libgtk-3-0 | libgtk-3-0t64, xdg-utils
Recommends: google-chrome-stable | chromium | chromium-browser, gnome-keyring, gir1.2-ayatanaappindicator3-0.1 | gir1.2-appindicator3-0.1
Description: TrigoTV, tablón informativo del IES Felipe Trigo (Móstoles)
 Descarga periódicamente la agenda de Raíces y las noticias del centro y
 las muestra en pantallas y en una web con inicio de sesión.
 Se configura una sola vez con las credenciales de Raíces, arranca solo al
 encender el ordenador y se controla desde el icono de la bandeja del sistema.
EOF

cat > "$RAIZ/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
exit 0
EOF

cat > "$RAIZ/DEBIAN/prerm" <<'EOF'
#!/bin/sh
# Cierra TrigoTV si está en marcha antes de actualizar o desinstalar
pkill -f /opt/trigotv/TrigoTV 2>/dev/null || true
exit 0
EOF

cat > "$RAIZ/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if [ "$1" = "purge" ]; then
    # Quita el autoarranque de todos los usuarios (sus datos en ~/.local/share/trigotv se conservan)
    for d in /home/*/.config/autostart /root/.config/autostart; do
        rm -f "$d/trigotv.desktop" 2>/dev/null || true
    done
fi
exit 0
EOF
chmod 755 "$RAIZ/DEBIAN/postinst" "$RAIZ/DEBIAN/prerm" "$RAIZ/DEBIAN/postrm"

mkdir -p dist
dpkg-deb --build --root-owner-group "$RAIZ" "$DESTINO"
echo
echo "LISTO: $DESTINO"
echo "Instalar con:  sudo apt install ./$DESTINO"
