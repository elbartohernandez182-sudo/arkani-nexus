#!/bin/bash
# instalar_acceso_directo.sh — crea el icono de escritorio de NEXUS-RAD.
# Se corre UNA sola vez. Despues de esto, doble-click en el icono arranca
# el servidor y abre el visor, como cualquier programa normal.

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
chmod +x "$DIR/iniciar_nexus_rad.sh"

LANZADOR="$DIR/NEXUS-RAD.desktop"

cat > "$LANZADOR" <<EOF
[Desktop Entry]
Type=Application
Name=NEXUS-RAD
Comment=Expediente + Worklist PACS + Visor DICOM
Exec=${DIR}/iniciar_nexus_rad.sh
Icon=${DIR}/static/icono_nexus_rad.png
Terminal=false
Categories=Medical;Science;
EOF

chmod +x "$LANZADOR"

# Marca el .desktop como confiable (si no, GNOME/Nautilus lo bloquean la
# primera vez con un candado hasta que le des "Permitir lanzamiento").
command -v gio >/dev/null 2>&1 && gio set "$LANZADOR" metadata::trusted true 2>/dev/null

# Copiarlo al Escritorio real del usuario.
ESCRITORIO="$HOME/Desktop"
[ -d "$ESCRITORIO" ] || ESCRITORIO="$HOME/Escritorio"
if [ -d "$ESCRITORIO" ]; then
    cp "$LANZADOR" "$ESCRITORIO/"
    chmod +x "$ESCRITORIO/NEXUS-RAD.desktop"
    command -v gio >/dev/null 2>&1 && gio set "$ESCRITORIO/NEXUS-RAD.desktop" metadata::trusted true 2>/dev/null
    echo "Icono copiado a: $ESCRITORIO/NEXUS-RAD.desktop"
else
    echo "AVISO: no encontre carpeta Desktop/Escritorio, revisa \$HOME manualmente."
fi

# Tambien lo instala en el menu de aplicaciones del sistema (para buscarlo
# como cualquier otro programa instalado, no solo desde el escritorio).
MENU_DIR="$HOME/.local/share/applications"
mkdir -p "$MENU_DIR"
cp "$LANZADOR" "$MENU_DIR/"
echo "Tambien instalado en el menu de aplicaciones."

echo ""
echo "Listo. Si el icono del Escritorio aparece con un candado la primera"
echo "vez, dale click derecho -> 'Permitir lanzamiento' (solo una vez)."
