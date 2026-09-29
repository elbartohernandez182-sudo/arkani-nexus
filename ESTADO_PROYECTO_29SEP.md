# ARKANI NEXUS — Estado del Proyecto (29 sep 2026)

## Visión
Arkani = cerebro local y soberano. Motor híbrido: qwen3 (razona) + MedGemma (ojos médicos)
+ memoria fractal (conocimiento que viaja y pesa poco) + arkani-mini (alumno destilado).
Usuarios: Alpha (César) · Managers (primos: WORLD, RAD, CAR, OFFICE) · Beta (asistente ligero).
Regla de oro: todo aprendizaje y todo cambio pasa por una aduana (fidelidad, pruebas, aprobación Alpha, git).

## ✅ FUNCIONANDO (verificado en el servidor)
- qwen3:14b (arkani:latest v6.1) 100% GPU · bge-m3 · respaldo arkani-qwen25
- Chat con herramientas: memoria, leer/listar archivos, NEXUS-RAD, almacén, estado_sistema
- Memoria fractal: 231 conceptos (digestión v3.2) · ciclo nocturno 1 am (cron) · dataset v3: 232 ejemplos
- Taller: módulos nuevos (Docker + pytest) y CAMBIOS a archivos (diff + aprobación + commit)
  · 1 habilidad aprobada (volumen elipsoidal) · 1 cambio aplicado (arkani_finetune_v2 try/except)
- NEXUS-RAD en el servidor (servicio systemd, puerto 8090), worklist, visor, reportes PDF,
  "Redactar con Arkani", token de solo lectura para Arkani
- NEXUS-OFFICE genera Word/Excel/PowerPoint · SAM conectado al Taller
- Almacén Fractal v3 (Merkle, dedup, versiones, M2M) · configurar_equipo.sh aplicado
- MedGemma 1.5 4B: texto (medgemma:4b) y VISIÓN (medgemma-vision:4b) vía Ollama
  (archivos en /opt/arkani/NEXUS/modelos/medgemma: gguf + mmproj-F16.gguf)
- PyTorch 2.13 + ROCm 10 VE LA GPU: RX 9060 XT (venv /opt/arkani/NEXUS/venv-entrenamiento)
  + transformers, peft, datasets, accelerate · prueba bf16: 0.89 s

## ⏳ PENDIENTE (próximo paquete, orden)
1. Segunda lectura MedGemma en NEXUS-RAD: contexto DICOM automático (plano/secuencia/región),
   cortes sagital + coronal, PROHIBIDO concluir "normal", siempre "requiere verificación"
   (prueba mostró: sin contexto dijo "axial"; con contexto dijo "normal" en paciente con escoliosis)
2. Cosecha nocturna de destilación (qwen3 + MedGemma generan material con aduana)
3. Entrenamiento arkani-mini en GPU: duerme modelos (ollama stop), entrena LoRA, examen fijo, despierta
4. Re-pedir cambio de cabecera Hardware en arkani_finetune_v2.py (la propuesta vieja quedó desfasada)

## 📋 DESPUÉS
- Auditoría autogen/ (fn_* viejos a habilidades con pruebas o a legado/)
- PROBAR del editor en Docker (hoy ejecuta dentro del servidor web)
- Visor: líneas de localización y datos sobrepuestos (como Weasis)
- Cuentas Alpha/Manager/Beta · Arkani en celular (Tailscale) · avatar en NEXUS-WORLD (Unity)
- Instalador portátil (setup) con modelo chico + memoria exportada
- Deduplicar fragmentos repetidos entre fuentes en la memoria
- ngrok (error JSON al arrancar), IP .29 fija en arrancar_arkani.sh, updater 404 (repo privado)

## Notas técnicas
- Para entrenar: `ollama stop arkani:latest` y `ollama stop medgemma-vision:4b` (VRAM llena si no)
- Ollama no descarga de hf.co (redirect bloqueado): descargar con curl -L y `ollama create`
- Comandos: uno por uno, sin pegar salidas en la terminal
