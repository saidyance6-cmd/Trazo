#!/usr/bin/env bash
# Instala Trazo para tu usuario en Linux, sin sudo.   ./instalar.sh   |   ./instalar.sh --quitar
set -euo pipefail
aqui="$(cd "$(dirname "$0")" && pwd)"
datos="${XDG_DATA_HOME:-$HOME/.local/share}"
dest="$datos/trazo"
lanzador="$datos/applications/trazo.desktop"
icono="$datos/icons/hicolor/scalable/apps/trazo.svg"

if [ "${1:-}" = "--quitar" ]; then
    rm -rf "$dest/app" "$dest/venv"
    rm -f "$lanzador" "$icono"
    echo "Trazo desinstalado. Tus apuntes, ajustes e historial no se borraron."
    exit 0
fi

command -v python3 >/dev/null || { echo "Falta Python 3.10 o más nuevo."; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Se necesita Python 3.10 o más nuevo."; exit 1; }

py="$(command -v python3)"
if "$py" -c 'import PySide6.QtPdf, PySide6.QtSvg, numpy' 2>/dev/null && { "$py" -c 'import pikepdf' 2>/dev/null || command -v qpdf >/dev/null; }; then
    echo "Uso las bibliotecas que ya tienes instaladas."
else
    echo "Descargo las bibliotecas que faltan (unos cientos de MB)..."
    mkdir -p "$dest"
    "$py" -m venv "$dest/venv" || { echo "Falta el módulo venv (en Debian/Ubuntu: sudo apt install python3-venv)."; exit 1; }
    py="$dest/venv/bin/python"
    "$py" -m pip install --quiet "PySide6>=6.7" "numpy>=1.26" "pikepdf>=9"
fi

rm -rf "$dest/app"
mkdir -p "$dest/app" "$(dirname "$lanzador")" "$(dirname "$icono")"
cp -r "$aqui/trazo" "$aqui/iniciar.py" "$dest/app/"
cp "$aqui/trazo/trazo.svg" "$icono"
cat > "$lanzador" <<FIN
[Desktop Entry]
Type=Application
Name=Trazo
Comment=Apuntes a mano sobre PDF
Exec="$py" "$dest/app/iniciar.py" %f
Icon=$icono
Categories=Office;
StartupWMClass=trazo
FIN
command -v update-desktop-database >/dev/null && update-desktop-database "$datos/applications" 2>/dev/null || true
echo "Listo: busca Trazo en tu menú de aplicaciones."
