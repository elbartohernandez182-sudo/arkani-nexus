# ARKANI NEXUS — Estado del Proyecto (24 sep 2026)

## Visión
Arkani es el **cerebro local y soberano** de un ecosistema de módulos. "El Bibliotecario Perfecto":
no memoriza todo, sabe dónde buscar, aprende solo lo que pasa por una aduana y evoluciona
agregando habilidades probadas.

```
                    ┌──────────────── ARKANI (cerebro, servidor GPU) ────────────────┐
                    │ qwen3:14b (arkani:latest v6) · decide con herramientas nativas │
                    │ MEMORIA fractal (chromadb + bge-m3)   ← digestión / ciclo nocturno
                    │ HABILIDADES aprobadas (habilidades/)  ← Taller (código+pruebas+Docker)
                    │ HERRAMIENTAS (leer, listar, memoria, NEXUS-RAD, almacén)        │
                    └────────┬──────────┬──────────┬──────────┬──────────┬───────────┘
                     NEXUS-RAD   NEXUS-WORLD     SAM       NEXUS-OFFICE  NEXUS-CAR / PACK
                     (8090)      (Unity)      (Taller)    (docx/xlsx/pptx)
                    ALMACÉN FRACTAL v3: proyectos versionados como árbol de Merkle en notación fractal
```

## Hardware y acceso
- Servidor `cesar-b550m-k`: Ryzen 9 5900XT, RX 9060 XT 16GB, Linux Mint. LAN 192.168.100.49, Tailscale 100.90.11.69
- Ollama en GPU (100%): `qwen3:14b` (9.6GB), `bge-m3`, respaldo `arkani-qwen25:respaldo`
- Usuarios: cesar + dail, antuan, memo, bartuan (grupo `arkani`), código en `/opt/arkani/NEXUS`
- GitHub privado: `elbartohernandez182-sudo/arkani-nexus` (rama main)

## Verificado funcionando en el servidor
- Arkani v6 sobre qwen3:14b; ya no inventa (Honestidad del Bibliotecario + parche v6.1)
- Chat con herramientas (Fase 2): volumen 23×38×20 mm = 9.15 cc vía habilidad; lee archivos reales
- Taller de autoprogramación: Docker aislado + pytest + razonamiento en reintentos
- Primera habilidad aprobada: `calcular_volumen_elipsoidal` (commit en git)
- EDITOR con AUTOPROGRAMAR, propuestas y habilidades (Fase 3); barras de conexión de módulos
- Digestión v3.2 (gramática + fidelidad): 3–4 de 5 fragmentos pasan; `fractal_lang` con binario M2M
- Docker + `arkani-sandbox` (numpy, pydicom, pillow, pytest)

## Entregado, PENDIENTE de instalar/confirmar
- `rad_enlace.zip` pasos 1–3: NEXUS-RAD en el servidor como servicio (hoy corre en la VM de la ThinkPad)
- `fase4.zip`: Almacén Fractal v3, NEXUS-OFFICE real, SAM→Taller, `--indexar`, ciclo nocturno v2,
  configurar_equipo.sh, GUIA_EQUIPO.md
- Aprobar propuesta `calcular_indice_cardiotoracico` (revisar pruebas en EDITOR)
- Llenar la memoria: digestión REAL (hasta hoy solo se corrió en modo --prueba) y cron del ciclo nocturno

## Pendientes conocidos
- ngrok no configurado (error JSON al arrancar, no bloquea); IP .29 fija en arrancar_arkani.sh
- Updater: HTTP 404 porque el repo es privado → los Beta necesitarán otra ruta de actualización
- `arkani_agent.py` usa `qwen2.5:7b` fijo (solo se activa con `agente:`)
- Contador de conversaciones y memoria vieja del engine (hechos de la era qwen2.5, posible limpieza)
- Tailscale: invitar a los primos / compartir el servidor

## Plan (orden sugerido)
1. **Instalar y confirmar**: rad_enlace (1–3) → fase4 → configurar_equipo.sh → digestión real → cron nocturno
2. **NEXUS-RAD + Arkani**: probar "Redactar con Arkani" con casos reales de prueba; habilidades radiológicas
   en el taller (índice cardiotorácico, Cobb, HU promedio, anonimizar DICOM)
3. **Fase 4b — Aprendizaje con aduana**: comandos `aprende:` / `corrige:`, botones 👍/👎, bitácora sin
   auto-aprendizaje; limpiar memoria vieja del engine
4. **MedGemma 1.5 4B** como "ojos" de NEXUS-RAD (segunda lectura marcada como sugerencia)
5. **Primos**: NEXUS-WORLD (Unity + /api/modulo/chat), SAM por piezas, publicar al almacén
6. **NEXUS-PACK**: chat M2M + archivos por almacén fractal + llamadas WebRTC (Opus/VP9) cifradas
7. **Usuarios Beta**: Arkani personal por usuario (memoria, nombre, estilo) sin tocar el núcleo;
   nueva ruta de actualización con repo privado
8. **Destilación** (futuro): dataset v3 limpio → modelo pequeño propio `arkani-fractal`

## Calibraciones honestas acordadas
- Los modelos no se vuelven más ligeros por "digerirse": lo fractal es el conocimiento, no los pesos
- Qwen3 y Gemma no se fusionan en pesos (arquitecturas distintas): se combinan con memoria compartida
- Nada es "mejor que binario"; lo fractal real es la estructura (árbol de Merkle autosimilar)
- .nxf no sirve para llamadas en vivo: voz/video con códecs WebRTC
- MedGemma 1.5 en CT ~61% en benchmarks de Google: apoyo y segunda mirada, nunca diagnóstico
- qwen3:14b programa funciones y módulos; proyectos grandes, por piezas

## Comandos de arranque y diagnóstico
```bash
cd /opt/arkani/NEXUS && ./arrancar_arkani.sh && sleep 5 && ss -tlnp | grep 8081
ollama ps                                        # debe decir 100% GPU
cd NEXUS-LANG && source venv/bin/activate
python3 arkani_habilidades.py                    # herramientas y habilidades
python3 arkani_cerebro.py "pregunta de prueba"
python3 arkani_taller.py --lista
python3 digestion_fractal.py --estado
python3 almacen_fractal.py proyectos
systemctl status nexus-rad --no-pager
```
