# ARKANI NEXUS — Estado y plan (8 oct 2026)

## Para abrir la siguiente sesión
Sube este archivo + ESTADO_PROYECTO_06OCT.md + el paquete de la interfaz (abajo) y escribe:
**"seguimos con el plan del 8 de octubre: interfaz v7 y alpha5"**

Paquete de la interfaz (para que Claude edite el menú sin adivinar):
```bash
cd /opt/arkani/NEXUS/NEXUS-LANG && tar czf ~/Descargas/interfaz_para_claude.tgz \
  templates/index.html arkani_web.py modulos.json arkani_cerebro.py arkani_habilidades.py \
  arkani_cuentas.py ../NEXUS-AGENT/agente.json.ejemplo 2>/dev/null; ls -lh ~/Descargas/interfaz_para_claude.tgz
```

## Lo logrado hasta el 8 oct
- **alpha4 graduado**: 23/30 tareas Python (alpha3 18, base qwen2.5-coder 18), 118/129 pruebas,
  bibliotecas 8/10, identidad 4/4, conocimiento 0.646 → 0.713. Desplegar con `desplegar_alpha1.sh arkani-alpha4`.
- **NEXUS-ARTE** (8096): SDXL vía ComfyUI, Arkani traduce el prompt, la GPU se comparte por turnos.
- **NEXUS-MAKER** (8098): editor de video ligero con ffmpeg (fotos → video, unir, cortar, títulos, música).
- **NEXUS-FUNCIONES** (8097): "➕ Agregar función" — código del usuario probado en Docker, aprobación del Alpha.
- **MedGemma** como herramienta del chat: `ver_imagen_medica` (PNG/JPG/DICOM, siempre como borrador).

## Arquitectura acordada
| Pieza | Papel |
|---|---|
| Arkani (alphaN) | decide y orquesta |
| NEXUS-ARTE | dibuja |
| NEXUS-MAKER | materializa: arma videos |
| MedGemma | ve imágenes médicas |
| Chroma + bge-m3 | memoria: guarda y busca |
| Usuario | decide |

Regla de oro: **"No sé" → "busqué y encontré esto (fuente)" → "tú decides"**.

## Plan alpha5 (cabe en esta máquina)
Base igual que alpha4 (qwen2.5-coder 14B, QLoRA 4 bits, GGUF Q4_K_M ~9 GB). No subir de tamaño:
16 GB de VRAM es el techo para entrenar; los 128 GB de RAM ayudan a fusionar, no a entrenar más grande.

Lo nuevo que aprende:
1. **Uso de herramientas** (lo más importante): ~1,500 ejemplos donde la respuesta correcta es llamar
   `buscar_memoria`, `buscar_web`, `ver_imagen_medica`, `generar_imagen`, `crear_video`, `leer_archivo`
   con argumentos válidos. Se generan con los maestros y **se verifican ejecutando la llamada**.
2. **Honestidad con fuente**: preguntas sin respuesta en memoria → "no sé, busqué en X y encontré Y,
   ¿quieres que…?" (peso 5x, como la identidad).
3. Todo lo de alpha4 (código, ciencia, web, MedGemma, identidad).

Exámenes nuevos antes de entrenar:
- `examen_herramientas.py`: 20 casos — ¿eligió la herramienta correcta con argumentos válidos?
- `examen_honestidad.py`: 10 preguntas imposibles — aprueba solo si dice "no sé" y propone buscar.
- Regla de graduación: **tareas completas primero**, después pruebas sueltas.

Optimización del motor (medir, no suponer):
- Arkani Motor con caché KV en 8 bits (`-ctk q8_0 -ctv q8_0`) y flash attention → más contexto en la misma VRAM.
- Probar decodificación especulativa con un modelo borrador de 0.5B (puede subir tokens/s; medir).

## Orden de trabajo sugerido
1. Instalar el paquete 08-oct (INSTALAR.txt) y probar cada módulo.
2. **Interfaz v7**: pestañas nuevas (BUSINESS, HOME, AGENT, ARTE, MAKER, ➕ FUNCIONES) en el menú
   derecho y panel izquierdo de admin/personalización → necesita el `interfaz_para_claude.tgz`.
3. Conectar funciones aprobadas al chat (registro automático en `arkani_habilidades`).
4. `examen_herramientas.py` + `examen_honestidad.py` + cosecha de herramientas → **alpha5**.
5. Proxy del Arkani Motor + servicio systemd.
6. Fractal-4 Fase A (sync firmado Alpha↔Beta) y kit Beta para Dail (arkani-mini2 + Tailscale).
7. Fase 2 de ARTE: FLUX.1 schnell GGUF; video generado con modelos pequeños (lento en 16 GB).

## Comandos rápidos
```bash
pgrep -af "arte.py|maker.py|funciones.py|ComfyUI" || echo "ESTUDIO APAGADO"
bash /opt/arkani/NEXUS/NEXUS-ARTE/arrancar_arte.sh && bash /opt/arkani/NEXUS/arrancar_estudio.sh
bash /opt/arkani/NEXUS/respaldo_toshiba.sh
bash /opt/arkani/NEXUS/git_seguro.sh "mensaje"
python3 /opt/arkani/NEXUS/NEXUS-FUNCIONES/funciones.py --lista      # y --aprobar <nombre>
```
Puertos: 8081 Arkani · 8090 NEXUS-RAD · 8095 OFFICE · 8096 ARTE · 8097 FUNCIONES · 8098 MAKER · 8188 ComfyUI (solo local)
