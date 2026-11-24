"""blender_comun.py — piezas compartidas: sandbox Docker de Blender, pedir script al maestro, guardias."""
import os, re, json, time, uuid, shutil, tempfile, subprocess, urllib.request, urllib.error
from pathlib import Path

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
IMAGEN = os.environ.get("ARKANI_BLENDER_IMAGEN", "arkani-sandbox-blender")

REGLAS = """Reglas (Blender 5.2, módulo bpy):
- La escena EMPIEZA VACÍA (sin cubo, cámara ni luz). Crea todo con bpy.ops.mesh.primitive_* o bmesh.
- Ponle nombre claro a cada objeto (obj.name = "...").
- Materiales: mat = bpy.data.materials.new("Nombre"). En Blender 5 los nodos ya vienen activos:
  NO uses mat.use_nodes; usa mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value.
- No renderices, no abras ni guardes .blend, no uses os, subprocess, sockets ni internet.
- Al final exporta: bpy.ops.export_scene.gltf(filepath="/salida/escena.glb", export_format="GLB")
- PRUEBAS: de 3 a 6 assert sobre bpy.data (nombres, cuántos objetos, materiales, medidas aproximadas)
  y que exista /salida/escena.glb (import os). Las pruebas NO modifican la escena.
Formato EXACTO de tu respuesta:
### MODULO
```python
(script)
```
### PRUEBAS
```python
(asserts)
```"""

PROHIBIDO = re.compile(r"\b(subprocess|socket|urllib|requests|shutil\.rmtree|os\.system|os\.remove|__import__|eval\()", re.I)


def ocupado_gpu():
    """True si se está entrenando o graduando: entonces nadie más usa la GPU."""
    r = subprocess.run("pgrep -f '[e]ntrenar_alpha1|[g]raduacion.py'", shell=True, capture_output=True)
    return r.returncode == 0


def pedir(modelo, prompt, temperatura=0.4, limite=900):
    """Pide texto a Ollama. A los modelos que "piensan" (Qwen 3.x) se les pide responder sin el pensamiento
    largo (think=false): si no, gastan todos los tokens pensando y la respuesta llega vacía."""
    def _llamar(con_think):
        cuerpo = {"model": modelo, "prompt": prompt, "stream": False,
                  "options": {"temperature": temperatura, "num_ctx": 12288, "num_predict": 6000}}
        if con_think:
            cuerpo["think"] = False
        req = urllib.request.Request(OLLAMA + "/api/generate", data=json.dumps(cuerpo).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=limite) as r:
            return json.loads(r.read())
    try:
        d = _llamar(True)
    except urllib.error.HTTPError as e:          # modelos sin modo "pensar": se pide normal
        if e.code != 400:
            raise
        d = _llamar(False)
    texto = d.get("response", "") or ""
    if not texto.strip() and d.get("thinking"):
        texto = d["thinking"]                    # último recurso: a veces el código quedó dentro del pensamiento
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.S).strip()


def bloques(texto):
    """Acepta variantes: ### MODULO / ## MÓDULO / **MODULO**, y ```python / ```py / ``` sin lenguaje."""
    cab = r"(?:#{1,4}\s*|\*\*)?\s*NOMBRE\b[^\n]*\n"
    cod = r"```[a-zA-Z0-9]*\s*\n(.*?)```"
    m = re.search(cab.replace("NOMBRE", r"M[OÓ]DULO") + r".*?" + cod + r".*?" + cab.replace("NOMBRE", "PRUEBAS") + r".*?" + cod, texto, re.S | re.I)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    codigos = re.findall(cod, texto, re.S)       # sin encabezados pero con dos bloques: script y luego pruebas
    if len(codigos) == 2 and "assert" in codigos[1] and "assert" not in codigos[0]:
        return codigos[0].strip(), codigos[1].strip()
    return None, None


def guardar_fallo(texto, motivo):
    """Guarda las últimas respuestas que no se pudieron leer, para revisar el formato del maestro."""
    try:
        f = Path("/opt/arkani/NEXUS/memoria_fractal/destilacion/blender_fallos.jsonl")
        lineas = f.read_text(encoding="utf-8").splitlines()[-19:] if f.exists() else []
        lineas.append(json.dumps({"motivo": motivo, "inicio": texto[:1500], "fin": texto[-800:], "largo": len(texto)}, ensure_ascii=False))
        f.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    except Exception:
        pass


def revisar_texto(modulo, pruebas):
    if not modulo or not pruebas:
        return "no encontré los bloques ### MODULO y ### PRUEBAS"
    if PROHIBIDO.search(modulo):
        return "el script usa algo prohibido (subprocess, sockets, internet, borrar archivos…)"
    if "export_scene.gltf" not in modulo:
        return "el script no exporta /salida/escena.glb con bpy.ops.export_scene.gltf"
    if pruebas.count("assert") < 2 or "bpy.data" not in pruebas:
        return "las pruebas deben tener al menos 2 assert que revisen bpy.data"
    return None


def correr(modulo, pruebas, limite=180, guardar_glb=None):
    """Corre MODULO + PRUEBAS en el sandbox. Devuelve (ok, resumen)."""
    tmp = Path(tempfile.mkdtemp(prefix="bl_"))
    (tmp / "trabajo").mkdir(); (tmp / "salida").mkdir()
    (tmp / "trabajo" / "modulo.py").write_text(modulo, encoding="utf-8")
    (tmp / "trabajo" / "pruebas.py").write_text(pruebas, encoding="utf-8")
    os.chmod(tmp / "salida", 0o777)
    nombre = "arkani_bl_" + uuid.uuid4().hex[:8]
    simular = os.environ.get("ARNES_PY")          # solo para pruebas del kit: Python con bpy, sin Docker
    if simular:
        cmd = [simular, str(Path(__file__).with_name("arnes.py"))]
        env = dict(os.environ, ARNES_TRABAJO=str(tmp / "trabajo"), ARNES_SALIDA=str(tmp / "salida"))
    else:
        cmd = ["docker", "run", "--rm", "--name", nombre, "--network", "none", "--cpus", "4", "--memory", "6g",
               "--pids-limit", "512", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
               "--tmpfs", "/tmp:rw,size=512m", "-e", "HOME=/tmp", "--user", f"{os.getuid()}:{os.getgid()}",
               "-v", f"{tmp / 'trabajo'}:/trabajo:ro", "-v", f"{tmp / 'salida'}:/salida:rw", IMAGEN]
        env = None
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=limite, env=env)
        salida = p.stdout + p.stderr
        ok = p.returncode == 0 and "ARNES_OK" in salida
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", nombre], capture_output=True)
        ok, salida = False, f"ARNES_FALLO[tiempo]: tardó más de {limite} s"
    lineas = [l for l in salida.splitlines() if l.startswith(("ARNES_", "Traceback", "  File", "AssertionError")) or "Error" in l]
    resumen = "\n".join(lineas[-8:]) or salida[-600:]
    if ok and guardar_glb:
        glb = next((tmp / "salida").glob("*.glb"), None)
        if glb:
            Path(guardar_glb).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(glb, guardar_glb)
    shutil.rmtree(tmp, ignore_errors=True)
    return ok, resumen


def resolver(modelo, pedido, intentos=3, guardar_glb=None, log=print):
    """Pide el script al maestro, lo corre y corrige con el error. Devuelve (ok, modulo, pruebas, n_intentos)."""
    prompt = f"Escribe un script de Blender 5.2 (bpy) que haga: {pedido}\n\n{REGLAS}"
    modulo = pruebas = None
    for i in range(1, intentos + 1):
        log(f"   [{i}] {modelo} escribiendo script + pruebas…")
        crudo = pedir(modelo, prompt)
        modulo, pruebas = bloques(crudo)
        problema = revisar_texto(modulo, pruebas)
        if problema and modulo is None:
            guardar_fallo(crudo, problema)
            problema += f" (la respuesta tenía {len(crudo)} caracteres)"
        if not problema:
            log("       🧪 corriendo en el sandbox de Blender…")
            ok, resumen = correr(modulo, pruebas, guardar_glb=guardar_glb)
            if ok:
                log("       ✅ " + resumen.splitlines()[-1][:120])
                return True, modulo, pruebas, i
            problema = resumen
        log("       ❌ " + problema.replace("\n", " | ")[:300])
        prompt = (f"Escribe un script de Blender 5.2 (bpy) que haga: {pedido}\n\nTu intento anterior falló así:\n"
                  f"{problema[:1500]}\n\nTu script anterior:\n```python\n{(modulo or '')[:3000]}\n```\n"
                  f"Corrige el SCRIPT (no relajes las pruebas para que pasen).\n\n{REGLAS}")
    return False, modulo, pruebas, intentos
