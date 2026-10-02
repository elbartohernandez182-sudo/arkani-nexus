# Guía del equipo NEXUS (para Dail, Antuan, Memo y Bartuan)

Todo vive en el servidor `cesar-b550m-k` (Tailscale: **100.90.11.69**). Arkani es el cerebro de todos.

## Dónde trabaja cada quien
| Proyecto | Carpeta |
|---|---|
| NEXUS-RAD | `/opt/arkani/NEXUS/nexus_rad` (reiniciar: `sudo systemctl restart nexus-rad`) |
| NEXUS-WORLD (Unity) | `/opt/arkani/NEXUS/NEXUS-WORLD/unity` · build WebGL en `.../webgl` |
| SAM | `/opt/arkani/NEXUS/SAM` |
| NEXUS-CAR | `/opt/arkani/NEXUS/NEXUS-CAR` |

## Las 3 capas "fractales" (no son lo mismo)
1. **git** — el historial fino del código mientras programas (`git add` / `git commit`).
2. **Almacén Fractal** — "compilar a fractal": cada entrega/build se publica como un árbol de
   huellas deduplicado y versionado. Solo se guarda lo que cambió.
   ```bash
   cd /opt/arkani/NEXUS/NEXUS-LANG
   python3 almacen_fractal.py publicar /opt/arkani/NEXUS/SAM --proyecto sam -m "tetris: rotación de piezas"
   python3 almacen_fractal.py versiones sam
   python3 almacen_fractal.py diferencias <version_vieja> sam
   python3 almacen_fractal.py restaurar sam /tmp/sam_de_ayer
   ```
3. **Memoria de Arkani** — cada noche el ciclo nocturno **indexa tu código**: después puedes
   preguntarle a Arkani "¿dónde se rota el avatar?" y te dice el archivo.

## Desde tu propia PC (Windows/Linux) por Tailscale
Necesitas Python 3.10+, `pip install requests`, y copiar `almacen_fractal.py` + `fractal_lang.py`.
```bash
python almacen_fractal.py publicar C:\ruta\al\Build --proyecto nexus-world-build -m "build 0.3"
python almacen_fractal.py enviar nexus-world-build --a http://100.90.11.69:8081 --llave LA_LLAVE
python almacen_fractal.py traer  nexus-world-build --de http://100.90.11.69:8081 --llave LA_LLAVE
```
La llave te la da César (`python3 almacen_fractal.py llave` en el servidor). Solo viajan los
bloques que el otro lado no tiene. Si alguien subió cambios antes que tú, el servidor responde
**conflicto** (no pisa trabajo ajeno): primero `traer`, combina, y vuelve a publicar.

## Hablar con Arkani desde tu módulo
Ver `GUIA_MODULOS_API.md` (POST `/api/modulo/chat` con tu llave de módulo; incluye script C# para Unity).
