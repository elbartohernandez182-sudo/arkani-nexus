# ARKANI NEXUS — Estado del Proyecto (21 sep 2026)

## Arquitectura real confirmada hoy (importante — corrige suposiciones previas)

La cadena real de procesamiento de mensajes del chat es:

```
arkani_web.py (Flask)
    → arkani_bridge.py: decidir_modo(pregunta)
        → LISTAR / EVOLVE / BRAIN / AGENTE / RAD / CORE
        → CORE cae en engine.chat(pregunta)
```

`arkani_bridge.py`, no `arkani_engine.py`, es quien decide el enrutamiento
para mensajes que empiezan con `autoprograma:`. Esto no era obvio y costó
varios días de diagnóstico — cualquier cambio de comportamiento en el chat
debe revisarse primero ahí.

**Pendiente de verificar:** confirmar con un `grep -n "bridge.procesar\|bridge\."
arkani_web.py` que efectivamente `arkani_web.py` llama a `bridge.procesar()`
y no a `engine.chat()` directo para mensajes normales — se infirió por
comportamiento observado, no se confirmó línea por línea.

## Resuelto hoy

- **Daemon en bucle de reinicio (296 veces)**: causa era que el `.service`
  no tenía el flag `--watch`, corriendo el daemon en modo manual (una sola
  pasada) en vez de modo vigilante. Arreglado en
  `/etc/systemd/system/arkani-daemon.service`.
- **GitHub nunca conectado**: no existía `git init` en `/opt/arkani/NEXUS`.
  Ya inicializado, remote configurado con token, push automático funcionando.
- **`nexus_updater.py` / `fractal_motor`**: rutas rotas por la migración a
  `/opt/arkani/NEXUS`, resueltas con symlink `/home/cesar/NEXUS →
  /opt/arkani/NEXUS` + `sed` de rutas viejas.
- **Cuentas de usuario Linux**: creadas `dail`, `antuan`, `memo`, `bartuan`,
  todas en el grupo `arkani` con acceso a `/opt/arkani/NEXUS` (setgid 2775).
- **`autoprograma: lista archivos` generaba código en vez de listar**:
  causa raíz en `arkani_bridge.py::decidir_modo()` — cualquier mensaje con
  la palabra "autoprograma" caía siempre en modo `BRAIN`. Se agregó modo
  `LISTAR` con prioridad antes de `BRAIN`. **Confirmado funcionando.**
- **Docker + llm-sandbox + chromadb**: instalados (pendiente conectar).
- **Mecanismo de "respuesta automática por palabras parecidas"**
  (`memoria_largo_plazo()` en `arkani_engine.py`): umbral de coincidencia
  elevado de `score>=1` a `score >= max(2, len(keywords)-1)` — ya no
  recicla respuestas viejas por una sola palabra en común.

Parches menores aplicados en `arkani_engine.py` (regla de prioridad en
`SYSTEM_PROMPT_REACT`, atajo determinístico en `agente()`, reordenamiento
de `_decidir_modo()`): correctos y sin efectos negativos, pero **no eran
la causa real del bug** — la causa vivía en `arkani_bridge.py`. Se dejan
aplicados porque no estorban y pueden ser útiles si algún día se usa
`engine.chat()` sin pasar por el bridge.

## Pendiente — Bloque 1: Estabilidad de base

- [ ] Prueba de persistencia real: dejar Zordon corriendo 20+ min sin
      tocar nada y confirmar que sigue vivo (`ss -tlnp | grep 8081`)
- [ ] `torch.cuda.is_available()` seguía en `False` incluso después de
      `usermod -aG render,video` + reinicio. Pendiente:
      `rocminfo | grep -i gfx` para confirmar que el sistema detecta la
      RX 9060 XT (`gfx1200`) a nivel de ROCm

## Pendiente — Bloque 2: Autoprogramación real

- [ ] Conectar `nexus_evolve.py` (detector/reparador de errores) al loop
      de la conversación, para que un error real dispare autocuración
- [ ] Auditar los archivos `fn_*.py` en `autogen/` — algunos parecen
      herramientas médicas reales (`fn_calcular_imc.py`,
      `fn_validador_simetria.py`, `fn_calcular_volumen_lesion.py`),
      otros son basura de pruebas fallidas (`fn_.py`,
      `fn_cómo_te_s?.py`, `fn_lista_los_archivos_de_tu_carpeta...py`)

## Pendiente — Bloque 3: Modelo y memoria semántica

- [ ] `ollama pull qwen3:14b` — subir de generación (Qwen2.5 → Qwen3),
      tu GPU de 16GB lo soporta bien en Q4
- [ ] `ollama pull gemma3:4b` — segunda fuente para digestión
- [ ] Conectar `chromadb` (ya instalado) a `digestion_fractal.py` para
      generar embeddings semánticos, no solo pares instrucción/output
- [ ] Construir bucle continuo de digestión (recorrer una carpeta
      completa sin llamar archivo por archivo) — no existe hoy
- [ ] Revisar `nexus_bridge.py` (servidor socket alterno con
      `gemma3:4b` directo, puerto 8080) y decidir si se integra o se
      descarta — es independiente de Flask/`arkani_web.py`

## Pendiente — Bloque 4: Limpieza menor

- [ ] Error JSON vacío al arrancar ngrok (no bloqueante)
- [ ] Confirmar la cadena real `arkani_web.py → bridge.procesar()`
      (ver nota de arquitectura arriba)

## Referencia rápida — comandos de arranque

```bash
cd /opt/arkani/NEXUS
./arrancar_arkani.sh
sleep 5
ss -tlnp | grep 8081        # confirmar que quedó escuchando

# Si algo falla, ver el error real sin el script bash de por medio:
cd /opt/arkani/NEXUS/NEXUS-LANG
source venv/bin/activate
python3 arkani_web.py
```
