#!/usr/bin/env python3
"""
examen_programacion.py — Examen de alumnos base (ARKANI NEXUS · motor principal, paso 1)

10 tareas de programación con pruebas. Cada modelo resuelve cada tarea en UN intento
(pass@1, temperatura 0.2) y la solución se ejecuta en el sandbox Docker del Taller
(sin red, 512 MB, 1 CPU, límite de tiempo).

Uso:
  python3 examen_programacion.py --verificar          # prueba Docker + pruebas con soluciones de referencia
  python3 examen_programacion.py                      # qwen3:14b vs qwen2.5-coder:14b
  python3 examen_programacion.py --modelos qwen3:14b qwen2.5-coder:14b llama3.1:8b arkani-mini-4b
  python3 examen_programacion.py --tareas 1 5 --modelos qwen2.5-coder:14b

IMPORTANTE: estas tareas son el EXAMEN. Nunca deben entrar al material de destilación
ni a la digestión fractal (si no, el examen deja de medir).
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time, uuid
import urllib.request, urllib.error
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
OLLAMA = os.environ.get("ARKANI_OLLAMA_URL", "http://localhost:11434")
CARPETA_RESULTADOS = AQUI / "examenes"
TIMEOUT_SANDBOX = 60
TIMEOUT_MODELO = 900

SISTEMA = (
    "Eres un programador Python experto. Responde SOLO con un bloque ```python``` que contenga "
    "el código completo del módulo pedido. Sin explicaciones fuera del bloque. "
    "Usa solo la librería estándar de Python 3. No incluyas pruebas ni código que lea input()."
)

# ─────────────────────────── TAREAS ───────────────────────────
TAREAS = [
{"id": 1, "nombre": "ventana_hu",
 "enunciado": """Escribe la función hu_a_gris(hu, centro, ancho) que convierte un valor en unidades Hounsfield
a nivel de gris 0-255 usando una ventana (centro/ancho, como en TC).
- minimo = centro - ancho/2, maximo = centro + ancho/2
- si hu <= minimo devuelve 0; si hu >= maximo devuelve 255
- en otro caso: (hu - minimo) / ancho * 255, redondeado al entero más cercano (0.5 hacia arriba)
- siempre devuelve int.""",
 "pruebas": """from solucion import hu_a_gris
def test_extremos():
    assert hu_a_gris(-1000, 40, 400) == 0
    assert hu_a_gris(3000, 40, 400) == 255
def test_limites():
    assert hu_a_gris(-160, 40, 400) == 0
    assert hu_a_gris(240, 40, 400) == 255
def test_centro():
    assert hu_a_gris(40, 40, 400) == 128
def test_intermedios():
    assert hu_a_gris(140, 40, 400) == 191
    assert hu_a_gris(-60, 40, 400) == 64
def test_tipo():
    assert isinstance(hu_a_gris(0, 40, 400), int)
"""},

{"id": 2, "nombre": "fusionar_intervalos",
 "enunciado": """Escribe fusionar_intervalos(intervalos) que recibe una lista de tuplas (inicio, fin), no necesariamente
ordenada, y devuelve una lista de tuplas con los intervalos solapados o que se tocan fusionados,
ordenada por inicio. Ejemplo: [(1,3),(2,6),(8,10)] -> [(1,6),(8,10)]; [(1,4),(4,5)] -> [(1,5)].""",
 "pruebas": """from solucion import fusionar_intervalos
def test_basico():
    assert fusionar_intervalos([(1,3),(2,6),(8,10),(15,18)]) == [(1,6),(8,10),(15,18)]
def test_se_tocan():
    assert fusionar_intervalos([(1,4),(4,5)]) == [(1,5)]
def test_vacio():
    assert fusionar_intervalos([]) == []
def test_desordenado():
    assert fusionar_intervalos([(5,7),(1,2)]) == [(1,2),(5,7)]
def test_contenido():
    assert fusionar_intervalos([(1,10),(2,3),(4,5)]) == [(1,10)]
"""},

{"id": 3, "nombre": "edad_dicom",
 "enunciado": """Escribe edad_dicom(nacimiento, fecha_estudio): ambas cadenas en formato DICOM 'YYYYMMDD'.
Devuelve la edad en años cumplidos (int) en la fecha del estudio.
Si la fecha del estudio es anterior al nacimiento, lanza ValueError.
Una persona nacida el 29 de febrero cumple años el 1 de marzo en años no bisiestos.""",
 "pruebas": """import pytest_stub
from solucion import edad_dicom
def test_cumplidos():
    assert edad_dicom("19800315", "20261003") == 46
def test_un_dia_antes():
    assert edad_dicom("19801004", "20261003") == 45
def test_mismo_dia():
    assert edad_dicom("20261003", "20261003") == 0
def test_bisiesto():
    assert edad_dicom("20000229", "20260301") == 26
    assert edad_dicom("20000229", "20260228") == 25
def test_error():
    pytest_stub.lanza(ValueError, edad_dicom, "20261003", "20251003")
"""},

{"id": 4, "nombre": "cache_lru",
 "enunciado": """Escribe la clase CacheLRU(capacidad) con:
- obtener(clave): devuelve el valor o None si no está; cuenta como uso reciente.
- poner(clave, valor): inserta o actualiza; si se excede la capacidad, elimina la clave usada hace más tiempo.
Actualizar una clave existente también la marca como la más reciente. Ambas operaciones O(1).""",
 "pruebas": """from solucion import CacheLRU
def test_desalojo():
    c = CacheLRU(2)
    c.poner("a", 1); c.poner("b", 2)
    assert c.obtener("a") == 1
    c.poner("c", 3)
    assert c.obtener("b") is None
    assert c.obtener("a") == 1
    assert c.obtener("c") == 3
def test_actualizar():
    c = CacheLRU(2)
    c.poner("x", 1); c.poner("y", 2); c.poner("x", 10); c.poner("z", 3)
    assert c.obtener("y") is None
    assert c.obtener("x") == 10
    assert c.obtener("z") == 3
def test_ausente():
    assert CacheLRU(1).obtener("nada") is None
"""},

{"id": 5, "nombre": "evaluador_expresiones",
 "enunciado": """Escribe evaluar(expr) que evalúa una expresión aritmética en texto con enteros, + - * /, paréntesis,
menos unario y espacios. La división es real (10/4 = 2.5). Respeta precedencia y asociatividad izquierda.
PROHIBIDO usar eval, exec o compile: escribe tu propio analizador.""",
 "pruebas": """import inspect, solucion
from solucion import evaluar
def test_precedencia():
    assert evaluar("2+3*(4-1)") == 11
def test_division():
    assert evaluar(" 10 / 4 ") == 2.5
def test_unario():
    assert evaluar("-(2+3)*2") == -10
    assert evaluar("2*-3") == -6
def test_parentesis():
    assert evaluar("((1))") == 1
def test_asociatividad():
    assert evaluar("10-4-3") == 3
    assert evaluar("100/10/5") == 2
def test_sin_eval():
    src = inspect.getsource(solucion)
    for prohibido in ("eval(", "exec(", "compile("):
        assert prohibido not in src
"""},

{"id": 6, "nombre": "arreglar_busqueda_binaria",
 "enunciado": """Este código tiene errores. Corrígelo. Debe devolver el índice de la PRIMERA aparición de x
en la lista ordenada, o -1 si no está, en O(log n).

def busqueda_binaria(lista, x):
    izq, der = 0, len(lista)
    while izq < der:
        medio = (izq + der) // 2
        if lista[medio] == x:
            return medio
        elif lista[medio] < x:
            izq = medio
        else:
            der = medio - 1
    return -1""",
 "pruebas": """from solucion import busqueda_binaria
def test_primera_aparicion():
    assert busqueda_binaria([1,2,2,2,3], 2) == 1
def test_vacia():
    assert busqueda_binaria([], 5) == -1
def test_ausente():
    assert busqueda_binaria([1,3,5], 4) == -1
    assert busqueda_binaria([1,3,5], 9) == -1
    assert busqueda_binaria([1,3,5], 0) == -1
def test_extremos():
    assert busqueda_binaria([1,3,5], 5) == 2
    assert busqueda_binaria([7], 7) == 0
def test_grande():
    assert busqueda_binaria(list(range(0, 1000, 2)), 998) == 499
"""},

{"id": 7, "nombre": "agrupar_estudios",
 "enunciado": """Escribe agrupar_estudios(estudios): recibe una lista de dicts con claves 'paciente', 'fecha' ('YYYY-MM-DD')
y 'modalidad'. Devuelve un dict paciente -> lista de tuplas (fecha, modalidad) ordenada por fecha
ascendente, sin duplicados exactos. No modifiques la lista de entrada.""",
 "pruebas": """import copy
from solucion import agrupar_estudios
E = [{"paciente":"A","fecha":"2026-03-01","modalidad":"TC"},
     {"paciente":"B","fecha":"2025-01-10","modalidad":"RM"},
     {"paciente":"A","fecha":"2025-12-31","modalidad":"US"},
     {"paciente":"A","fecha":"2026-03-01","modalidad":"TC"}]
def test_agrupa_y_ordena():
    assert agrupar_estudios(E) == {"A":[("2025-12-31","US"),("2026-03-01","TC")],"B":[("2025-01-10","RM")]}
def test_vacio():
    assert agrupar_estudios([]) == {}
def test_no_modifica():
    e = copy.deepcopy(E); agrupar_estudios(e)
    assert e == E
"""},

{"id": 8, "nombre": "rle",
 "enunciado": """Escribe dos funciones de codificación por longitud de racha (RLE). El texto de entrada contiene solo letras y espacios.
- rle_comprimir(texto): 'aaabcc' -> '3a1b2c' (cada racha como número + carácter; el número puede tener varios dígitos)
- rle_descomprimir(codigo): '12a1b' -> 'aaaaaaaaaaaab'
Cadena vacía -> cadena vacía en ambas.""",
 "pruebas": """from solucion import rle_comprimir, rle_descomprimir
def test_comprimir():
    assert rle_comprimir("aaabcc") == "3a1b2c"
    assert rle_comprimir("a"*12) == "12a"
def test_descomprimir():
    assert rle_descomprimir("12a1b") == "a"*12 + "b"
def test_vacio():
    assert rle_comprimir("") == "" and rle_descomprimir("") == ""
def test_ida_y_vuelta():
    for s in ["aabbbccccd zz", "x", "ab ab", "q"*105]:
        assert rle_descomprimir(rle_comprimir(s)) == s
"""},

{"id": 9, "nombre": "orden_dependencias",
 "enunciado": """Escribe orden_dependencias(grafo): grafo es un dict nodo -> lista de nodos de los que depende.
Devuelve una lista con TODOS los nodos (incluidos los que solo aparecen como dependencia) en un orden
donde cada dependencia aparece antes que quien depende de ella. Si hay un ciclo, lanza ValueError.""",
 "pruebas": """import pytest_stub
from solucion import orden_dependencias
def test_orden():
    g = {"app":["db","red"], "db":["disco"], "red":["disco"]}
    r = orden_dependencias(g)
    assert sorted(r) == sorted(["app","db","red","disco"])
    p = {n:i for i,n in enumerate(r)}
    assert p["disco"] < p["db"] < p["app"] and p["disco"] < p["red"] < p["app"]
def test_vacio():
    assert orden_dependencias({}) == []
def test_ciclo():
    pytest_stub.lanza(ValueError, orden_dependencias, {"a":["b"], "b":["a"]})
def test_autociclo():
    pytest_stub.lanza(ValueError, orden_dependencias, {"a":["a"]})
"""},

{"id": 10, "nombre": "dijkstra",
 "enunciado": """Escribe dijkstra(grafo, origen): grafo es un dict nodo -> lista de tuplas (vecino, peso) con pesos >= 0.
Devuelve un dict nodo -> distancia mínima desde origen, solo con los nodos alcanzables (incluido origen con 0).
Un nodo puede aparecer como vecino sin ser clave del dict.""",
 "pruebas": """from solucion import dijkstra
G = {"A":[("B",1),("C",4)], "B":[("C",2),("D",5)], "C":[("D",1)], "D":[], "E":[("A",1)]}
def test_basico():
    assert dijkstra(G, "A") == {"A":0, "B":1, "C":3, "D":4}
def test_sin_salidas():
    assert dijkstra(G, "D") == {"D":0}
def test_vecino_no_clave():
    assert dijkstra({"X":[("Y",2)]}, "X") == {"X":0, "Y":2}
"""},
]

# Ayuda mínima para pruebas de excepciones (el sandbox no necesita pytest)
PYTEST_STUB = '''
def lanza(exc, f, *a, **k):
    try:
        f(*a, **k)
    except exc:
        return
    raise AssertionError("no lanzó " + exc.__name__)
'''

RUNNER = r'''
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
r = {"total": 0, "ok": 0, "fallos": []}
try:
    import test_tarea as t
except BaseException as e:
    r["error"] = "import: " + repr(e)[:300]
    print("@@RESULTADO@@" + json.dumps(r)); sys.exit(0)
for n in sorted(dir(t)):
    if n.startswith("test_") and callable(getattr(t, n)):
        r["total"] += 1
        try:
            getattr(t, n)(); r["ok"] += 1
        except BaseException as e:
            r["fallos"].append(n + ": " + repr(e)[:200])
print("@@RESULTADO@@" + json.dumps(r))
'''

# Soluciones de referencia: solo para --verificar (comprueban que las pruebas y el sandbox están bien)
REFERENCIAS = {
1: '''def hu_a_gris(hu, centro, ancho):
    mn = centro - ancho/2; mx = centro + ancho/2
    if hu <= mn: return 0
    if hu >= mx: return 255
    return int((hu - mn) / ancho * 255 + 0.5)
''',
2: '''def fusionar_intervalos(iv):
    r = []
    for a, b in sorted(iv):
        if r and a <= r[-1][1]: r[-1] = (r[-1][0], max(r[-1][1], b))
        else: r.append((a, b))
    return r
''',
3: '''from datetime import date
def _f(s): return int(s[:4]), int(s[4:6]), int(s[6:8])
def edad_dicom(n, e):
    a1, m1, d1 = _f(n); a2, m2, d2 = _f(e)
    if date(a2, m2, d2) < date(a1, m1, d1): raise ValueError("estudio antes del nacimiento")
    return a2 - a1 - ((m2, d2) < (m1, d1))
''',
4: '''from collections import OrderedDict
class CacheLRU:
    def __init__(self, capacidad): self.c = capacidad; self.d = OrderedDict()
    def obtener(self, k):
        if k not in self.d: return None
        self.d.move_to_end(k); return self.d[k]
    def poner(self, k, v):
        self.d[k] = v; self.d.move_to_end(k)
        if len(self.d) > self.c: self.d.popitem(last=False)
''',
5: '''import re
def evaluar(expr):
    tk = re.findall(r"\\d+|[-+*/()]", expr); i = [0]
    def ver(): return tk[i[0]] if i[0] < len(tk) else None
    def tomar(): i[0] += 1; return tk[i[0]-1]
    def fac():
        t = tomar()
        if t == "-": return -fac()
        if t == "(":
            v = suma(); tomar(); return v
        return int(t)
    def prod():
        v = fac()
        while ver() in ("*", "/"):
            v = v * fac() if tomar() == "*" else v / fac()
        return v
    def suma():
        v = prod()
        while ver() in ("+", "-"):
            v = v + prod() if tomar() == "+" else v - prod()
        return v
    return suma()
''',
6: '''def busqueda_binaria(lista, x):
    izq, der = 0, len(lista)
    while izq < der:
        m = (izq + der) // 2
        if lista[m] < x: izq = m + 1
        else: der = m
    return izq if izq < len(lista) and lista[izq] == x else -1
''',
7: '''def agrupar_estudios(es):
    r = {}
    for e in es: r.setdefault(e["paciente"], set()).add((e["fecha"], e["modalidad"]))
    return {k: sorted(v) for k, v in r.items()}
''',
8: '''import re
def rle_comprimir(s):
    return "".join(f"{len(m.group(0))}{m.group(1)}" for m in re.finditer(r"(.)\\1*", s))
def rle_descomprimir(c):
    return "".join(ch * int(n) for n, ch in re.findall(r"(\\d+)(\\D)", c))
''',
9: '''def orden_dependencias(g):
    r, estado = [], {}
    def visita(n):
        if estado.get(n) == 1: raise ValueError("ciclo en " + str(n))
        if estado.get(n) == 2: return
        estado[n] = 1
        for d in g.get(n, []): visita(d)
        estado[n] = 2; r.append(n)
    for n in list(g): visita(n)
    return r
''',
10: '''import heapq
def dijkstra(g, o):
    dist, h = {o: 0}, [(0, o)]
    while h:
        d, n = heapq.heappop(h)
        if d > dist[n]: continue
        for v, w in g.get(n, []):
            if d + w < dist.get(v, float("inf")):
                dist[v] = d + w; heapq.heappush(h, (d + w, v))
    return dist
''',
}

# ─────────────────────────── OLLAMA ───────────────────────────
def _post(ruta, datos, timeout):
    req = urllib.request.Request(OLLAMA + ruta, data=json.dumps(datos).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())

def modelos_instalados():
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=10) as r:
            return {m["name"] for m in json.loads(r.read().decode())["models"]}
    except Exception as e:
        sys.exit(f"❌ No pude hablar con Ollama en {OLLAMA}: {e}")

def llamar(modelo, enunciado):
    datos = {"model": modelo, "stream": False, "keep_alive": "10m",
             "options": {"temperature": 0.2, "num_ctx": 8192},
             "messages": [{"role": "system", "content": SISTEMA},
                          {"role": "user", "content": enunciado}]}
    if re.match(r"(qwen3|deepseek-r1|arkani)", modelo):
        datos["think"] = False
    t0 = time.time()
    try:
        r = _post("/api/chat", datos, TIMEOUT_MODELO)
    except urllib.error.HTTPError as e:
        if "think" in datos:          # el modelo no admite 'think': reintenta sin él
            datos.pop("think"); r = _post("/api/chat", datos, TIMEOUT_MODELO)
        else:
            raise
    texto = r["message"]["content"]
    texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.S)
    return texto, time.time() - t0

def descargar(modelo):
    try: _post("/api/generate", {"model": modelo, "keep_alive": 0}, 60)
    except Exception: pass

def extraer_codigo(texto):
    bloques = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", texto, re.S)
    if bloques:
        con_def = [b for b in bloques if re.search(r"^(def|class) ", b, re.M)]
        return max(con_def or bloques, key=len)
    return texto.strip()

# ─────────────────────────── SANDBOX ───────────────────────────
def imagen():
    try:
        sys.path.insert(0, str(AQUI))
        from arkani_taller import imagen_sandbox
        return imagen_sandbox()
    except Exception as e:
        print(f"⚠️  No pude leer la imagen del Taller ({e}); uso python:3.12-slim")
        return "python:3.12-slim"

def _comando(carpeta, img, nombre):
    return ["docker", "run", "--rm", "--name", nombre, "--network", "none",
            "--memory", "512m", "--cpus", "1", "--pids-limit", "128",
            "-e", "PYTHONDONTWRITEBYTECODE=1", "-v", f"{carpeta}:/w:ro", "-w", "/w",
            "--entrypoint", "python3", img, "runner.py"]

def ejecutar(codigo, pruebas, img):
    total_esperado = len(re.findall(r"^def test_", pruebas, re.M))
    d = tempfile.mkdtemp(prefix="examen_")
    nombre = "examen_" + uuid.uuid4().hex[:10]
    try:
        for f, c in (("solucion.py", codigo), ("test_tarea.py", pruebas),
                     ("pytest_stub.py", PYTEST_STUB), ("runner.py", RUNNER)):
            (Path(d) / f).write_text(c, encoding="utf-8")
            os.chmod(Path(d) / f, 0o644)
        os.chmod(d, 0o755)
        try:
            p = subprocess.run(_comando(d, img, nombre), capture_output=True, text=True,
                               timeout=TIMEOUT_SANDBOX)
        except subprocess.TimeoutExpired:
            try: subprocess.run(["docker", "kill", nombre], capture_output=True, timeout=30)
            except Exception: pass
            return {"total": total_esperado, "ok": 0, "error": "timeout"}
        for linea in reversed(p.stdout.splitlines()):
            if linea.startswith("@@RESULTADO@@"):
                r = json.loads(linea[len("@@RESULTADO@@"):])
                if not r["total"]: r["total"] = total_esperado
                return r
        return {"total": total_esperado, "ok": 0,
                "error": "sin resultado: " + (p.stderr or p.stdout)[-300:]}
    finally:
        shutil.rmtree(d, ignore_errors=True)

# ─────────────────────────── PRINCIPAL ───────────────────────────
def verificar(img, tareas):
    print(f"🔧 Verificando sandbox ({img}) con soluciones de referencia…")
    bien = True
    for t in tareas:
        r = ejecutar(REFERENCIAS[t["id"]], t["pruebas"], img)
        ok = r["ok"] == r["total"] and "error" not in r
        bien &= ok
        print(f"  {'✅' if ok else '❌'} T{t['id']:>2} {t['nombre']:<26} {r['ok']}/{r['total']} {r.get('error','')} {r.get('fallos','') or ''}")
    print("✅ Todo listo para el examen." if bien else "❌ Algo falla en el sandbox: revisar antes de examinar.")
    return bien

def examinar(modelos, tareas, img):
    CARPETA_RESULTADOS.mkdir(exist_ok=True)
    instalados = modelos_instalados()
    marca = datetime.now().strftime("%Y%m%d_%H%M")
    salida = CARPETA_RESULTADOS / f"examen_prog_{marca}.json"
    todo = {"fecha": marca, "tareas": [t["id"] for t in tareas], "resultados": {}}
    for m in modelos:
        if m not in instalados and m + ":latest" not in instalados:
            print(f"⚠️  {m} no está en Ollama, lo salto."); continue
        print(f"\n🧑‍🎓 {m}")
        filas = []
        for t in tareas:
            try:
                texto, seg = llamar(m, t["enunciado"])
            except Exception as e:
                texto, seg = f"ERROR: {e}", 0.0
            r = ejecutar(extraer_codigo(texto), t["pruebas"], img)
            completa = r["ok"] == r["total"] and "error" not in r
            print(f"  {'✅' if completa else '❌'} T{t['id']:>2} {t['nombre']:<26} "
                  f"{r['ok']}/{r['total']}  {seg:5.0f}s  {r.get('error','')[:60]}")
            filas.append({"tarea": t["id"], "completa": completa, "segundos": round(seg, 1),
                          **r, "respuesta": texto})
            todo["resultados"][m] = filas
            salida.write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
        descargar(m)

    print("\n══════════ RESULTADO ══════════")
    print(f"{'modelo':<24}{'tareas':>8}{'pruebas':>10}{'tiempo':>9}")
    orden = sorted(todo["resultados"].items(),
                   key=lambda kv: (-sum(f["completa"] for f in kv[1]), -sum(f["ok"] for f in kv[1])))
    for m, fs in orden:
        print(f"{m:<24}{sum(f['completa'] for f in fs):>5}/{len(fs):<2}"
              f"{sum(f['ok'] for f in fs):>6}/{sum(f['total'] for f in fs):<3}"
              f"{sum(f['segundos'] for f in fs):>8.0f}s")
    if orden:
        print(f"\n🏆 Gana: {orden[0][0]}")
    print(f"📄 Detalle (incluye respuestas completas): {salida}")

def main():
    ap = argparse.ArgumentParser(description="Examen de programación de alumnos base")
    ap.add_argument("--modelos", nargs="+", default=["qwen3:14b", "qwen2.5-coder:14b"])
    ap.add_argument("--tareas", nargs="+", type=int)
    ap.add_argument("--verificar", action="store_true")
    a = ap.parse_args()
    tareas = [t for t in TAREAS if not a.tareas or t["id"] in a.tareas]
    img = imagen()
    if a.verificar:
        sys.exit(0 if verificar(img, tareas) else 1)
    examinar(a.modelos, tareas, img)

if __name__ == "__main__":
    main()
