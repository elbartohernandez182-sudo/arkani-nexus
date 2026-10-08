#!/usr/bin/env python3
"""
arkani_cuentas.py — Cuentas y roles de Arkani (v1)
==================================================
Roles:
  alpha    → todo (aprobar habilidades y cambios, núcleo, memoria, correo, M2M…)
  manager  → chat, taller (proponer), Office, su módulo; NO aprueba ni toca el núcleo
             ni la memoria compartida; solo ve SUS conversaciones.

Mientras no exista ningún usuario Alpha, Arkani funciona igual que antes (sin login),
para que la instalación nunca te deje fuera.

Administrar (en la terminal, dentro de NEXUS-LANG con el venv):
  python3 arkani_cuentas.py crear cesar --rol alpha
  python3 arkani_cuentas.py crear dail --rol manager --modulo NEXUS-WORLD
  python3 arkani_cuentas.py listar
  python3 arkani_cuentas.py clave dail          (cambiar contraseña)
  python3 arkani_cuentas.py desactivar dail     /  activar dail
"""
import os
import re
import sys
import json
import secrets
import getpass
import argparse
import threading
from pathlib import Path
from datetime import datetime

AQUI = Path(__file__).resolve().parent
USUARIOS = AQUI / "usuarios.json"
SECRETO = AQUI / ".secret_key"
BITACORA = AQUI / "accesos.log"
CHAT_EQUIPO = AQUI / "chat_equipo.jsonl"
NEXUS = Path("/opt/arkani/NEXUS")

# Rutas que SOLO puede usar Alpha (prefijos)
SOLO_ALPHA = (
    "/guardar_codigo", "/probar_codigo", "/aplicar_fix", "/taller/aprobar", "/taller/aprobar_cambio",
    "/vaciar_papelera", "/rag/reload", "/m2m/", "/fractal/ejecutar", "/sam/ejecutar", "/mail/",
    "/archivo", "/subir_archivo", "/conversaciones/aprender",
    "/conversaciones/desaprender", "/almacen/", "/upload_avatar", "/logs",
)
SOLO_ALPHA_POST = ("/preferencias",)
# Rutas sin login (módulos con su propia llave, página de acceso, recursos)
LIBRES = ("/login", "/logout", "/static/", "/api/modulo/", "/api/rad/", "/ping", "/favicon")
# Comandos de chat reservados a Alpha
COMANDOS_ALPHA = re.compile(r"^\s*(modifica|edita|modificar|editar|olvida|olvidar|olv[ií]date|desaprende|"
                            r"desaprender|crea|vm|auditar|aprende internet|agente)\s*:", re.I)

_por_texto = {}            # texto → usuario (para etiquetar la conversación que se guarde)
_candado = threading.Lock()


# ── almacenamiento ──────────────────────────────────────────────────────────
def cargar() -> dict:
    try:
        return json.loads(USUARIOS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def guardar(u: dict):
    tmp = USUARIOS.with_suffix(".tmp")
    tmp.write_text(json.dumps(u, indent=2, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(USUARIOS)


def activas() -> bool:
    """Las cuentas se activan cuando existe al menos un Alpha activo."""
    return any(d.get("rol") == "alpha" and d.get("activo", True) for d in cargar().values())


def _hash(clave: str) -> str:
    from werkzeug.security import generate_password_hash
    return generate_password_hash(clave)


def _verificar(h: str, clave: str) -> bool:
    from werkzeug.security import check_password_hash
    return check_password_hash(h, clave)


def _registrar_acceso(texto: str):
    try:
        with open(BITACORA, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')} {texto}\n")
    except Exception:
        pass


def secreto() -> str:
    if not SECRETO.exists():
        SECRETO.write_text(secrets.token_hex(32))
        os.chmod(SECRETO, 0o600)
    return SECRETO.read_text().strip()


# ── integración con Flask / Socket.IO ───────────────────────────────────────
PAGINA_LOGIN = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ARKANI · Acceso</title>
<style>body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:#0b0f16;
font-family:'Courier New',monospace;color:#e6edf3}.c{background:#0d1117;border:1px solid #00e5ff55;border-radius:12px;
padding:32px;width:320px;box-shadow:0 0 40px #00e5ff22}h1{color:#00e5ff;font-size:1.3em;letter-spacing:4px;margin:0 0 4px}
p{color:#8b949e;font-size:.8em;margin:0 0 20px}input{width:100%;box-sizing:border-box;margin:6px 0;padding:10px;
background:#161b22;border:1px solid #30363d;border-radius:6px;color:#e6edf3;font-family:inherit}
button{width:100%;margin-top:12px;padding:10px;background:#00e5ff22;border:1px solid #00e5ff;color:#00e5ff;
border-radius:6px;cursor:pointer;font-family:inherit;letter-spacing:2px}.e{color:#ff6b6b;font-size:.8em;min-height:1em}</style>
</head><body><form class="c" method="post"><h1>ARKANI NEXUS</h1><p>Protocolo Wardenclyffe · acceso</p>
<input name="usuario" placeholder="usuario" autofocus required><input name="clave" type="password" placeholder="contraseña" required>
<div class="e">{{ error }}</div><button>ENTRAR</button></form></body></html>"""

BARRA = ("<div id='cuentaBarra' style='position:fixed;bottom:6px;right:10px;z-index:9999;font:11px monospace;"
         "color:#8b949e;background:#0d1117cc;border:1px solid #30363d;border-radius:6px;padding:3px 8px'>"
         "👤 {u} · {r} · <a href='/logout' style='color:#00e5ff'>salir</a></div>")


def raiz_de(d: dict):
    """Carpeta donde puede navegar/editar un manager (su módulo o la ruta que le asignó Alpha)."""
    if not d:
        return None
    if d.get("rol") == "alpha":
        return Path("/")
    r = d.get("ruta") or (str(NEXUS / d["modulo"]) if d.get("modulo") else "")
    return Path(r).resolve() if r else None


def dentro(ruta: str, raiz: Path) -> bool:
    try:
        p = Path(os.path.realpath(os.path.expanduser(ruta)))
        return raiz == Path("/") or p == raiz or raiz in p.parents
    except Exception:
        return False


def usuario_actual():
    from flask import session
    u = session.get("usuario")
    d = cargar().get(u) if u else None
    if not d or not d.get("activo", True):
        return None, None
    return u, d


def registrar(app, socketio, on_mensaje=None, on_cambio=None):
    from flask import request, session, redirect, jsonify, render_template_string

    app.config["SECRET_KEY"] = secreto()
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = ""
        if request.method == "POST":
            u = request.form.get("usuario", "").strip().lower()
            d = cargar().get(u)
            if d and d.get("activo", True) and _verificar(d["hash"], request.form.get("clave", "")):
                session.clear()
                session["usuario"] = u
                session.permanent = True
                _registrar_acceso(f"ENTRADA {u} desde {request.remote_addr}")
                return redirect("/")
            _registrar_acceso(f"FALLIDO {u} desde {request.remote_addr}")
            error = "Usuario o contraseña incorrectos."
        return render_template_string(PAGINA_LOGIN, error=error)

    @app.route("/logout")
    def logout():
        _registrar_acceso(f"SALIDA {session.get('usuario')}")
        session.clear()
        return redirect("/login")

    @app.route("/cuenta")
    def cuenta():
        u, d = usuario_actual()
        return jsonify({"cuentas_activas": activas(), "usuario": u,
                        "rol": (d or {}).get("rol"), "modulo": (d or {}).get("modulo")})

    @app.route("/cuentas/info")
    def cuentas_info():
        u, d = usuario_actual()
        raiz = raiz_de(d)
        return jsonify({"usuario": u, "rol": (d or {}).get("rol"),
                        "raiz": str(raiz) if raiz and str(raiz) != "/" else "/opt/arkani/NEXUS"})

    @app.route("/cuentas/ui.js")
    def cuentas_ui():
        from flask import Response
        r = Response(UI_JS, mimetype="application/javascript")
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/modulo/leer")
    def modulo_leer():
        u, d = usuario_actual()
        ruta = request.args.get("ruta", "")
        raiz = raiz_de(d) if activas() else Path("/")
        if not raiz or not ruta or not dentro(ruta, raiz):
            return jsonify({"error": "🔒 Fuera de tu carpeta"}), 403
        p = Path(os.path.realpath(ruta))
        if not p.is_file():
            return jsonify({"error": "No es archivo"}), 404
        if p.stat().st_size > 2_000_000:
            return jsonify({"error": "Archivo demasiado grande para editar aquí"}), 400
        return jsonify({"ruta": str(p), "nombre": p.name, "contenido": p.read_text(encoding="utf-8", errors="replace")})

    @app.route("/modulo/lista")
    def modulo_lista():
        u, d = usuario_actual()
        raiz_permitida = raiz_de(d) if activas() else Path("/")
        base = request.args.get("raiz") or (str(raiz_permitida) if raiz_permitida and str(raiz_permitida) != "/" else "")
        if not base or not raiz_permitida or not dentro(base, raiz_permitida):
            return jsonify({"error": "🔒 Fuera de tu carpeta", "archivos": []}), 403
        ext = {".py", ".js", ".ts", ".html", ".css", ".json", ".md", ".txt", ".cs", ".sh", ".yaml", ".yml",
               ".shader", ".xml", ".csv"}
        salida, b = [], Path(os.path.realpath(base))
        for r, dirs, files in os.walk(b):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x not in
                       ("__pycache__", "venv", "node_modules", "Library", "Temp", "Obj", "obj", "Build", "Logs")]
            for f in files:
                if Path(f).suffix.lower() in ext:
                    salida.append(str(Path(r) / f))
            if len(salida) > 800:
                break
        salida.sort()
        return jsonify({"raiz": str(b), "archivos": salida})

    @app.route("/modulo/guardar", methods=["POST"])
    def modulo_guardar():
        u, d = usuario_actual()
        datos = request.json or {}
        ruta, contenido = datos.get("ruta", ""), datos.get("contenido", "")
        raiz = raiz_de(d) if activas() else Path("/")
        if not raiz or not ruta or not dentro(ruta, raiz):
            return jsonify({"ok": False, "mensaje": "🔒 Solo puedes guardar dentro de tu carpeta."}), 403
        if len(contenido.encode("utf-8")) > 2_000_000:
            return jsonify({"ok": False, "mensaje": "Archivo demasiado grande para editar aquí."}), 400
        p = Path(os.path.realpath(ruta))
        try:
            if p.exists():
                resp = p.parent / ".respaldos"
                resp.mkdir(exist_ok=True)
                (resp / f"{p.name}.{datetime.now():%Y%m%d_%H%M%S}").write_bytes(p.read_bytes())
            p.write_text(contenido, encoding="utf-8")
        except Exception as e:
            return jsonify({"ok": False, "mensaje": f"No pude guardar: {e}"}), 500
        _registrar_acceso(f"GUARDO {u or 'sin-cuentas'} {p}")
        return jsonify({"ok": True, "mensaje": f"💾 Guardado (respaldo en .respaldos/): {p.name}"})

    # ── Chat del equipo (FraChat v2): persistente, con @arkani ──
    @app.route("/equipo/mensajes")
    def equipo_mensajes():
        desde = int(request.args.get("desde", 0) or 0)
        msgs = []
        try:
            for n, l in enumerate(CHAT_EQUIPO.read_text(encoding="utf-8").splitlines(), 1):
                if n > desde:
                    m = json.loads(l); m["id"] = n; msgs.append(m)
        except Exception:
            pass
        return jsonify({"mensajes": msgs[-200:]})

    def _publicar(de, texto):
        with _candado:
            with open(CHAT_EQUIPO, "a", encoding="utf-8") as f:
                f.write(json.dumps({"de": de, "texto": texto[:4000],
                                    "fecha": datetime.now().strftime("%d/%m %H:%M")}, ensure_ascii=False) + "\n")

    @app.route("/equipo/enviar", methods=["POST"])
    def equipo_enviar():
        u, d = usuario_actual()
        texto = ((request.json or {}).get("texto") or "").strip()
        if not texto:
            return jsonify({"ok": False})
        autor = u or "cesar"
        _publicar(autor, texto)
        m = re.match(r"^@arkani[\s,:]+(.+)$", texto, re.I | re.S)
        if m:
            pregunta = m.group(1).strip()
            if activas() and (d or {}).get("rol") != "alpha" and COMANDOS_ALPHA.match(pregunta):
                _publicar("ARKANI", "🔒 Ese comando solo lo puede usar el Alpha.")
            else:
                def responder():
                    try:
                        import arkani_bridge
                        motor = getattr(sys.modules.get("__main__"), "arkani", None)
                        _publicar("ARKANI", str(arkani_bridge.procesar(pregunta, engine=motor)))
                    except Exception as e:
                        _publicar("ARKANI", f"⚠️ No pude responder: {e}")
                threading.Thread(target=responder, daemon=True).start()
        return jsonify({"ok": True})

    @app.before_request
    def proteger():
        if not activas():
            return None
        ruta = request.path
        if ruta.startswith(LIBRES):
            return None
        u, d = usuario_actual()
        if not u:
            if request.method == "GET" and ruta == "/":
                return redirect("/login")
            return jsonify({"error": "Inicia sesión"}), 401
        if d.get("rol") != "alpha" and ruta.startswith("/explorador/"):
            raiz = raiz_de(d)
            if not raiz:
                return jsonify({"error": "No tienes carpeta asignada"}), 403
            objetivo = request.args.get("ruta") or request.args.get("directorio")
            if not objetivo or objetivo.startswith("~"):
                from urllib.parse import urlencode
                clave = "directorio" if ruta.endswith("buscar") else "ruta"
                args = dict(request.args); args[clave] = str(raiz)
                return redirect(ruta + "?" + urlencode(args))
            if not dentro(objetivo, raiz):
                return jsonify({"error": f"Solo puedes explorar tu carpeta: {raiz}"}), 403
        if d.get("rol") != "alpha":
            if ruta.startswith(SOLO_ALPHA) or (request.method == "POST" and ruta.startswith(SOLO_ALPHA_POST)):
                return jsonify({"error": "Solo el Alpha puede hacer esto", "ok": False,
                                "mensaje": "🔒 Solo el Alpha puede hacer esto."}), 403
        return None

    @app.after_request
    def barra_usuario(resp):
        try:
            if activas() and request.path == "/" and resp.mimetype == "text/html":
                u, d = usuario_actual()
                if u:
                    html = resp.get_data(as_text=True)
                    i = html.rfind("</body>")
                    if i != -1:
                        resp.set_data(html[:i] + BARRA.format(u=u, r=d.get("rol"))
                                      + '<script src="/cuentas/ui.js"></script>' + html[i:])
        except Exception:
            pass
        return resp

    # Chat: verifica sesión y comandos reservados; recuerda quién preguntó
    if on_mensaje is not None:
        def mensaje_con_cuenta(data):
            if activas():
                u, d = usuario_actual()
                from flask_socketio import emit
                texto = (data or {}).get("texto", "")
                if not u:
                    emit("respuesta", {"texto": "🔒 Tu sesión terminó. Recarga la página para entrar.",
                                       "action": "", "param": "", "nav_tab": "", "timestamp": ""})
                    return
                if d.get("rol") != "alpha" and COMANDOS_ALPHA.match(texto):
                    emit("respuesta", {"texto": "🔒 Ese comando solo lo puede usar el Alpha.",
                                       "action": "", "param": "", "nav_tab": "", "timestamp": ""})
                    return
                with _candado:
                    _por_texto[texto.strip()] = u
            return on_mensaje(data)
        socketio.on_event("mensaje", mensaje_con_cuenta)

    # Propuestas de cambio a archivos: solo Alpha (los managers editan su módulo con Cline)
    if on_cambio is not None:
        def cambio_con_cuenta(data):
            if activas():
                u, d = usuario_actual()
                if not u or d.get("rol") != "alpha":
                    from flask_socketio import emit
                    emit("taller_evento", {"evento": "error", "mensaje": "🔒 Solo el Alpha puede modificar archivos."})
                    return
            return on_cambio(data)
        socketio.on_event("cambio_iniciar", cambio_con_cuenta)

    # Etiquetar cada conversación nueva con su autor
    try:
        import arkani_bridge
        original = arkani_bridge.procesar

        def procesar_con_autor(texto, engine=None):
            antes = len(engine.mem.memoria.get("conversaciones", [])) if engine else 0
            r = original(texto, engine=engine)
            try:
                with _candado:
                    autor = _por_texto.pop(texto.strip(), None)
                convs = engine.mem.memoria.get("conversaciones", []) if engine else []
                if autor and len(convs) > antes:
                    for c in convs[antes:]:
                        c.setdefault("usuario", autor)
                    engine.mem.guardar()
            except Exception:
                pass
            return r
        arkani_bridge.procesar = procesar_con_autor
    except Exception as e:
        print(f"⚠️ No pude etiquetar conversaciones por usuario: {e}")

    print(f"🔐 Cuentas: {'ACTIVAS' if activas() else 'inactivas (crea un Alpha para activarlas)'}")


UI_JS = r"""
(function(){
let INFO={rol:'alpha',raiz:'/opt/arkani/NEXUS',usuario:''};
const esc=t=>String(t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
fetch('/cuentas/info').then(r=>r.json()).then(d=>{INFO=d;iniciar();}).catch(()=>{});
function iniciar(){
  // ── Explorador: los managers arrancan en su carpeta ──
  if(typeof explorerNavegar==='function'){
    const nav=explorerNavegar;
    window.explorerNavegar=function(r){ if(INFO.rol!=='alpha'&&(!r||r.startsWith('~')))r=INFO.raiz; return nav(r); };
  }
  const t=document.getElementById('explorerContentTitle');
  if(t&&!document.getElementById('cuentaBtns')){
    const b=document.createElement('span');b.id='cuentaBtns';b.style.cssText='float:right;display:flex;gap:6px';
    const est='padding:3px 8px;border-radius:5px;cursor:pointer;background:#0d1117;font:11px monospace;';
    b.innerHTML='<button id="cbMia" style="'+est+'border:1px solid #00e5ff;color:#00e5ff">📁 Mi carpeta</button>'+
      '<button id="cbEdit" style="'+est+'border:1px solid #ffcc00;color:#ffcc00">✏️ Editar</button>'+
      '<button id="cbSave" style="'+est+'border:1px solid #00ff88;color:#00ff88;display:none">💾 Guardar</button>';
    t.parentNode.insertBefore(b,t);
    document.getElementById('cbMia').onclick=()=>explorerNavegar(INFO.raiz);
    document.getElementById('cbEdit').onclick=editar;
    document.getElementById('cbSave').onclick=guardar;
  }
  chatEquipo();
  editorModulos();
}
function editar(){
  if(typeof explorerArchivoActual==='undefined'||!explorerArchivoActual){alert('Primero abre un archivo.');return;}
  const v=document.getElementById('explorerViewer');
  v.innerHTML='<textarea id="cbArea" spellcheck="false" style="width:100%;height:60vh;background:#0b0f16;color:#e6edf3;border:1px solid #30363d;font:12px monospace;padding:8px;box-sizing:border-box"></textarea>';
  document.getElementById('cbArea').value='Cargando…';
  fetch('/modulo/leer?ruta='+encodeURIComponent(explorerArchivoActual)).then(r=>r.json()).then(d=>{
    if(d.error){alert(d.error);return;} document.getElementById('cbArea').value=d.contenido; explorerContenidoActual=d.contenido;});
  document.getElementById('cbSave').style.display='inline-block';
}
async function guardar(){
  const a=document.getElementById('cbArea');if(!a)return;
  const r=await fetch('/modulo/guardar',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ruta:explorerArchivoActual,contenido:a.value})});
  const d=await r.json();alert(d.mensaje||'');
  if(d.ok){explorerContenidoActual=a.value;document.getElementById('cbSave').style.display='none';
    document.getElementById('explorerViewer').textContent=a.value;}
}
// ── EDITOR por módulo ──
const MODULOS={'NEXUS-WORLD':'/opt/arkani/NEXUS/NEXUS-WORLD','SAM':'/opt/arkani/NEXUS/SAM','NEXUS-OFFICE':'/opt/arkani/NEXUS/NEXUS-OFFICE',
  'NEXUS-CAR':'/opt/arkani/NEXUS/NEXUS-CAR','NEXUS-RAD (código)':'/opt/arkani/NEXUS/nexus_rad','NEXUS-PACK':'/opt/arkani/NEXUS/NEXUS-PACK','NEXUS-LANG (núcleo)':'/opt/arkani/NEXUS/NEXUS-LANG'};
let modRaiz='';
function editorModulos(){
  const sel=document.getElementById('fileSelector');if(!sel||document.getElementById('modSelector'))return;
  const m=document.createElement('select');m.id='modSelector';m.className=sel.className;m.style.marginRight='6px';
  if(INFO.rol==='alpha'){m.innerHTML='<option value="">⚙ autogen (Arkani)</option>'+Object.entries(MODULOS).map(([n,r])=>'<option value="'+r+'">📁 '+n+'</option>').join('');}
  else{m.innerHTML='<option value="'+INFO.raiz+'">📁 '+INFO.raiz.split('/').pop()+'</option>';m.disabled=true;modRaiz=INFO.raiz;}
  sel.parentNode.insertBefore(m,sel);
  m.onchange=()=>{modRaiz=m.value;nuevoArchivo();cargarListaArchivos();};
  const lista0=window.cargarListaArchivos, abrir0=window.cargarArchivoEditor, guardar0=window.guardarCodigo;
  window.cargarListaArchivos=async function(){
    if(!modRaiz)return lista0();
    const d=await (await fetch('/modulo/lista?raiz='+encodeURIComponent(modRaiz))).json();
    sel.innerHTML='<option value="">— nuevo archivo en '+modRaiz.split('/').pop()+' —</option>';
    (d.archivos||[]).forEach(f=>{const o=document.createElement('option');o.value=f;o.textContent=f.slice(modRaiz.length+1);sel.appendChild(o);});
  };
  window.cargarArchivoEditor=async function(){
    if(!modRaiz)return abrir0();
    const ruta=sel.value;const ed=document.getElementById('codeEditor');
    if(!ruta){ed.value='';return;}
    const d=await (await fetch('/modulo/leer?ruta='+encodeURIComponent(ruta))).json();
    if(d.error){alert(d.error);return;}
    ed.value=d.contenido;const n=document.getElementById('nombreArchivo');if(n)n.value=ruta.slice(modRaiz.length+1);
    const st=document.getElementById('editorStatus');if(st)st.textContent='📁 '+ruta;
  };
  window.guardarCodigo=async function(){
    if(!modRaiz)return guardar0();
    let ruta=sel.value;
    if(!ruta){const n=(document.getElementById('nombreArchivo')||{}).value||'';
      if(!n.trim()){alert('Escribe el nombre del archivo nuevo (ej. scripts/jugador.cs)');return;}
      ruta=modRaiz+'/'+n.trim().replace(/^\/+/,'');}
    const r=await fetch('/modulo/guardar',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({ruta,contenido:document.getElementById('codeEditor').value})});
    const d=await r.json();const st=document.getElementById('editorStatus');if(st)st.textContent=d.mensaje||'';else alert(d.mensaje||'');
    if(d.ok&&!sel.value){await cargarListaArchivos();sel.value=ruta;}
  };
  if(modRaiz)cargarListaArchivos();
}
// ── Propuestas: solo pendientes y con desplazamiento ──
(function(){
  const st=document.createElement('style');st.textContent='#tallerPropuestas{max-height:240px;overflow-y:auto !important}';document.head.appendChild(st);
  const f0=window.fetch;
  window.fetch=async function(u,o){const r=await f0(u,o);
    if(typeof u==='string'&&u.startsWith('/taller/cambios')){try{const d=await r.clone().json();
      d.cambios=(d.cambios||[]).filter(c=>!c.aprobado);
      return new Response(JSON.stringify(d),{status:r.status,headers:{'Content-Type':'application/json'}});}catch(e){}}
    return r;};
  setTimeout(()=>{if(typeof tallerCargarPropuestas==='function')tallerCargarPropuestas();},800);
})();
// ── Chat del equipo ──
let ultimo=0,abierto=false,nuevos=0;
function chatEquipo(){
  if(document.getElementById('eqBtn'))return;
  const btn=document.createElement('div');btn.id='eqBtn';
  btn.style.cssText='position:fixed;bottom:6px;left:10px;z-index:9999;cursor:pointer;font:12px monospace;color:#00e5ff;background:#0d1117;border:1px solid #00e5ff88;border-radius:8px;padding:5px 10px';
  btn.textContent='💬 EQUIPO';document.body.appendChild(btn);
  const p=document.createElement('div');p.id='eqPanel';
  p.style.cssText='position:fixed;bottom:40px;left:10px;width:360px;height:460px;z-index:9999;display:none;flex-direction:column;background:#0b0f16;border:1px solid #00e5ff66;border-radius:10px;box-shadow:0 8px 30px #000c';
  p.innerHTML='<div style="padding:8px 12px;color:#00e5ff;font:bold 12px monospace;border-bottom:1px solid #ffffff14">💬 CHAT DEL EQUIPO · <span style="color:#8b949e;font-weight:normal">escribe @arkani para preguntarle</span></div>'+
    '<div id="eqLista" style="flex:1;overflow-y:auto;padding:8px 10px;font:12px monospace"></div>'+
    '<div style="display:flex;gap:6px;padding:8px;border-top:1px solid #ffffff14"><input id="eqTxt" placeholder="Mensaje…" style="flex:1;background:#161b22;border:1px solid #30363d;color:#e6edf3;border-radius:6px;padding:6px;font:12px monospace">'+
    '<button id="eqEnv" style="background:#00e5ff22;border:1px solid #00e5ff;color:#00e5ff;border-radius:6px;cursor:pointer;font:12px monospace">Enviar</button></div>';
  document.body.appendChild(p);
  btn.onclick=()=>{abierto=!abierto;p.style.display=abierto?'flex':'none';if(abierto){nuevos=0;btn.textContent='💬 EQUIPO';document.getElementById('eqTxt').focus();}};
  const enviar=async()=>{const i=document.getElementById('eqTxt');const t=i.value.trim();if(!t)return;i.value='';
    await fetch('/equipo/enviar',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({texto:t})});cargar();};
  document.getElementById('eqEnv').onclick=enviar;
  document.getElementById('eqTxt').addEventListener('keydown',e=>{if(e.key==='Enter')enviar();});
  cargar();setInterval(cargar,4000);
}
async function cargar(){
  try{const d=await (await fetch('/equipo/mensajes?desde='+ultimo)).json();const L=document.getElementById('eqLista');
    (d.mensajes||[]).forEach(m=>{ultimo=Math.max(ultimo,m.id);const yo=m.de===INFO.usuario;const ark=m.de==='ARKANI';
      const div=document.createElement('div');div.style.cssText='margin:6px 0;padding:6px 8px;border-radius:8px;white-space:pre-wrap;'+
        (yo?'background:#00e5ff18;margin-left:30px':ark?'background:#00ff8814;border:1px solid #00ff8833':'background:#ffffff0a;margin-right:30px');
      div.innerHTML='<b style="color:'+(ark?'#00ff88':yo?'#00e5ff':'#ffcc00')+'">'+esc(m.de)+'</b> <span style="color:#666;font-size:10px">'+esc(m.fecha)+'</span><br>'+esc(m.texto);
      L.appendChild(div);if(!abierto&&!yo)nuevos++;});
    if(d.mensajes&&d.mensajes.length)L.scrollTop=L.scrollHeight;
    if(nuevos&&!abierto)document.getElementById('eqBtn').textContent='💬 EQUIPO ('+nuevos+')';
  }catch(e){}
}
})();
"""


# ── terminal ────────────────────────────────────────────────────────────────
def _pedir_clave() -> str:
    while True:
        c1 = getpass.getpass("Contraseña (mínimo 8): ")
        if len(c1) < 8:
            print("Muy corta."); continue
        if c1 != getpass.getpass("Repite la contraseña: "):
            print("No coinciden."); continue
        return c1


def main():
    ap = argparse.ArgumentParser(description="Cuentas de Arkani")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crear"); c.add_argument("usuario"); c.add_argument("--rol", choices=["alpha", "manager"], required=True)
    c.add_argument("--modulo", default=""); c.add_argument("--nombre", default="")
    sub.add_parser("listar")
    for n in ("clave", "desactivar", "activar", "borrar"):
        s = sub.add_parser(n); s.add_argument("usuario")
    r = sub.add_parser("ruta"); r.add_argument("usuario"); r.add_argument("carpeta")
    a = ap.parse_args()
    u = cargar()
    nombre = getattr(a, "usuario", "").strip().lower()
    if a.cmd == "crear":
        if nombre in u:
            sys.exit(f"Ya existe {nombre}.")
        u[nombre] = {"hash": _hash(_pedir_clave()), "rol": a.rol, "modulo": a.modulo,
                     "nombre": a.nombre or nombre, "activo": True,
                     "creado": datetime.now().isoformat(timespec="seconds")}
        guardar(u); print(f"✅ {nombre} creado como {a.rol}" + (f" · módulo {a.modulo}" if a.modulo else ""))
    elif a.cmd == "listar":
        for k, d in u.items():
            print(f"{k:12} {d['rol']:8} {d.get('modulo',''):14} {'activo' if d.get('activo', True) else 'DESACTIVADO'}  {d.get('ruta','')}")
        print(f"Cuentas {'ACTIVAS' if activas() else 'inactivas'}")
    elif nombre not in u:
        sys.exit(f"No existe {nombre}.")
    elif a.cmd == "clave":
        u[nombre]["hash"] = _hash(_pedir_clave()); guardar(u); print("✅ Contraseña cambiada")
    elif a.cmd in ("desactivar", "activar"):
        u[nombre]["activo"] = a.cmd == "activar"; guardar(u); print(f"✅ {nombre} {a.cmd}do")
    elif a.cmd == "ruta":
        u[nombre]["ruta"] = str(Path(a.carpeta).resolve()); guardar(u)
        print(f"✅ {nombre} ahora trabaja en {u[nombre]['ruta']}")
    elif a.cmd == "borrar":
        if u[nombre]["rol"] == "alpha" and sum(d["rol"] == "alpha" for d in u.values()) == 1:
            sys.exit("No puedes borrar al único Alpha.")
        del u[nombre]; guardar(u); print(f"✅ {nombre} borrado")


if __name__ == "__main__":
    main()
