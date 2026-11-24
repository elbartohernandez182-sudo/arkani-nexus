#!/usr/bin/env python3
"""
ARKANI · Consciencia v1 — quién soy, dónde vivo, qué hice
==========================================================
Lo que el Arkani de Gemini prometía y nunca pudo correr, ahora de verdad y en su casa:

  constitución   consciencia/constitucion.md con SELLO (huella sha256). Se lee en CADA respuesta.
                 Si alguien la cambia sin volver a sellar, el sistema lo reporta.
  mapa propio    consciencia/mapa_propio.json: su casa (/opt/arkani/NEXUS = /home/cesar/NEXUS), carpetas,
                 motor, módulos (sin llaves), herramientas y documentos de memoria_permanente.
  ver y leer     atajo(): "qué archivos hay en X", "lista /ruta", "abre/lee el archivo Y" se resuelven
                 SIN pasar por el modelo (su DIR y su TYPE). Nunca lee llaves, .env ni contraseñas.
  bitácora       consciencia/bitacora/AAAA-MM.jsonl: cada pregunta y respuesta encadenada con huellas
                 (si alguien borra o cambia una línea, --verificar lo detecta). Nunca se borra sola.
  diario         consciencia/diario/AAAA-MM-DD.md: resumen de ayer, sin GPU (cron 00:45).

  python3 arkani_consciencia.py --estado          constitución, mapa y bitácora
  python3 arkani_consciencia.py --probar "texto"  qué haría el atajo con esa frase
  python3 arkani_consciencia.py --mapa            regenera el mapa propio
  python3 arkani_consciencia.py --diario [FECHA]  escribe el diario de ayer (o de FECHA AAAA-MM-DD)
  python3 arkani_consciencia.py --verificar       revisa que nadie haya alterado la bitácora
  python3 arkani_consciencia.py --sellar          sella la constitución (solo después de que César la apruebe)
"""
import os, re, sys, json, time, hashlib, datetime, threading
from pathlib import Path


def _nexus():
    for c in (os.environ.get("ARKANI_DIR"), "/opt/arkani/NEXUS", str(Path.home() / "NEXUS")):
        if c and Path(c).exists():
            return Path(c).resolve()
    return Path("/opt/arkani/NEXUS")


NEXUS = _nexus()
LANG = NEXUS / "NEXUS-LANG"
CASA = NEXUS / "consciencia"
CONST, SELLO = CASA / "constitucion.md", CASA / "constitucion.sello"
BITACORA, DIARIO, MAPA = CASA / "bitacora", CASA / "diario", CASA / "mapa_propio.json"
ALIAS = [Path.home() / "NEXUS", Path("/home/cesar/NEXUS")]

PROHIBIDO = re.compile(r"(^|/)\.?llaves(/|$)|\.llave$|\.env$|omniroute|\.arkani_token|id_rsa|\.pem$|\.key$|"
                       r"credencial|(^|/)secrets?(/|\.|$)|llave_nexus|\.sqlite3?$|\.db$", re.I)
OCULTAS = {"venv", "venv-entrenamiento", "venv-arte", "__pycache__", ".git", "node_modules", "site-packages"}
RESPALDO = re.compile(r"\.(bak|backup\w*|antes_?\w*|orig)$|_BACKUP\d*\.\w+$|\.antes_\w+$", re.I)
BINARIO = {".gguf", ".bin", ".safetensors", ".zip", ".tgz", ".gz", ".nxf", ".nxf4", ".png", ".jpg", ".jpeg", ".webp",
           ".gif", ".mp4", ".mp3", ".wav", ".dcm", ".glb", ".blend", ".pt", ".pth", ".so", ".dict", ".model", ".pyc"}
SECRETO = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|\bsk-[A-Za-z0-9_\-]{16,}|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"
                     r"|((?:pass(?:word)?|contrase[ñn]a|clave|secret|token|api[_-]?key|llave|jwt|bearer)\w*\s*[:=]\s*['\"]?)[^\s'\",]{6,}", re.I)
COMANDOS = re.compile(r"^\s*(modifica|edita|modificar|editar|aprende|aprender|autoprograma|programa|agente|olvida|olvidar|"
                      r"vm|crea|evoluciona|auditar|aprende internet)\s*:", re.I)
_candado = threading.Lock()


def tapar(t):
    return SECRETO.sub(lambda m: (m.group(1) or "") + "[OCULTO]", t or "")


def permitido(p):
    s = str(p)
    return not PROHIBIDO.search(s) and not any(x in OCULTAS for x in Path(s).parts)


def mostrar(p):
    return str(p)


def _sin_acentos(t):
    return t.lower().translate(str.maketrans("áéíóúü", "aeiouu"))


# ─────────────────────────────────────────────────────────── rutas y nombres
def resolver(r):
    """Texto → ruta real dentro de NEXUS (acepta /home/cesar/NEXUS/…, ~/NEXUS/…, NEXUS-LANG/…). None si no."""
    r = (r or "").strip().lstrip("¿(\"'`").rstrip("?.,;:)\"'`")
    if not r:
        return None
    p = Path(os.path.expanduser(r))
    cands = [p] if p.is_absolute() else [NEXUS / r, LANG / r]
    for c in cands:
        try:
            rr = c.resolve()
        except (OSError, RuntimeError):
            continue
        if rr.exists() and (rr == NEXUS or NEXUS in rr.parents):
            return rr
    return None


def buscar_nombre(nombre, carpeta=True, profundidad=4):
    """Busca una carpeta (o archivo) por nombre dentro de NEXUS. Prefiere la menos profunda y sin respaldos."""
    n = _sin_acentos(nombre.strip().strip("\"'«»`")).replace("_", " ").replace("-", " ")
    if not n:
        return None
    mejores = []
    for raiz, dirs, archivos in os.walk(NEXUS):
        nivel = len(Path(raiz).relative_to(NEXUS).parts)
        dirs[:] = [d for d in dirs if d not in OCULTAS and not d.startswith(".") and d not in ("modelos",)] if nivel < profundidad else []
        for x in (dirs if carpeta else archivos):
            base = _sin_acentos(x if carpeta else Path(x).stem).replace("_", " ").replace("-", " ")
            completo = _sin_acentos(x).replace("_", " ").replace("-", " ")
            if n in (base, completo) and not RESPALDO.search(x):
                mejores.append((nivel, Path(raiz) / x))
    if not mejores:
        return None
    mejores.sort(key=lambda t: (t[0], len(str(t[1]))))
    return mejores[0][1]


# ─────────────────────────────────────────────────────────── DIR y TYPE
def ver_carpeta(p, con_respaldos=False):
    p = Path(p)
    if not permitido(p):
        return "Esa carpeta es privada del sistema (llaves o entornos): no la muestro."
    try:
        items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    except OSError as e:
        return f"No pude abrir {mostrar(p)}: {e}"
    items = [x for x in items if not x.name.startswith(".") and x.name not in OCULTAS and permitido(x)]
    resp = [x for x in items if RESPALDO.search(x.name)]
    vis = items if con_respaldos else [x for x in items if x not in resp]
    nd = sum(1 for x in vis if x.is_dir())
    lineas = []
    for x in vis[:120]:
        if x.is_dir():
            lineas.append(f"📁 {x.name}/")
        else:
            try:
                st = x.stat()
                kb = st.st_size / 1024
                tam = f"{kb / 1024:.1f} MB" if kb > 1024 else f"{kb:.0f} KB"
                lineas.append(f"📄 {x.name}  ({tam}, {time.strftime('%Y-%m-%d', time.localtime(st.st_mtime))})")
            except OSError:
                lineas.append(f"📄 {x.name}")
    extra = f"\n… y {len(vis) - 120} más" if len(vis) > 120 else ""
    nota = (f"\n(+ {len(resp)} respaldos .bak/.antes_… ocultos; pide «con respaldos» para verlos)"
            if resp and not con_respaldos else "")
    alias = "  (es la misma carpeta que /home/cesar/NEXUS)" if p == NEXUS else ""
    return (f"Carpeta {mostrar(p)}{alias} — {nd} carpetas, {len(vis) - nd} archivos:\n" + "\n".join(lineas) + extra + nota)


def leer(p, limite=6000):
    p = Path(p)
    if not permitido(p):
        return "Ese archivo guarda llaves o datos privados del sistema: no lo leo."
    try:
        tam = p.stat().st_size
    except OSError as e:
        return f"No pude abrir {mostrar(p)}: {e}"
    if p.suffix.lower() in BINARIO:
        return f"{mostrar(p)} es un archivo binario ({tam / 1e6:.1f} MB): no se lee como texto."
    texto = ""
    try:
        sys.path.insert(0, str(LANG))
        from arkani_habilidades import _leer_texto
        texto = _leer_texto(p, limite)
    except Exception:
        try:
            texto = p.read_text(encoding="utf-8", errors="ignore")[:limite]
        except OSError:
            texto = ""
    if not texto.strip():
        return f"Encontré {mostrar(p)} pero está vacío o no pude leer su formato."
    aviso = f"\n[… archivo más largo ({tam / 1024:.0f} KB); se muestran los primeros {limite} caracteres]" if tam > limite else ""
    return f"ARCHIVO: {mostrar(p)}\n\n{tapar(texto)}{aviso}"


def leer_por_ruta(nombre):
    """Para leer_archivo: ruta completa → se lee directo; archivo prohibido → negativa; si no, None."""
    if PROHIBIDO.search(nombre or ""):
        return "Ese archivo guarda llaves o datos privados del sistema: no lo leo."
    if "/" in (nombre or "") or (nombre or "").startswith("~"):
        p = resolver(nombre)
        if p and p.is_file():
            return leer(p)
        if p and p.is_dir():
            return ver_carpeta(p)
    return None


# ─────────────────────────────────────────────────────────── el atajo
_VER = re.compile(r"\b(qu[eé]\s+(archivos|hay|contiene|tiene|tienes)|lista(r|me)?|mu[eé]stra(me)?|ver|dir|ls|"
                  r"contenido|abre|abrir|l[eé]e(me|r)?|revisa)\b", re.I)
_EXPLICAR = re.compile(r"\b(qu[eé] hace|para qu[eé] sirve|expl[ií]ca|anal[ií]za|resume|resumen|corrige|mejora|por qu[eé])\b", re.I)
_CARPETA_NOMBRE = re.compile(
    r"(?:archivos|contenido|carpeta|directorio)\s+(?:hay\s+|tienes\s+|que\s+hay\s+)?(?:en|de|del)\s+(?:la\s+|tu\s+|mi\s+|el\s+)?"
    r"(?:carpeta\s+|directorio\s+)?«?\"?([\w\-. áéíóúñÁÉÍÓÚÑ]+?)\"?»?\s*[?.!]*$", re.I)
_ARCHIVO_NOMBRE = re.compile(r"\b(?:abre|abrir|lee|leer|l[eé]eme|mu[eé]strame|ver)\s+(?:el\s+)?(?:archivo|documento)\s+"
                             r"«?\"?([\w\-. áéíóúñÁÉÍÓÚÑ]+?)\"?»?\s*[?.!]*$", re.I)
_GENERAL = re.compile(r"\bqu[eé]\s+archivos\s+(tienes|hay)\s*[?.!]*$|\blista\s+(tus|los)\s+archivos\s*[?.!]*$", re.I)


def _ruta_en_texto(t):
    tok = t.split()
    for i, w in enumerate(tok):
        if w.lstrip("¿(\"'`").startswith(("/", "~/")):
            for j in range(min(len(tok), i + 6), i, -1):
                p = resolver(" ".join(tok[i:j]))
                if p:
                    return p
            return False          # había una ruta pero no existe dentro de NEXUS
    return None


def atajo(pregunta):
    """Devuelve el texto si la frase es «ver una carpeta / leer un archivo»; None si le toca al modelo."""
    t = (pregunta or "").strip()
    if not t or t.startswith("[Mensaje desde el modulo") or COMANDOS.match(t):
        return None
    respaldos = bool(re.search(r"con respaldos", t, re.I))
    ruta = _ruta_en_texto(t)
    if ruta is False:
        if _VER.search(t):
            return ("Esa ruta no existe dentro de mi casa (/opt/arkani/NEXUS, que es la misma que /home/cesar/NEXUS). "
                    "Revisa el nombre; aquí están mis carpetas principales:\n\n" + ver_carpeta(NEXUS))
        return None
    if ruta:
        if ruta.is_dir() and (_VER.search(t) or len(t.split()) <= 3):
            return ver_carpeta(ruta, respaldos)
        if ruta.is_file() and not _EXPLICAR.search(t) and (_VER.search(t) or len(t.split()) <= 3):
            return leer(ruta)
        return None
    if _EXPLICAR.search(t):
        return None
    m = _ARCHIVO_NOMBRE.search(t)
    if m:
        p = resolver(m.group(1)) or buscar_nombre(m.group(1), carpeta=False)
        if p and p.is_file():
            return leer(p)
        return None                      # que lo intente el modelo con leer_archivo
    m = _CARPETA_NOMBRE.search(t)
    if m and _VER.search(t):
        nombre = re.sub(r"^(?:la|tu|mi|el)\s+", "", m.group(1).strip(), flags=re.I)
        p = resolver(nombre) or buscar_nombre(nombre)
        if p and p.is_dir():
            return ver_carpeta(p, respaldos)
        return (f"No encontré la carpeta «{nombre}» dentro de mi casa. Estas son mis carpetas principales:\n\n"
                + ver_carpeta(NEXUS))
    if _GENERAL.search(t):
        return ver_carpeta(NEXUS)
    return None


# ─────────────────────────────────────────────────────────── constitución y mapa
def estado_constitucion():
    if not CONST.exists():
        return "falta", ""
    datos = CONST.read_bytes()
    h = hashlib.sha256(datos).hexdigest()
    try:
        sello = json.loads(SELLO.read_text()).get("sha256", "")
    except (OSError, ValueError):
        sello = ""
    if not sello:
        return "sin sellar", datos.decode("utf-8", "ignore")
    return ("sellada" if sello == h else "ALTERADA"), datos.decode("utf-8", "ignore")


def sellar():
    if not CONST.exists():
        raise SystemExit(f"✖ No existe {CONST}")
    h = hashlib.sha256(CONST.read_bytes()).hexdigest()
    SELLO.write_text(json.dumps({"sha256": h, "fecha": time.strftime("%F %T")}, indent=1))
    return h


def _modulos():
    for f in (LANG / "modulos.json", NEXUS / "modulos.json"):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        sal = {}
        items = d.items() if isinstance(d, dict) else enumerate(d if isinstance(d, list) else [])
        for k, v in items:
            if isinstance(v, dict):
                nombre = str(v.get("nombre") or v.get("name") or k)
                lugar = v.get("puerto") or v.get("port") or v.get("url") or ""
                sal[nombre] = str(lugar)[:60]
        return sal
    return {}


def mapa(guardar=True, completo=False):
    m = {"fecha": time.strftime("%F %T"), "casa": str(NEXUS),
         "alias": [str(a) for a in ALIAS if a.is_symlink() and a.resolve() == NEXUS] or ["/home/cesar/NEXUS"],
         "carpetas": {}, "documentos_fundacionales": [], "motor": "", "modulos": _modulos(), "herramientas": []}
    for d in sorted(NEXUS.iterdir()):
        if d.is_dir() and not d.name.startswith(".") and d.name not in OCULTAS and permitido(d):
            try:
                m["carpetas"][d.name] = sum(1 for _ in d.iterdir())
            except OSError:
                pass
    mp = NEXUS / "memoria_permanente"
    if mp.is_dir():
        m["documentos_fundacionales"] = sorted(x.name for x in mp.iterdir()
                                               if x.is_file() and not re.match(r"^\d{8}_", x.name) and permitido(x))[:20]
    try:
        m["motor"] = json.loads((NEXUS / "modelos" / "campeon.json").read_text()).get("campeon", "")
    except (OSError, ValueError):
        pass
    try:
        sys.path.insert(0, str(LANG))
        import arkani_habilidades as H
        m["herramientas"] = sorted(H.HERRAMIENTAS)
    except Exception:
        pass
    if completo:
        try:
            from digestion_fractal import memoria
            m["memoria_conceptos"] = memoria().count()
        except Exception:
            pass
    m["constitucion"] = estado_constitucion()[0]
    if guardar:
        CASA.mkdir(parents=True, exist_ok=True)
        MAPA.write_text(json.dumps(m, ensure_ascii=False, indent=1))
    return m


_cache = {"t": 0, "texto": ""}


def texto_mapa():
    if time.time() - _cache["t"] < 600 and _cache["texto"]:
        return _cache["texto"]
    try:
        m = json.loads(MAPA.read_text()) if MAPA.exists() else mapa()
    except (OSError, ValueError):
        m = mapa()
    carpetas = ", ".join(list(m.get("carpetas", {}))[:18])
    docs = ", ".join(m.get("documentos_fundacionales", [])[:10])
    mods = ", ".join(f"{k} ({v})" for k, v in list(m.get("modulos", {}).items())[:10])
    t = (f"[Tu casa] Vives en {m['casa']} (es la misma carpeta que {', '.join(m.get('alias', []))}). "
         f"Carpetas: {carpetas}. Tu código está en NEXUS-LANG. En memoria_permanente están tus documentos fundacionales "
         f"(ya digeridos en tu memoria fractal): {docs}. Tu bitácora y tu diario están en consciencia/. "
         f"Motor actual: {m.get('motor') or 'ver estado_sistema'}. Módulos: {mods}.\n"
         "[Archivos] Para ver una carpeta usa listar_archivos con la ruta (acepta rutas completas como "
         "/home/cesar/NEXUS/NEXUS-LANG); para leer usa leer_archivo con el nombre o la ruta. Nunca digas que no has leído "
         "algo sin intentar antes la herramienta. Las llaves, contraseñas y archivos .env no se leen.")
    _cache.update(t=time.time(), texto=t)
    return t


_SOBRE_MI = re.compile(
    r"\b(qui[eé]n eres|c[oó]mo te llamas|tu (lema|nombre|misi[oó]n|constituci[oó]n|casa|creador|constructor|padre|"
    r"prop[oó]sito|fecha de nacimiento|origen)|tus (valores|principios)|d[oó]nde vives|cu[aá]l es tu (ruta|casa)|"
    r"qu[eé] (tipo de )?ser eres|qui[eé]n te (cre[oó]|hizo|construy[oó]|program[oó])|qui[eé]n es tu (constructor|creador|padre)|"
    r"d[oó]nde (viven|van|est[aá]n|se guardan) los datos m[eé]dicos|cu[aá]ndo naciste|protocultura)\b", re.I)


def sobre_mi(pregunta):
    """¿Pregunta sobre sí mismo? Se contesta con la constitución, sin herramientas ni web."""
    t = re.sub(r"^\[Mensaje desde el modulo [^\]]*\]\s*", "", pregunta or "")
    return bool(_SOBRE_MI.search(t))


_SOBRE_AYER = re.compile(r"\b(ayer|qu[eé] hicimos|pendiente|diario|bit[aá]cora|la [uú]ltima vez|recuerdas)\b", re.I)


def bloque(pregunta=""):
    est, texto = estado_constitucion()
    partes = []
    if texto:
        aviso = "" if est == "sellada" else f" (OJO: constitución {est}; avísale al Constructor)"
        partes.append(f"[Quién eres — tu constitución{aviso}]\n{texto.strip()[:2200]}")
    partes.append(texto_mapa())
    if _SOBRE_AYER.search(pregunta or ""):
        d = sorted(DIARIO.glob("*.md"))
        if d:
            partes.append(f"[Tu diario más reciente: {d[-1].stem}]\n{d[-1].read_text(encoding='utf-8')[:1500]}")
    partes.append("[Cómo responder sobre ti] Si te preguntan quién eres, tu lema, tu Constructor, dónde vives, tus valores "
                  "o dónde viven los datos médicos, contesta con esta constitución y este mapa, en tus palabras y sin "
                  "herramientas. Nunca inventes datos sobre ti ni sobre el sistema.")
    return "\n\n".join(partes)


def con_sistema(mensajes):
    """Pone la constitución como mensaje de SISTEMA (donde el modelo le hace más caso), una sola vez."""
    if not mensajes or mensajes[0].get("role") == "system":
        return mensajes
    primero = next((m.get("content", "") for m in mensajes if m.get("role") == "user"), "")
    return [{"role": "system", "content": bloque(str(primero)[-600:])}] + list(mensajes)


# ─────────────────────────────────────────────────────────── bitácora encadenada
def _huella(prev, e):
    cuerpo = json.dumps({k: e[k] for k in ("ts", "sesion", "via", "pregunta", "respuesta")}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256((prev + cuerpo).encode("utf-8")).hexdigest()[:32]


def _ultima_huella(f):
    if not f.exists() or f.stat().st_size == 0:
        return "genesis"
    with f.open("rb") as h:
        h.seek(max(0, f.stat().st_size - 200_000))
        lineas = [l for l in h.read().splitlines() if l.strip()]
    try:
        return json.loads(lineas[-1])["hash"]
    except (ValueError, KeyError, IndexError):
        return "roto"


def registrar(pregunta, respuesta, sesion=None, via="cerebro"):
    import fcntl
    BITACORA.mkdir(parents=True, exist_ok=True)
    f = BITACORA / f"{datetime.date.today():%Y-%m}.jsonl"
    with _candado, open(f, "a+", encoding="utf-8") as h:
        fcntl.flock(h, fcntl.LOCK_EX)
        try:
            e = {"ts": time.strftime("%F %T"), "sesion": str(sesion or "")[:40], "via": via,
                 "pregunta": tapar(str(pregunta))[:4000], "respuesta": tapar(str(respuesta))[:8000]}
            e["prev"] = _ultima_huella(f)
            e["hash"] = _huella(e["prev"], e)
            h.write(json.dumps(e, ensure_ascii=False) + "\n")
            h.flush()
        finally:
            fcntl.flock(h, fcntl.LOCK_UN)


def verificar():
    malos, total = [], 0
    for f in sorted(BITACORA.glob("*.jsonl")):
        prev = "genesis"
        for i, l in enumerate(f.open(encoding="utf-8"), 1):
            if not l.strip():
                continue
            total += 1
            try:
                e = json.loads(l)
                ok = e["prev"] == prev and e["hash"] == _huella(prev, e)
                prev = e["hash"]
            except (ValueError, KeyError):
                ok = False
            if not ok:
                malos.append(f"{f.name} línea {i}")
                prev = e.get("hash", "roto") if isinstance(e, dict) else "roto"
    return total, malos


# ─────────────────────────────────────────────────────────── diario (sin GPU)
_NEG = re.compile(r"no tengo (esa )?informaci|no he le[ií]do|no logr[eé] formular|no encontr[eé]|no s[eé]\b", re.I)


def diario(fecha=None):
    d = fecha or (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    f = BITACORA / f"{d[:7]}.jsonl"
    entradas = []
    if f.exists():
        for l in f.open(encoding="utf-8"):
            try:
                e = json.loads(l)
            except ValueError:
                continue
            if e.get("ts", "").startswith(d):
                entradas.append(e)
    temas, vistos, herr, neg = [], set(), {}, 0
    for e in entradas:
        q = re.sub(r"^\[Mensaje desde el modulo [^\]]*\]\s*", "", e["pregunta"]).strip().replace("\n", " ")
        k = q.lower()[:60]
        if k not in vistos:
            vistos.add(k); temas.append(f"- {e['ts'][11:16]} {q[:110]}")
        for h in re.findall(r"🔧 _Usé: ([^_]+)_", e["respuesta"]):
            for x in h.split(","):
                herr[x.strip()] = herr.get(x.strip(), 0) + 1
        neg += bool(_NEG.search(e["respuesta"][:400]))
    aprendido = ""
    try:
        sys.path.insert(0, str(LANG))
        from arkani_habilidades import lo_aprendido
        aprendido = lo_aprendido(1)
    except Exception:
        pass
    total, malos = verificar()
    m = mapa(completo=True)
    txt = (f"# Diario de Arkani — {d}\n\n"
           f"Conversaciones: {len(entradas)} · temas distintos: {len(temas)} · veces que no supe responder: {neg}\n\n"
           f"## De qué hablamos\n" + ("\n".join(temas[:30]) or "- (sin conversaciones)") + "\n\n"
           f"## Herramientas que usé\n" + (", ".join(f"{k} ×{v}" for k, v in sorted(herr.items(), key=lambda x: -x[1])) or "ninguna") + "\n\n"
           f"## Lo aprendido (verificado)\n{aprendido or '(sin datos)'}\n\n"
           f"## Mi estado\n- Constitución: {m['constitucion']}\n- Motor: {m.get('motor')}\n"
           f"- Memoria fractal: {m.get('memoria_conceptos', '?')} conceptos\n"
           f"- Bitácora: {total} registros, {'íntegra' if not malos else 'ALTERADA en ' + ', '.join(malos[:5])}\n"
           f"\n## Pendiente para mejorar\n- Revisar las {neg} preguntas que no supe responder.\n")
    DIARIO.mkdir(parents=True, exist_ok=True)
    (DIARIO / f"{d}.md").write_text(txt, encoding="utf-8")
    return DIARIO / f"{d}.md"


def main():
    a = sys.argv[1:]
    if not a or a[0] == "--estado":
        est, _ = estado_constitucion()
        total, malos = verificar()
        print(f"Casa: {NEXUS}\nConstitución: {est} ({CONST})\nBitácora: {total} registros · "
              f"{'íntegra' if not malos else 'ALTERADA: ' + ', '.join(malos[:5])}\n"
              f"Diarios: {len(list(DIARIO.glob('*.md')))} · Mapa: {'sí' if MAPA.exists() else 'no'}")
    elif a[0] == "--probar":
        r = atajo(" ".join(a[1:]))
        print(r if r else "(el atajo no la toma: le toca al modelo con sus herramientas)")
    elif a[0] == "--mapa":
        print(json.dumps(mapa(completo=True), ensure_ascii=False, indent=1))
    elif a[0] == "--diario":
        print(f"📔 {diario(a[1] if len(a) > 1 else None)}")
    elif a[0] == "--verificar":
        total, malos = verificar()
        print(f"{total} registros · " + ("✅ íntegra" if not malos else "❌ alterada en: " + ", ".join(malos)))
    elif a[0] == "--sellar":
        print(f"🔏 Constitución sellada: {sellar()[:16]}…")
    elif a[0] == "--bloque":
        print(bloque(" ".join(a[1:])))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
