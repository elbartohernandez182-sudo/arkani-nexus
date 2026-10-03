# ARKANI NEXUS — Estado del Proyecto (3 oct 2026)

> Para continuar en una conversación nueva: sube este archivo y escribe
> **"seguimos con el estado del 3 de octubre"**.

## Visión
Arkani = cerebro local y soberano con la regla del **Bibliotecario Perfecto**: motor ligero (12-14 GB)
que sabe buscar (web, libros, memoria fractal), prueba en sandbox, aprende de sus errores,
se autoprograma y **solo aplica cambios con aprobación del Alpha**. "Arkani Master" = el sistema
completo (motor + memoria + herramientas + habilidades + agente), no un solo modelo gigante.
Modelos *mini* = versión ligera para usuarios Beta y equipos modestos.

**Equipo:** César (Alpha) + Claude (capitán): Arkani y NEXUS-RAD (Bartuan lo llevará a su hospital) ·
Dail: NEXUS-WORLD · Antuan: SAM · Bartuan: NEXUS-OFFICE · Memo: NEXUS-CAR.

## Servidor
cesar-B550M-K · Ryzen 9 5900XT (16n/32h) · RX 9060 XT 16 GB · 32 GB DDR4 (B550M K: 1 sola x16, 4 ranuras DDR4) ·
Linux Mint 22.3 · LAN 192.168.100.49 · Tailscale 100.90.11.69 · GitHub privado (solo código; modelos,
libros, venv y reportes excluidos en .gitignore). Recomendado: no-break (UPS) por tormentas.

## ✅ Funcionando
- **Chat Arkani** (qwen3:14b, GPU) con herramientas: memoria, archivos, NEXUS-RAD, almacén, estado_sistema,
  **buscar_web** y **fuentes médicas** (Radiopaedia, Radiology Assistant, EPOS, SERAM) con 📚 Fuentes, lo_aprendido.
- **Conversaciones:** nueva, fijar, renombrar, compartir, borrar con palomitas, 🧠 Aprender / 🧹 Desaprender, `olvida:` real.
- **Mi Arkani:** tema, letra, tamaño, menús, personalidad.
- **Cuentas y roles (v4):** login; Alpha (todo) / Manager (su módulo); conversaciones privadas; explorador y
  **EDITOR por módulo** con guardado y respaldo (.respaldos/); **💬 EQUIPO** (chat con @arkani); accesos
  directos "Arkani Nexus" en el Escritorio de todos; carpeta del módulo en el Escritorio de cada primo.
- **Memoria fractal: 2,464 conceptos** (incluye ~1,900 del SERAM tomo 2 parcial; continúa cada noche a la 1 am).
- **Taller:** habilidades con pruebas en Docker; **8 habilidades radiológicas PROPUESTAS** (índices de resistencia,
  pulsatilidad, Evans, Cobb, TI-RADS, edad gestacional LCC, ICT, volumen prostático) → **revisar y aprobar**.
- **NEXUS-RAD** (systemd, 8090): worklist, visor, reportes PDF, Redactar con Arkani.
- **NEXUS-PACK v3** (tipo WinRAR): deduplicación por contenido, LZMA, AES-256, verificación, ventana y .exe.
- **Destilación:** qwen3 (1,434 pares) + DeepSeek (227) → arkani-mini2 (1.7B) y arkani-mini-4b. MedGemma aún no enseña.
- **PyTorch + ROCm en GPU**, llama.cpp para GGUF. Guardianes (12 duplicados) eliminados.

## ⏳ Pendiente inmediato
1. Instalar **cuentas_v4** (no-caché + propuestas que se actualizan) y aprobar las 8 habilidades (revisar TI-RADS 1 punto).
2. **Imágenes en el chat:** vista previa y que Arkani las "vea" (enviar a medgemma-vision) — hoy solo las guarda.
3. **Menú de adjuntos** estilo Gemini/Claude con todas las funciones (subir, imagen, libro, módulo, etc.).

## 🗺️ Plan (orden)
1. Imágenes + menú de adjuntos en el chat.
2. **NEXUS-RAD con Unidad Médica** (diseño en DISENO_NEXUS_RAD_UNIDAD_MEDICA.md): unidades, buscador, portal
   del paciente, personalización, separación de datos, migración con respaldo.
3. **Agente programador con lecciones** (DISENO_AGENTE_PROGRAMADOR.md).
4. **Examen de programación** para elegir el **motor definitivo de 12-14 GB** (qwen3:14b vs especialista en código vs MoE).
5. **Base de NEXUS-OFFICE** para Bartuan (DISENO_NEXUS_OFFICE.md).
6. Generación 3 de destilación con **MedGemma enseñando sobre fragmentos del SERAM** (1,939 conceptos nuevos sin cosechar).
7. arkani-mini en la ThinkPad como prueba de usuario Beta. "Libros" por usuario. Nueva conversación por usuario.

## Calibraciones acordadas
- Digerir conocimiento sí; los pesos no se "fractalizan": la vía real es destilar.
- Entrenar 70B no cabe en 16 GB de VRAM; RAM ≠ VRAM; MoE es la vía para "modelo grande".
- MedGemma: apoyo, nunca diagnóstico; nunca concluir "normal".
- El SERAM (copia con marca de booksmedicos.org) se queda solo en el Alpha; nunca en modelos distribuidos.
- Claude no trabaja entre mensajes: los paquetes se construyen y prueban uno por uno, en la conversación.

## Comandos útiles
```bash
cd /opt/arkani/NEXUS && ./arrancar_arkani.sh            # o el acceso directo del Escritorio
cd /opt/arkani/NEXUS/NEXUS-LANG && source venv/bin/activate
python3 arkani_cuentas.py listar                         # usuarios
python3 arkani_taller.py --lista                         # propuestas
python3 digestion_fractal.py --estado                    # memoria
python3 cosecha_destilacion.py --estado                  # destilación
ollama list | grep arkani                                # modelos
```
