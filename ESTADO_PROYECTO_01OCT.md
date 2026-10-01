# ARKANI NEXUS — Estado del Proyecto (1 oct 2026)

> Para continuar en una conversación nueva: sube este archivo y di "seguimos con el estado del 1 de octubre".

## Visión
Arkani = cerebro local y soberano. **Motor híbrido**: maestros grandes en el servidor Alpha
(qwen3, MedGemma, DeepSeek) + **memoria fractal** (conocimiento verificado que viaja y pesa poco)
+ **arkani-mini** (alumno destilado, ligero, para PCs/celulares de usuarios Beta).
Regla de oro: todo aprendizaje y todo cambio pasa por una **aduana** (fidelidad, pruebas, aprobación Alpha, git).

**Equipo:** César (Alpha, Constructor) + Claude (capitán/copiloto): Arkani y NEXUS-RAD ·
Dail: NEXUS-WORLD · Antuan: SAM · Bartuan: NEXUS-OFFICE (y llevará NEXUS-RAD a su hospital) · Memo: NEXUS-CAR.
**Niveles:** Alpha (todo) · Managers (sus módulos) · Beta (asistente personal ligero).

## Servidor
cesar-B550M-K · Ryzen 9 5900XT (16 núcleos/32 hilos) · RX 9060 XT 16 GB · 32 GB DDR4 · Linux Mint 22.3
Tarjeta madre Gigabyte B550M K: 1 sola ranura x16 (no admite 2a GPU), 4 ranuras DDR4 (hasta 128 GB).
LAN 192.168.100.49 · Tailscale 100.90.11.69 · GitHub privado elbartohernandez182-sudo/arkani-nexus

## ✅ Funcionando
- **Chat Arkani (qwen3:14b, 100% GPU)** con herramientas: memoria, leer/listar archivos, NEXUS-RAD,
  almacén, estado_sistema, **buscar_web (Wikipedia + DuckDuckGo, con 📚 Fuentes)**, lo_aprendido.
- **Conversaciones:** nueva conversación, fijar, renombrar, compartir, borrar con palomitas,
  **🧠 Aprender / 🧹 Desaprender**, `olvida: tema` real.
- **Mi Arkani:** tono de color, letra, tamaño, menús visibles, personalidad.
- **Memoria fractal:** 526 conceptos (libros + código NEXUS-RAD) · ciclo nocturno 1 am (cron).
- **Taller:** módulos nuevos (Docker+pytest) y cambios a archivos (diff + aprobación + commit).
- **NEXUS-RAD** en el servidor (puerto 8090, systemd): worklist, visor DICOM, reportes PDF,
  "Redactar con Arkani". **NEXUS-OFFICE** genera Word/Excel/PowerPoint. **Almacén Fractal** v3.
- **MedGemma 1.5 4B** texto + visión (medgemma:4b, medgemma-vision:4b) — solo segunda lectura, siempre verificar.
- **PyTorch 2.13 + ROCm 10 en la GPU** (venv-entrenamiento) + transformers, peft, llama.cpp (conversión GGUF).
- **Destilación:** cosecha qwen3 = 1,434 pares · **arkani-mini v0.1** (Qwen3-1.7B) en Ollama,
  examen 0.649 → 0.730 · todavía inventa detalles.

## ⏳ En curso / pendiente inmediato
- **noche_gen2.sh** (fase 8): DeepSeek cosecha → libro (qwen3 + DeepSeek + aprobadas + fractal + identidad)
  → alumno **Qwen3-4B** → **arkani-mini2** en Ollama. Revisar: `tail -30 /opt/arkani/NEXUS/modelos/noche_gen2.log`
  y `cat /opt/arkani/NEXUS/modelos/arkani-mini2/reporte_examen.json`
- MedGemma como maestro: solo con material **revisado por el radiólogo** (2 descripciones aprobadas_vision).

## 🗺️ Hoja de ruta
1. **arkani-mini2** (gen2): comparar examen con v0.1.
2. **NEXUS-RAD Unidad Médica** (para el hospital de Bartuan): unidades (CLUES, logo), médicos y pacientes
   por unidad, buscador, captura de datos por el paciente, personalización por unidad, separación estricta
   de datos, migración con respaldo.
3. **Cuentas y roles en Arkani web** (Alpha/Manager/Beta), memoria por usuario, Tailscale para los primos.
4. **Ciclo nocturno completo** con examen como juez (quedarse con el modelo solo si mejora).
5. **Gen3 con MedGemma**: material médico revisado + biblioteca de radiología.
6. NEXUS-PACK v3 (tipo WinRAR, cifrado real), visor con localizadores y datos sobrepuestos,
   segunda lectura MedGemma en NEXUS-RAD, RAM 128 GB + modelo MoE (qwen3:30b-a3b), auditoría autogen/.

## Calibraciones acordadas (no olvidar)
- Digerir **conocimiento** sí; los **pesos** de un modelo no se "fractalizan". La forma real de "digerir un modelo" es **destilar**.
- El alumno nunca tiene toda la fuerza de los maestros; los maestros **se quedan** en Alpha.
- RAM no se convierte en VRAM; sirve para repartir capas (más lento). MoE es la vía para "modelo grande".
- MedGemma: apoyo, nunca diagnóstico; nunca concluir "normal".
- Aprender = "esto es correcto". Olvidar lo aprendido no impide volver a encontrar info pública.

## Comandos útiles
```bash
cd /opt/arkani/NEXUS && ./arrancar_arkani.sh                 # arrancar Arkani
ollama ps                                                     # qué modelo está en la GPU
cd /opt/arkani/NEXUS/NEXUS-LANG && source venv/bin/activate
python3 digestion_fractal.py --estado                         # tamaño de la memoria
python3 cosecha_destilacion.py --estado                       # material de destilación
systemctl status nexus-rad --no-pager                         # NEXUS-RAD
```
