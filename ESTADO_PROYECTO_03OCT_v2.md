# ARKANI NEXUS — Estado del Proyecto (3 oct 2026 · v2, mañana)

> Para continuar: sube este archivo y escribe
> **"seguimos con el estado del 3 de octubre v2: motor principal"**.
> (La instalación del Beta va en otra conversación con ESTADO_BETA_03OCT.md.)

## Visión y bases del proyecto
Arkani = cerebro local y soberano, regla del **Bibliotecario Perfecto**. Bases: **digerir/destilar,
aprender, ser consciente de sus propios archivos, autoprogramarse (con taller y aprobación Alpha) y evolucionar**.
Objetivo del motor: **destilar desde motores tradicionales (maestros) para enseñar a un cerebro nuevo (Arkani)**,
ligero y eficiente, que sea el mejor programador posible en la GPU del servidor.

**Equipo:** César (Alpha) + Claude (capitán): Arkani y NEXUS-RAD (Bartuan lo llevará a su hospital) ·
Dail: NEXUS-WORLD (y Beta 1) · Antuan: SAM · Bartuan: NEXUS-OFFICE · Memo: NEXUS-CAR.

## Servidor
cesar-B550M-K · Ryzen 9 5900XT · RX 9060 XT 16 GB · 32 GB DDR4 · Linux Mint 22.3 · Tailscale 100.90.11.69 ·
GitHub privado (solo código). PyTorch 2.13 + ROCm 10 en GPU (venv-entrenamiento), llama.cpp para GGUF.

## ✅ Funcionando
- Chat Arkani (qwen3:14b) con herramientas, buscar_web + fuentes médicas citadas, lo_aprendido, consultar memoria.
- Conversaciones (nueva, fijar, renombrar, compartir, borrar, 🧠 Aprender/🧹 Desaprender, `olvida:`), Mi Arkani.
- Cuentas v4 (Alpha/Manager), editor y explorador por módulo con respaldo, 💬 EQUIPO con @arkani, accesos directos.
- Taller (Docker) + 2 habilidades aprobadas (volumen elipsoidal, índice de Evans) + 6 radiológicas por revisar.
- NEXUS-RAD (8090), NEXUS-PACK v3, Office básico.
- **Memoria fractal: 2,942 conceptos** (SERAM en digestión, sigue cada noche 1 am).
- **Destilación: 5,021 pares de enseñanza** (qwen3 1,434 + DeepSeek 227 + ~3,360 nuevos del SERAM);
  conceptos cosechados 1,720 de 2,942. MedGemma: 12 descripciones (2 aprobadas para visión).
- Alumnos: arkani-mini (1.7B), arkani-mini2 (1.7B), arkani-mini-4b (examen 0.768).
- **Maestros disponibles:** qwen3:14b, deepseek-r1:14b, **qwen2.5-coder:14b** (código), **llama3.1:8b** (Meta, general),
  medgemma:4b / medgemma-vision:4b (medicina), bge-m3 (embeddings). También qwen2.5-coder:7b (lo usa Dail).
- Kit Beta listo en USB (DICKMAN) + INSTRUCCIONES_ARKANI_BETA.txt para Dail.

## 🎯 Plan del motor principal (sesión de hoy)
1. **Examen de alumnos base:** 10 tareas reales de programación con pruebas en el sandbox
   (qwen3:14b vs qwen2.5-coder:14b; opcional llama3.1:8b). Gana el que más resuelva → alumno base.
2. **Cosecha multi-maestro** (variedad, sin duplicados): qwen3 + DeepSeek + qwen2.5-coder (programación) +
   Llama (general) + MedGemma sobre fragmentos del SERAM (con aduana). Terminar los 1,222 conceptos pendientes.
3. **Prueba de entrenamiento del alumno grande:** 14B en 4 bits (QLoRA) en la RX 9060 XT; si ROCm no lo permite, 8B.
4. **Examen antes/después** y comparación con qwen3:14b. Si gana → se vuelve el motor del Alpha (arkani:latest).
5. **Agente programador con lecciones** (Reflexion + rama por tarea + aprobación) sobre el nuevo motor.
6. Imágenes en el chat (MedGemma + menú ＋), NEXUS-RAD Unidad Médica, base NEXUS-OFFICE.

## Calibraciones acordadas
- Los pesos de familias distintas (Qwen/Gemma/Llama/DeepSeek) NO se fusionan; se **destila** (maestros enseñan a un alumno).
  Los duplicados se quitan en el material de enseñanza.
- Llama: revisar licencia antes de distribuir un alumno a usuarios Beta 2.
- Entrenar 70B no cabe; 14B solo en 4 bits (a probar). RAM ≠ VRAM.
- MedGemma: apoyo, nunca diagnóstico. SERAM solo en el Alpha.
- Claude no trabaja entre mensajes: paquetes uno por uno, probados. Dos conversaciones en paralelo
  (Alpha y Beta): el Alpha manda los cambios de código; actualizar estados al cerrar cada sesión.

## Pendientes menores
- arkani_nexus_beta.tar.gz pesó 2.3 GB: revisar qué archivo grande se coló en NEXUS-LANG.
- Aprobar habilidades radiológicas (revisar TI-RADS con 1 punto).
- Nueva conversación por usuario; ngrok en el arranque (falla, desactivar si no se usa).

## Comandos útiles
```bash
cd /opt/arkani/NEXUS/NEXUS-LANG && source venv/bin/activate
python3 cosecha_destilacion.py --estado      # material de enseñanza
python3 digestion_fractal.py --estado        # memoria
python3 arkani_taller.py --lista             # propuestas
ollama list                                  # maestros y alumnos
```
