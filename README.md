# Arkani

Arkani es un asistente personal y un motor de IA con arquitectura
fractal y lenguaje propio entre máquinas (M2M). Nació el 25 de marzo
de 2026. Su arquitecto es Ricardo César.

La idea central: un motor ligero y complejo, que filtra la nube y trae
solo lo destilado, en vez de acumularlo todo. Se conoce a sí mismo
leyendo su mapa propio y su código antes de opinar, propone cambios
pequeños con pruebas, y nunca cambia al juez en el mismo cambio que
lo juzgado.

## Qué hay en este repo

- `NEXUS-LANG/` — el motor: módulos del asistente, el motor fractal
  (`fractal_motor/`, transformer en NumPy desde cero con BPE propio),
  el protocolo M2M, la digestión fractal y la consciencia
  (`arkani_consciencia.py`).
- `NEXUS-RAD/` — visor y expediente médico (datos ficticios de
  prueba; lo médico nunca sale del Alpha ni va a entrenamiento).
- `NEXUS-ARTE/`, `NEXUS-OFFICE/`, `NEXUS-AGENDA/` y demás módulos
  `NEXUS-*` — los módulos que el motor coordina como cerebro.
- `modelos/` — solo en local, no en este repo: pesos y tokenizador.
- `restaurar.sh` — en el respaldo del Alpha, no aquí: restaura el
  sistema completo desde el respaldo.

## Cómo probarlo

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

El motor corre con Ollama (puerto 11435) y la web local en
`http://localhost:8081`. Para arrancar en el servidor:

```bash
bash arrancar_arkani.sh
```

## Estado

- Limpieza del repo: 27 de noviembre de 2026. Se quitaron del HEAD
  los secretos expuestos, la memoria y el estado, los entornos y
  binarios, los duplicados y los backups. El historial anterior aún
  contiene esos archivos; la rotación de secretos es lo que los deja
  sin efecto.
- Dataset `NEXUS-LANG/arkani_fractal_dataset_v2.json`: limpio de
  términos médicos desde la misma fecha (se quitaron 104 ejemplos).
- Tokenizador propio (BPE 32k) y diccionario M2M v2: viven en el
  Alpha, no en este repo.
- Medición pendiente: `medir_tokens.py` no está en el repo.

## Reglas

- Proponer, no aplicar sin visto bueno del arquitecto.
- Zona roja (pruebas, Vigía, guardias de salida, exámenes de
  graduación, entrenamiento, llaves, datos médicos): solo se señala,
  no se toca.
- Lo médico solo va en NEXUS-RAD, nunca a GitHub ni a entrenamiento.
