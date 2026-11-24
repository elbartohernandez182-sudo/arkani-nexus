#!/bin/bash
# Repara el repo de /opt/arkani/NEXUS: "archivo de objeto .git/objects/... está vacío"
# (pasa cuando git se interrumpe a medio escribir: apagón, disco lleno, matar un proceso).
# No toca tus archivos de trabajo; respalda .git antes; recupera lo dañado desde GitHub (ff52bb15).
set -euo pipefail
cd /opt/arkani/NEXUS
[ -d .git ] || { echo "No hay .git aquí"; exit 1; }
F=/opt/arkani/respaldo_git_$(date +%Y%m%d_%H%M).tgz
echo "1) Respaldo de .git → $F"
tar czf "$F" .git
echo "2) Objetos vacíos:"
find .git/objects -type f -empty -print -delete | sed 's/^/   borrado /'
echo "3) Bajando de GitHub lo que falte…"
git fetch origin || echo "⚠ fetch falló (¿sin red/credenciales?)"
echo "4) Revisión:"
if git fsck --no-dangling 2>&1 | tee /tmp/fsck.txt | grep -qiE 'error|missing|corrupt|broken'; then
  echo "⚠ Aún hay daños (ver /tmp/fsck.txt). Mándamelo; tus archivos NO se tocaron."
else
  git status -sb | head -5
  echo GIT_OK
fi
