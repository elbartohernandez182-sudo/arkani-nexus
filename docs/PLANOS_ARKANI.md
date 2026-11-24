# PLANOS DE ARKANI · cómo se enseña, se gradúa y se despliega un cerebro
**Versión 29 oct 2026 (00:30) · motor actual: Arkani alpha5-1 · en curso: alpha5.2 · código de alpha6 listo**

Este documento es para que el proyecto **no dependa de una sola conversación**. Si empiezas una nueva con Claude,
adjunta este archivo y di "seguimos desde los PLANOS".

---

## 1. La idea en una línea
Un modelo base abierto (**Qwen2.5-Coder 14B**) + un **adaptador LoRA** propio que aprende de **maestros** (modelos más
grandes) y de **lecciones** nuestras → se exporta a GGUF (~9 GB) → **solo se queda de motor si gana el examen**.
El conocimiento grande NO vive en el modelo: vive en la **biblioteca fractal** (Chroma + bge-m3) y el modelo aprende a
**buscar y usar herramientas**.

## 2. Mapa de piezas (todo en el servidor `cesar-B550M-K`)
| Pieza | Dónde | Para qué |
|---|---|---|
| Arkani Web (chat) | `NEXUS-LANG/arkani_web.py` · puerto 8081 | Interfaz v6.1; API de módulos `/api/modulo/chat` |
| Cerebro (bucle de herramientas) | `NEXUS-LANG/arkani_cerebro.py` | Pregunta → modelo → herramienta → respuesta con fuente |
| Guardia de herramientas | `NEXUS-LANG/guardia_herramientas.py` | Saludos, cuentas y "escribe código" sin herramientas |
| Herramientas | `arkani_habilidades.py` + `arkani_estudio.py` + `arkani_negocios.py` | memoria, web, archivos, estado, ARTE, VISUAL, MedGemma, mercado |
| Biblioteca fractal | `digestion_fractal.py` · `memoria_fractal/` | Digerir libros/docs y buscarlos (bibliotecario) |
| Lecciones | `memoria_fractal/destilacion/*.jsonl` | `dataset_codigo`, `entrenamiento_mini`, `dataset_honestidad`, `herramientas_alpha5` |
| Maestros nocturnos | `ciclo_maestros.sh` (crontab 1:00) → `cosecha_codigo.py`, `cosecha_destilacion.py` | Generan lecciones nuevas |
| Entrenamiento | `entrenar_alpha1.py` (venv-entrenamiento) | QLoRA 4 bits, ≤80 % VRAM, guardia de GPU, protección nan |
| Examen de herramientas | `examen_herramientas.py` | 22 herramientas · 5 sin herramienta · 11 honestidad |
| Graduación | `graduacion.py` | Programación (3 rondas) + bibliotecas + identidad + herramientas |
| Despliegue | `desplegar_generacion.sh` | Pone una generación como `arkani:latest` (con respaldo) |
| Identidad del motor | `modelos/campeon.json` · `motor_dickman.py` | Quién es el motor y comprobarlo |
| M2M | `memoria_fractal/m2m/arkani_v2.dict` (huella `ef190e8d`) · `fractal4.py` | Comprimir mensajes Alpha↔Beta (−71 %) |

## 3. El ciclo completo (lo que hace cada lanzador)
1. **Material**: se juntan lecciones balanceadas (herramientas ≈ 6 %, contesta-directo, código, repaso, honestidad x3).
   Las preguntas EXACTAS del examen nunca entran (examen justo).
2. **GPU exclusiva**: se apaga `arkani-estudio`, Arkani Web y modelos de Ollama; se pausa el crontab (`#ALPHAxx#`).
3. **Examen previo** (~13 min) → **entrenamiento** (pasos de 16 ejemplos, pausa 1 s, ≤80 % VRAM).
   - Guardia de GPU: si otro programa usa >2.5 GB de VRAM, se pausa.
   - Protección nan: ejemplo nan no se aprende; paso nan se descarta; pesos inválidos → se detiene sin guardar.
   - Punto de guardado cada 50 pasos (`progreso.json`) para `--continuar`.
4. **Exportar**: LoRA → GGUF → fusión con la base → Q4_K_M (~9 GB) → `ollama create arkani-alphaX`.
5. **Graduación** contra el campeón. Se gradúa SOLO si:
   herramientas ≥ 80 % y no peor que el campeón · sin-herramienta 5/5 · honestidad ≥ 10/11 ·
   programación ≥ 95 % del campeón · identidad ≥ 3/4 · conocimiento no empeora.
6. Si gana → `desplegar_generacion.sh` (respaldo `arkani-antes-…:respaldo`). Si no → el campeón sigue.
7. Al final: crontab restaurado, Arkani Web y estudio encendidos, veredicto en `~/ALPHAxx_RESULTADO.txt`.

## 4. Reglas de oro (aprendidas a la mala)
- **Nadie usa la GPU mientras entrena** (ComfyUI de Memo → nan en el paso 420; dos noches perdidas).
- **Swap de 32 GB** activo (el 14B toca ~26 GB de RAM al cargar). Cerrar Firefox en el servidor.
- **`ciclo_maestros.sh` se pausa** durante el entrenamiento (el lanzador lo hace solo).
- **Cada generación sale de una corrida corta encima de la anterior** (`--desde-lora`), no de 21 h desde cero:
  conserva lo aprendido (5.0 desde cero perdió programación; 5.1 encima de alpha4 la mejoró).
- **Nunca** subir a GitHub: `.llave`, `.clave`, `.secreto`, `omniroute.env`, DICOM, bases, modelos (`git_seguro.sh`).
- `arkani_v1.dict` tiene frases del SERAM: **no** va a Betas. `arkani_v2.dict` sí.
- MedGemma = borrador para el médico, nunca diagnóstico. ARTE/VISUAL no editan imágenes clínicas.

## 5. Comandos de bolsillo
```
# ¿qué motor hay?
python3 /opt/arkani/NEXUS/NEXUS-LANG/motor_dickman.py | head -3
# ¿va vivo el entrenamiento X?
pgrep -af "lanzar_alpha|entrenar_alpha1|graduacion"
# avance
grep -E "paso |GUARDIA|❌|NACIÓ|GRADÚA" /opt/arkani/NEXUS/modelos/arkani-alpha5-2.log | tail -3
# GPU
cat /sys/class/drm/card*/device/gpu_busy_percent; awk '{printf "VRAM %.1f GB\n",$1/2^30}' /sys/class/drm/card*/device/mem_info_vram_used
# examen de herramientas (modelo solo / sistema con guardia)
cd /opt/arkani/NEXUS/NEXUS-LANG && python3 examen_herramientas.py --modelos arkani:latest [--con-guardia]
# regresar al motor anterior (el script de despliegue imprime el comando exacto)
ollama cp arkani-antes-alpha5-2:respaldo arkani:latest && arkani reiniciar
```
**Si se va la luz entrenando** (existe `modelos/<generación>/progreso.json`): repetir la línea de
`entrenar_alpha1.py` del lanzador agregando `--continuar`, y después `graduacion.py --candidato <generación>`.

## 6. Historial de generaciones
| Gen | Cómo | Resultado clave |
|---|---|---|
| alpha3 | desde cero | campeón hasta 23 oct |
| alpha4 | desde cero | 22/30 tareas · herramientas 13/22 · honestidad 8/11 |
| alpha5 | desde cero, 30k ejemplos, 21 h | más herramientas (17) y honestidad (10) pero perdió programación y llamaba herramientas para "hola" → no se graduó |
| **alpha5.1** | 2 h encima de alpha4, material balanceado | **24/30 tareas · 19/22 herramientas · 11/11 honestidad** · con guardia 5/5 → **MOTOR desde 28 oct** |
| alpha5.2 | 3 h encima de 5.1, herramientas visibles con plantilla de **Hugging Face**, lr 5e-5 | ❌ 2/22 herramientas, 18/30 tareas: la plantilla de entrenamiento no era la de Ollama y el aprendizaje fue muy fuerte → descartado |
| alpha5.3 | encima de 5.1 con la plantilla **exacta de Ollama** (`parche_plantilla_ollama.py`), lr 2e-5, código con generar_imagen visible | en prueba |

## 7. Plano de alpha5.2 (en curso)
- **Problema**: el modelo entrenaba sin ver la lista de herramientas; en el chat sí la ve → tendía a usarlas.
- **Solución**: `parche_alpha52.py` (`--esquemas`) arma cada ejemplo marcado con 4 herramientas visibles (la correcta + 3),
  plantilla oficial de Qwen2.5. Material: llamadas, "contesta directo" x2, mitad del código y 200 de repaso **con**
  herramientas visibles. `--seq 768` (las herramientas ocupan ~300 tokens).
- **Lanzar**: `nohup setsid bash lanzar_alpha52.sh > /opt/arkani/NEXUS/modelos/lanzar_alpha52.log 2>&1 &`
- **Meta**: graduarse contra alpha5.1 sin la ayuda de la guardia.

## 8. Plano de alpha6 — código listo en `alpha6_completo.zip` (orden exacto en su `LEEME_ALPHA6.txt`)
**Hardware**: B550M K → 16+16 (A1/B1) + 32+32 (A2/B2) = **96 GB** DDR4 misma velocidad. GPU RX 9060 XT 16 GB se queda.
1. **Maestro nuevo con el Vigía** (§8b): probar y aprobar p. ej. Qwen 3.8 27B (~18 GB en Ollama, corre en GPU+RAM: lento para
   chat, perfecto de noche). `parche_ciclo_maestros.py` agrega 2 h/noche de cosecha con ese maestro (los otros siguen).
   Esperar ≥ 500 lecciones suyas (ideal 2,000+) en `dataset_destilacion.jsonl` (campo `"maestro"`).
2. **Puerta M2M del Alpha** (`nexus_m2m.py`, servicio `arkani-m2m`, puerto 8110): un Beta manda
   `Fractal4({"v":1,"p":pregunta,"ctx":[…],"n":3})` con `X-Nodo`/`X-Llave` (llave `beta_<nombre>` en `modulos.json`);
   el Alpha responde con su cerebro completo `{"v":1,"r":respuesta,"f":[fuentes],"h":[herramientas],"m":motor,"t":seg}`.
   Todo comprimido con `arkani_v2.dict` (cabecera AK + huella). Funciona con CUALQUIER motor (no requiere alpha6).
3. **alpha6** (`lanzar_alpha6.sh` + `preparar_alpha6.py`): corrida encima del CAMPEÓN (lee `campeon.json`) con
   lecciones del maestro nuevo (hasta 3,000) + material de 5.2 (herramientas visibles) + 300 respuestas M2M breves.
   `--seq 1024` (OJO: la longitud la limita la **VRAM**, no la RAM; si hay "out of memory" → `SEQ=768`). La RAM nueva
   sirve para que el 14B cargue sin swap y para que el maestro 27B corra de noche. Mismo examen y reglas.
4. **Betas** (`parche_mini.py`, `preparar_beta.py`, `lanzar_beta.sh`, `examen_beta.py`, `armar_kit_beta.sh`):
   arkani-beta = Qwen3-1.7B (~1 GB) que contesta lo simple y llama `preguntar_alpha` para lo complejo (medicina,
   código largo, biblioteca, datos actuales). Examen: ≥ 8/10 simples directo y ≥ 8/10 complejas al Alpha.
   Kit por persona (`~/kit_beta_dail.zip`): modelo GGUF + `chat_beta.py` + `beta_m2m.py` + `fractal4.py` +
   `arkani_v2.dict` + su `.llave`. En la laptop: Ollama + `pip install zstandard` + `ollama create` + `python chat_beta.py`.
5. **Bibliotecario perfecto** (siguiente): reordenador de resultados, mejores fragmentos, citar siempre, más bibliotecas.
6. **Después (más usuarios)**: NVIDIA DGX Spark → mismos planos, modelos más grandes rápidos; módulos sin cambios.

**Probado sin GPU (en el entorno de Claude)**: puerta M2M ↔ cliente Beta de punta a punta (compresión, llave,
rechazo 403), material de alpha6 y del Beta, parches sobre copias reales de tus scripts. **No probado**: entrenar
alpha6/Beta en tu GPU, el 27B real, la descarga del GGUF del Beta y la laptop de Dail.

## 8b. Vigía de modelos (evolución con permiso) — `vigia_modelos.py`
Reemplaza a la "evolución agresiva": Arkani vigila, **informa y pregunta**; nada se baja ni cambia solo.
- **Cada lunes 9:31** (crontab, solo internet): revisa en Hugging Face lo nuevo de Qwen, DeepSeek, Gemma, Mistral,
  Phi, Llama, GPT-OSS, GLM, Granite y Nemotron; filtra licencia (✅ comercial / ⚠ revisar / ⛔ no comercial) y si cabe
  en el servidor (GPU / GPU+RAM / MoE / no cabe). Escribe `~/VIGIA_REPORTE.md` y avisa en el escritorio.
- **Tú decides**: `vigia_modelos.py --probar ETIQUETA` (baja de Ollama y lo examina como maestro contra el actual con el
  examen de programación real) → `--aprobar ETIQUETA` (queda en `modelos/maestro.env`; `ciclo_maestros.sh` lo lee) o
  `--ignorar ID`. `--estado` muestra el maestro actual.
- El Vigía elige **maestros**, nunca el **motor**: el motor solo cambia cuando una generación aprende de ellos y gana
  la graduación.
- Con la RAM nueva: `bash instalar_vigia.sh` otra vez (detecta la RAM y ajusta qué "cabe").

## 9. Lo que NO funciona (para no repetirlo)
- Entrenar con una plantilla distinta a la de Ollama (alpha5.2): el modelo se confunde. Siempre `_prompt_ollama`.
- Ollama esconde `<tool_call>` (token especial) en nuestros GGUF: las llamadas llegan como JSON en texto. El cerebro
  ya las lee (parser tolerante); no hace falta que sean "nativas".
- Fusionar pesos de modelos de familias distintas (MedGemma + Qwen + Wan 2.2): imposible → destilar y usar como herramienta.
- Meter el diccionario zstd "dentro" del modelo como idioma interno: el modelo ve ruido.
- Que más RAM haga rápido un modelo grande en chat: la velocidad la pone la VRAM. La RAM sirve para cargar maestros y entrenar sin swap.
- Que más RAM permita ejemplos más largos al entrenar: eso lo limita la VRAM (`--seq`).
- Modelos "abliterated" como cerebro: quitan negativas y bajan calidad; Arkani atiende pacientes y primos.

## 10. Recuperación (si hubiera que reinstalar el servidor)
`alpha6_completo.zip/parches_base/` trae todos los parches. Orden sobre los scripts originales:
`parche_alpha5.py` (con `examen_herramientas.py` en NEXUS-LANG) → `parche_nan.py` → `parche_guardia.py` → `parche_alpha51.py` → `parche_parser.py`
→ `parche_guardia_cerebro.py` → `parche_alpha52.py` → `parche_plantilla_ollama.py` → `instalar_vigia.sh`. Cada uno respalda y verifica que compile;
si dice "Ya estaba aplicado", se salta. Los modelos y adaptadores (`modelos/arkani-alpha*/lora`) van en el respaldo del Toshiba.
