#!/usr/bin/env bash
# construir_sandbox_blender.sh — crea la imagen Docker "arkani-sandbox-blender" con TU Blender portable.
#   bash construir_sandbox_blender.sh --revisar   (solo revisa)
#   bash construir_sandbox_blender.sh             (construye; ~5 min, solo CPU y disco: se puede mientras entrena)
set -e
B=${BLENDER_DIR:-/home/cesar/NEXUS/NEXUS-WORLD/Blender}
AQUI=$(cd "$(dirname "$0")" && pwd)
echo "📁 Blender: $B"
[ -x "$B/blender" ] || { echo "❌ No encuentro $B/blender (usa BLENDER_DIR=/ruta bash $0)"; exit 1; }
VER=$(ls -1d "$B"/[0-9]*.[0-9]* 2>/dev/null | head -1 | xargs -n1 basename)
[ -n "$VER" ] || { echo "❌ No encuentro la carpeta de versión (ej. 5.2) dentro de $B"; exit 1; }
echo "🔎 Versión: $VER · $("$B/blender" -b --factory-startup --version 2>/dev/null | head -1)"
docker info >/dev/null 2>&1 && echo "✅ Docker responde" || { echo "❌ Docker no responde para este usuario"; exit 1; }
[ "$1" = "--revisar" ] && { echo "✔ Revisión terminada (no se construyó nada)."; exit 0; }
CTX=$(mktemp -d /tmp/ctx_blender.XXXX)
echo "📦 Preparando contexto (sin la carpeta objetos)…"
cp -a "$B/blender" "$B/lib" "$CTX/" && cp -a "$B/$VER" "$CTX/VERSION_DIR"
cp "$AQUI/arnes.py" "$CTX/"
sed "s#/opt/blender/VERSION_DIR#/opt/blender/$VER#" "$AQUI/Dockerfile" > "$CTX/Dockerfile"
docker build -t arkani-sandbox-blender "$CTX"
rm -rf "$CTX"
echo "✅ Imagen arkani-sandbox-blender lista. Prueba: python3 probar_sandbox.py"
