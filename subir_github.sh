#!/usr/bin/env bash
# subir_github.sh — sube el avance a GitHub SIN llaves, bitácoras, modelos ni datos.
#   bash subir_github.sh --revisar        muestra qué subiría y si encuentra secretos (no sube nada)
#   bash subir_github.sh "mensaje"        sube (se detiene si encuentra cualquier secreto)
set -u
cd /opt/arkani/NEXUS || exit 1
MARCA="# --- seguridad ARKANI (24 nov 2026) ---"
if ! grep -qF "$MARCA" .gitignore 2>/dev/null; then cat >> .gitignore <<'G'

# --- seguridad ARKANI (24 nov 2026) ---
*.llave
*.llave.*
**/llaves/
**/llaves_publicas.json
*.env
*.antes_llave
.arkani_token
**/.arkani_token
.llave
memoria_permanente/llave*
memoria_fractal/
modelos/
consciencia/bitacora/
consciencia/diario/
consciencia/examenes/
*.bin
*.dict
*.nxf
*.nxf4
*.sqlite3
*.db
*.parquet
G
echo "✔ .gitignore reforzado"; fi
MARCA2="# --- seguridad ARKANI v2: entornos, librerías y llaves de módulos ---"
if ! grep -qF "$MARCA2" .gitignore; then cat >> .gitignore <<'G'

# --- seguridad ARKANI v2: entornos, librerías y llaves de módulos ---
**/venv*/
**/site-packages/
**/node_modules/
**/__pycache__/
**/.arkani_modulo.json
**/modulos.json
biblioteca/
memoria_permanente/bibliotecas_*/
**/descargas_tmp/
backups/
*.ckpt
*.pth
*.onnx
*.mp4
*.wav
*.zip
*.tgz
G
echo "✔ .gitignore v2 (entornos, librerías, llaves de módulos)"; fi
# lo que ya estaba subido y no debe estar: se saca del repositorio (el archivo se queda en el disco)
SENSIBLES=$(git ls-files | grep -E '(\.llave|llave_nexus|\.env$|\.arkani_token|/llaves/|^memoria_fractal/|^modelos/|^consciencia/(bitacora|diario|examenes)/|\.(db|sqlite3|bin|dict|nxf4?)$|\.arkani_modulo\.json$|(^|/)modulos\.json$|/venv[^/]*/|/site-packages/|^biblioteca/)')
if [ -n "$SENSIBLES" ]; then echo "⚠ Estaban subidos y se sacarán del repo (se quedan en tu disco):"; echo "$SENSIBLES" | head -30 | sed 's/^/   /'
  [ "${1:-}" != "--revisar" ] && echo "$SENSIBLES" | tr '\n' '\0' | xargs -0 git rm -r --cached --quiet --ignore-unmatch; fi
[ -f "$HOME/Descargas/PLANOS_ARKANI.md" ] && mkdir -p docs && cp "$HOME/Descargas/PLANOS_ARKANI.md" docs/PLANOS_ARKANI.md
git add -A
SECRETOS=$(git diff --cached -U0 -- . ':(exclude)*test_seguridad_m2m.py*' ':(exclude)subir_github.sh' | grep -E '^\+' | grep -nE 'AIza[0-9A-Za-z_-]{20,}|ghp_[0-9A-Za-z]{20,}|github_pat_|sk-[A-Za-z0-9]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY|api_key"\s*:\s*"[^"]{8,}' | cut -c1-120)
echo "Cambios a subir, por carpeta (archivos):"
git diff --cached --name-only | awk -F/ '{print ($2==""?$1:$1"/"$2)}' | sort | uniq -c | sort -rn | head -25 | sed 's/^/   /'
git diff --cached --shortstat
if [ -n "$SECRETOS" ]; then echo "✖ ALTO: hay secretos en lo que se subiría (no subo nada):"; echo "$SECRETOS" | sed -E 's/(AIza|ghp_|sk-)[0-9A-Za-z_-]+/\1…OCULTO/g; s/("api_key"\s*:\s*")[^"]+/\1…OCULTO/' | head
  echo "   Archivos:"; git diff --cached --name-only -G 'AIza[0-9A-Za-z_-]{20,}|ghp_[0-9A-Za-z]{20,}|api_key"\s*:\s*"[^"]{8,}' -- . ':(exclude)*test_seguridad_m2m.py*' ':(exclude)subir_github.sh' | sed 's/^/     /' | head; git reset -q; exit 1; fi
if [ "${1:-}" = "--revisar" ]; then git reset -q; echo "✔ Revisión: sin secretos detectados. Para subir: bash subir_github.sh \"mensaje\""; exit 0; fi
git commit -q -m "${1:-Avance ARKANI}" && git push origin HEAD && echo "✅ Subido a GitHub"
