#!/usr/bin/env bash
# Gen2: intenta Qwen3-4B; si la GPU falla, entrena Qwen3-1.7B (probado). Luego registra y enciende Arkani.
set -u
N=/opt/arkani/NEXUS; L=$N/NEXUS-LANG; M=$N/modelos; VE=$N/venv-entrenamiento/bin; OUT=$M/arkani-mini2
exec >>"$M/noche_gen2.log" 2>&1
paso() { echo; echo "═══ $(date '+%F %T') · $* ═══"; }
liberar() { pkill -f arkani_web.py; sleep 5; for m in $(ollama ps | awk 'NR>1{print $1}'); do ollama stop "$m"; done; sleep 5; ollama ps; }
paso "Reanudando (v2): liberando la GPU"
liberar
cd "$L"
paso "4/6 Intento A: Qwen3-4B"
if ! "$VE/python" entrenar_arkani_mini.py --base Qwen/Qwen3-4B --salida "$OUT" --lote 1 --acumular 16; then
  paso "4/6 Intento B: el 4B falló en la GPU → Qwen3-1.7B (probado)"
  liberar
  "$VE/python" entrenar_arkani_mini.py --base Qwen/Qwen3-1.7B --salida "$OUT" --lote 2 --acumular 8 \
    || { echo "❌ falló también el 1.7B"; cd "$N" && ./arrancar_arkani.sh; exit 1; }
fi
paso "5/6 Convirtiendo a GGUF"
"$VE/python" "$M/llama.cpp/convert_hf_to_gguf.py" "$OUT/fusionado" --outtype q8_0 --outfile "$OUT/arkani-mini2-q8_0.gguf" \
  && echo YES | "$VE/gguf-new-metadata" --remove-metadata tokenizer.chat_template "$OUT/arkani-mini2-q8_0.gguf" "$OUT/arkani-mini2.gguf" \
  && rm -f "$OUT/arkani-mini2-q8_0.gguf"
paso "6/6 Registrando arkani-mini2"
sed 's/arkani-mini-limpio.gguf/arkani-mini2.gguf/; s/arkani-mini-q8_0.gguf/arkani-mini2.gguf/' "$M/arkani-mini/Modelfile.gguf" > "$OUT/Modelfile.gguf"
cd "$OUT" && ollama create arkani-mini2:latest -f Modelfile.gguf && ollama run arkani-mini2:latest "hola, quien eres y que sabes hacer?"
ollama stop arkani-mini2:latest
paso "Encendiendo Arkani de nuevo"
cd "$N" && ./arrancar_arkani.sh
paso "FIN"
