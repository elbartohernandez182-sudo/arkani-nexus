#!/usr/bin/env bash
# noche_gen2.sh — SEGUNDA GENERACIÓN de arkani-mini, toda la noche, sin intervención
#   1) DeepSeek (3er maestro) cosecha preguntas y respuestas de la memoria fractal
#   2) Se arma el libro de texto: qwen3 + DeepSeek + lo que TÚ aprobaste + fractal + identidad
#   3) El alumno Qwen3-4B estudia en la GPU (examen antes y después)
#   4) Se convierte a GGUF y se registra en Ollama como arkani-mini2 (arkani-mini v0.1 no se toca)
# Bitácora: /opt/arkani/NEXUS/modelos/noche_gen2.log
set -u
N=/opt/arkani/NEXUS
L=$N/NEXUS-LANG
M=$N/modelos
VE=$N/venv-entrenamiento/bin
OUT=$M/arkani-mini2
LOG=$M/noche_gen2.log
exec >>"$LOG" 2>&1
paso() { echo; echo "═══ $(date '+%F %T') · $* ═══"; }

cd "$L" && source venv/bin/activate

paso "1/6 Descargando maestro DeepSeek (deepseek-r1:14b, ~9 GB)"
ollama pull deepseek-r1:14b || { echo "❌ No se pudo descargar DeepSeek; sigo solo con lo cosechado"; }

paso "2/6 DeepSeek cosecha (máximo 4 horas)"
if ollama list | grep -q "deepseek-r1:14b"; then
  ARKANI_MAESTRO_TEXTO=deepseek-r1:14b python3 cosecha_destilacion.py --horas 4 --solo-texto
fi
ollama stop deepseek-r1:14b 2>/dev/null

paso "3/6 Preparando el libro de texto"
python3 preparar_dataset_mini.py || { echo "❌ falló la preparación"; exit 1; }

paso "4/6 Entrenando arkani-mini2 (Qwen3-4B) en la GPU"
"$VE/python" entrenar_arkani_mini.py --base Qwen/Qwen3-4B --salida "$OUT" --lote 1 --acumular 16 \
  || { echo "❌ falló el entrenamiento"; exit 1; }

paso "5/6 Convirtiendo a GGUF"
"$VE/python" "$M/llama.cpp/convert_hf_to_gguf.py" "$OUT/fusionado" --outtype q8_0 --outfile "$OUT/arkani-mini2-q8_0.gguf" \
  || { echo "❌ falló la conversión"; exit 1; }
echo YES | "$VE/gguf-new-metadata" --remove-metadata tokenizer.chat_template "$OUT/arkani-mini2-q8_0.gguf" "$OUT/arkani-mini2.gguf" \
  && rm -f "$OUT/arkani-mini2-q8_0.gguf"

paso "6/6 Registrando en Ollama como arkani-mini2"
cat > "$OUT/Modelfile.gguf" <<'EOF'
FROM ./arkani-mini2.gguf
TEMPLATE """{{ if .System }}<|im_start|>system
{{ .System }}<|im_end|>
{{ end }}{{ if .Prompt }}<|im_start|>user
{{ .Prompt }}<|im_end|>
{{ end }}<|im_start|>assistant
<think>

</think>

"""
SYSTEM """Eres ARKANI mini, asistente del Protocolo Wardenclyffe (ARKANI NEXUS). Respondes en español, claro y preciso. Si no sabes algo, lo dices; nunca inventas datos."""
PARAMETER stop "<|im_end|>"
PARAMETER stop "<|im_start|>"
PARAMETER temperature 0.3
PARAMETER repeat_penalty 1.15
PARAMETER num_ctx 4096
EOF
cd "$OUT" && ollama create arkani-mini2:latest -f Modelfile.gguf
echo "Prueba:"; ollama run arkani-mini2:latest "hola, quien eres y que sabes hacer?"
ollama stop arkani-mini2:latest 2>/dev/null
paso "FIN — revisa $OUT/reporte_examen.json"
