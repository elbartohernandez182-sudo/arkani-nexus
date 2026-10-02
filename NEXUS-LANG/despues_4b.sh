#!/usr/bin/env bash
# Espera al entrenamiento del 4B; si salió bien lo registra; al final enciende Arkani
N=/opt/arkani/NEXUS; M=$N/modelos; VE=$N/venv-entrenamiento/bin; OUT=$M/arkani-mini-4b; LOG=$M/entrena_4b.log
exec >>"$M/despues_4b.log" 2>&1
echo "═══ $(date '+%F %T') esperando al entrenamiento del 4B ═══"
while pgrep -f "arkani-mini-4b" | grep -qv $$; do sleep 60; done
if grep -q "Nota antes" "$LOG" && [ -d "$OUT/fusionado" ]; then
  echo "═══ $(date '+%F %T') 4B OK → convirtiendo ═══"
  "$VE/python" "$M/llama.cpp/convert_hf_to_gguf.py" "$OUT/fusionado" --outtype q8_0 --outfile "$OUT/tmp.gguf" \
    && echo YES | "$VE/gguf-new-metadata" --remove-metadata tokenizer.chat_template "$OUT/tmp.gguf" "$OUT/arkani-mini-4b.gguf" && rm -f "$OUT/tmp.gguf"
  sed 's/arkani-mini-limpio.gguf/arkani-mini-4b.gguf/; s/arkani-mini-q8_0.gguf/arkani-mini-4b.gguf/' "$M/arkani-mini/Modelfile.gguf" > "$OUT/Modelfile.gguf"
  cd "$OUT" && ollama create arkani-mini-4b:latest -f Modelfile.gguf && ollama run arkani-mini-4b:latest "hola, quien eres y que sabes hacer?"
  ollama stop arkani-mini-4b:latest
else
  echo "═══ $(date '+%F %T') ❌ el 4B no terminó bien (revisar entrena_4b.log) ═══"
fi
echo "═══ $(date '+%F %T') encendiendo Arkani ═══"
cd "$N" && ./arrancar_arkani.sh
echo "═══ FIN ═══"
