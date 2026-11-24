#!/usr/bin/env python3
"""
ARKANI · Núcleo M2M v3 (consenso Gemini · DeepSeek · Muse · Claude)
====================================================================
Cómo viaja un mensaje (todo lo de la cabecera va FIRMADO):

  AK | v3 | huella_dict(4) | ts_ms(8) | nonce(12) | largo(4) | firma Ed25519(64) | zstd(JSON con diccionario)
  JSON = {"tipo": …, "origen": …, "destino": …, "cuerpo": {…}}   (lo que escribe el modelo es el cuerpo)

Qué protege y por qué (cada punto tiene su prueba en test_seguridad_m2m.py):
  · firma de TODOS los nodos (Alpha y Betas), atada a versión‖diccionario‖ts‖nonce‖origen‖destino‖cuerpo
  · repetición: ts ±60 s + caché de nonces (un mensaje capturado no sirve dos veces)
  · destino equivocado: un mensaje para beta_memo no lo acepta beta_dail
  · bomba de descompresión: nunca se descomprimen más de 64 KB
  · esquema estricto por tipo: campos de más, herramientas fuera de lista, textos gigantes → rechazo
  · llaves revocables y roles: solo el Alpha manda «actualizacion» y «moderacion»
  · diccionario distinto → error claro con las dos huellas
  · salida: nada de llaves/contraseñas a nadie y nada médico a los Betas
  · sin código ejecutable entre nodos: solo acciones declarativas de la lista permitida

Uso:
  python3 m2m_v3.py --llave alpha --rol alpha     crea la llave del Alpha (privada chmod 600)
  python3 m2m_v3.py --llave beta_dail             crea la llave de un Beta
  python3 m2m_v3.py --llaves                      lista llaves públicas (nunca muestra privadas)
  python3 m2m_v3.py --revocar beta_dail           revoca una llave
  python3 m2m_v3.py --medir                       mide bytes: JSON plano vs zstd vs M2M v3
Rutas: ARKANI_M2M_DIR (por defecto /opt/arkani/NEXUS/memoria_fractal/m2m)
"""
import os, io, re, json, time, struct, hashlib, secrets, argparse, threading
from pathlib import Path

VERSION = 3
VERSIONES_ACEPTADAS = {3}
MAGIA = b"AK"
CAB = struct.Struct(">2sB4sQ12sI64s")      # magia, versión, huella, ts_ms, nonce, largo, firma
LIMITE = 64 * 1024                         # máximo descomprimido y máximo en el cable
VENTANA_S = 60
DIR = Path(os.environ.get("ARKANI_M2M_DIR", "/opt/arkani/NEXUS/memoria_fractal/m2m"))
DICT_DEF = DIR / "arkani_v2.dict"

HERRAMIENTAS_PERMITIDAS = {
    "buscar_memoria", "buscar_web", "leer_archivo", "listar_archivos", "generar_documento",
    "consultar_alpha", "crear_video", "editar_imagen", "crear_imagen", "estado_sistema", "lo_aprendido",
    "analizar_mercado", "agendar", "ver_agenda", "aprender_archivo", "blender_objeto"}
# fuera a propósito: consultar_nexus_rad (datos médicos) y ejecutar_en_sandbox (código) no viajan por M2M

SECRETO = re.compile(r"(pass(word)?|contrase[ñn]a|clave|secret|token|api[_-]?key|llave|jwt|bearer)\w*\s*[:=]\s*['\"]?[^\s'\"]{6,}"
                     r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[A-Za-z0-9]{16,}", re.I)
# Datos que identifican a un PACIENTE (no conocimiento médico general): expediente con número, "paciente Juan…",
# CURP, NSS, historia clínica con folio, etiquetas DICOM de paciente, archivos .dcm
MEDICO = re.compile(r"(?i:\bexpediente\s*(?:n[uú]m\.?|no\.?|#|:)?\s*)\d{3,}|(?i:\bpaciente)\s*:?\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+"
                    r"|\b[A-Z]{4}\d{6}[HM][A-Z]{5}[A-Z0-9]\d\b|(?i:\bnss\s*:?\s*)\d{11}\b"
                    r"|(?i:\bhistoria\s+cl[ií]nica\s*(?:n[uú]m\.?|#|:))|\bPatient(?:Name|ID|BirthDate)\b|(?i:\.dcm)\b")
CLAVE_OK = re.compile(r"^[a-z][a-z0-9_]{0,39}$")   # sin _ inicial: nada de __class__ y parecidos
NODO_OK = re.compile(r"^(alpha|beta_[a-z0-9_]{1,30})$")

S, I, F, B = "str", "int", "num", "bool"
ESQUEMAS = {   # tipo: (obligatorios, opcionales, roles que pueden mandarlo)
    "llamada":       ({"herramienta": (S, 40), "args": ("args", 0)}, {}, {"alpha", "beta"}),
    "respuesta":     ({"llamada": (S, 80), "ok": (B, 0)}, {"texto": (S, 20000), "fuente": (S, 80), "error": (S, 500)}, {"alpha", "beta"}),
    "estado":        ({}, {"cpu": (I, 0), "vram_gb": (F, 0), "cola": (I, 0), "modelo": (S, 80), "ram_gb": (F, 0)}, {"alpha", "beta"}),
    "aprendido":     ({"titulo": (S, 200)}, {"usuario": (S, 40), "fuente": (S, 80), "huella": (S, 64)}, {"alpha", "beta"}),
    "actualizacion": ({"version": (S, 40), "sha256": (S, 64)}, {"archivos": (I, 0), "nota": (S, 500)}, {"alpha"}),
    "presencia":     ({"eph_id": (S, 32), "zona": (S, 40), "ttl": (I, 0)}, {"edad_verif": (B, 0)}, {"alpha", "beta"}),
    "item":          ({"item_id": (S, 40), "titulo": (S, 120)}, {"precio": (F, 0), "zona": (S, 40), "descripcion": (S, 500)}, {"alpha", "beta"}),
    "moderacion":    ({"item_id": (S, 40), "estado": (S, 10)}, {"motivo": (S, 80)}, {"alpha"}),
    "error":         ({"codigo": (S, 40)}, {"texto": (S, 500)}, {"alpha", "beta"}),
}
ESTADOS_MODERACION = {"ok", "oculto", "revisar", "borrado"}


class ErrorM2M(Exception):
    def __init__(self, codigo, texto):
        super().__init__(f"[{codigo}] {texto}")
        self.codigo, self.texto = codigo, texto


def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def huella_de(datos):
    return hashlib.blake2b(datos, digest_size=4).digest()   # misma huella que usa PLANOS (ef190e8d)


def _rol(nodo):
    return "alpha" if nodo == "alpha" else "beta"


def _profundidad(x, n=0):
    if n > 6:
        return n
    if isinstance(x, dict):
        return max([_profundidad(v, n + 1) for v in x.values()] or [n + 1])
    if isinstance(x, list):
        return max([_profundidad(v, n + 1) for v in x] or [n + 1])
    return n


def _textos(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield str(k); yield from _textos(v)
    elif isinstance(x, list):
        for v in x:
            yield from _textos(v)


def _tipo_ok(v, t, lim):
    if t == S:
        return isinstance(v, str) and len(v) <= lim
    if t == I:
        return isinstance(v, int) and not isinstance(v, bool) and -10**12 < v < 10**12
    if t == F:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and -1e12 < v < 1e12
    if t == B:
        return isinstance(v, bool)
    return False


def validar_cuerpo(tipo, cuerpo, origen):
    if tipo not in ESQUEMAS:
        raise ErrorM2M("tipo", f"tipo desconocido: {str(tipo)[:30]}")
    req, opc, roles = ESQUEMAS[tipo]
    if _rol(origen) not in roles:
        raise ErrorM2M("rol", f"{origen} no puede mandar «{tipo}» (solo {', '.join(sorted(roles))})")
    if not isinstance(cuerpo, dict):
        raise ErrorM2M("esquema", "el cuerpo debe ser un objeto")
    sobra = set(cuerpo) - set(req) - set(opc) - {"tipo"}
    if sobra:
        raise ErrorM2M("esquema", f"campos no permitidos en «{tipo}»: {', '.join(sorted(map(str, sobra)))[:120]}")
    if cuerpo.get("tipo", tipo) != tipo:
        raise ErrorM2M("esquema", "el tipo del cuerpo no coincide con el del sobre")
    for k, (t, lim) in req.items():
        if k not in cuerpo:
            raise ErrorM2M("esquema", f"falta el campo «{k}» en «{tipo}»")
    for k, v in cuerpo.items():
        if k == "tipo":
            continue
        t, lim = req.get(k) or opc.get(k)
        if t == "args":
            _validar_args(v)
        elif not _tipo_ok(v, t, lim):
            raise ErrorM2M("esquema", f"«{k}» debe ser {t}" + (f" de hasta {lim} caracteres" if t == S else ""))
    if tipo == "llamada" and cuerpo["herramienta"] not in HERRAMIENTAS_PERMITIDAS:
        raise ErrorM2M("herramienta", f"herramienta fuera de la lista permitida: {cuerpo['herramienta'][:40]}")
    if tipo == "moderacion" and cuerpo["estado"] not in ESTADOS_MODERACION:
        raise ErrorM2M("esquema", "estado de moderación inválido")
    if tipo == "presencia":
        if not re.fullmatch(r"[0-9a-f]{8,32}", cuerpo["eph_id"]):
            raise ErrorM2M("esquema", "eph_id debe ser hexadecimal rotativo (8–32)")
        if not 5 <= cuerpo["ttl"] <= 600:
            raise ErrorM2M("esquema", "ttl fuera de rango (5–600 s)")
    if tipo == "actualizacion" and not re.fullmatch(r"[0-9a-f]{64}", cuerpo["sha256"]):
        raise ErrorM2M("esquema", "sha256 inválido")


def _validar_args(a):
    if not isinstance(a, dict) or len(a) > 20:
        raise ErrorM2M("args", "args debe ser un objeto de hasta 20 campos")
    if _profundidad(a) > 3:
        raise ErrorM2M("args", "args demasiado anidado")
    for k, v in a.items():
        if not CLAVE_OK.match(str(k)):
            raise ErrorM2M("args", f"nombre de argumento inválido: {str(k)[:40]}")
        vals = v if isinstance(v, list) else [v]
        if isinstance(v, list) and len(v) > 20:
            raise ErrorM2M("args", f"lista «{k}» demasiado larga")
        for x in vals:
            if isinstance(x, str):
                if len(x) > 2000:
                    raise ErrorM2M("args", f"texto «{k}» demasiado largo")
            elif not (x is None or isinstance(x, (bool, int, float))):
                raise ErrorM2M("args", f"«{k}» solo admite texto, número, sí/no o lista de esos")


# ------------------------------------------------------------------------------- llaves
class Llavero:
    """Públicas en llaves_publicas.json (se pueden compartir). Privadas en llaves/<nodo>.llave (chmod 600, NUNCA a git)."""

    def __init__(self, dir_=DIR):
        self.dir = Path(dir_)
        self.reg = self.dir / "llaves_publicas.json"
        self.priv = self.dir / "llaves"

    def _leer(self):
        try:
            return json.loads(self.reg.read_text())
        except (OSError, ValueError):
            return {}

    def _escribir(self, d):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.reg.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False)); tmp.replace(self.reg)

    def crear(self, nodo):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization as se
        if not NODO_OK.match(nodo):
            raise ErrorM2M("nodo", "nombre de nodo: alpha o beta_<nombre> (minúsculas)")
        self.priv.mkdir(parents=True, exist_ok=True); os.chmod(self.priv, 0o700)
        f = self.priv / f"{nodo}.llave"
        if f.exists():
            raise ErrorM2M("llave", f"ya existe {f}; revócala antes de crear otra")
        k = Ed25519PrivateKey.generate()
        crudo = k.private_bytes(se.Encoding.Raw, se.PrivateFormat.Raw, se.NoEncryption())
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as h:
            h.write(crudo.hex())
        pub = k.public_key().public_bytes(se.Encoding.Raw, se.PublicFormat.Raw).hex()
        d = self._leer(); d[nodo] = {"pub": pub, "rol": _rol(nodo), "revocada": False, "desde": time.strftime("%F")}
        self._escribir(d)
        return pub

    def revocar(self, nodo):
        d = self._leer()
        if nodo not in d:
            raise ErrorM2M("nodo", f"no conozco {nodo}")
        d[nodo]["revocada"] = True; d[nodo]["revocada_el"] = time.strftime("%F %T")
        self._escribir(d)
        f = self.priv / f"{nodo}.llave"
        if f.exists():
            f.rename(f.with_suffix(".llave.revocada"))

    def agregar_publica(self, nodo, pub_hex):
        if not NODO_OK.match(nodo) or not re.fullmatch(r"[0-9a-f]{64}", pub_hex):
            raise ErrorM2M("llave", "nodo o llave pública inválidos")
        d = self._leer(); d[nodo] = {"pub": pub_hex, "rol": _rol(nodo), "revocada": False, "desde": time.strftime("%F")}
        self._escribir(d)

    def privada(self, nodo):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        f = self.priv / f"{nodo}.llave"
        if not f.exists():
            raise ErrorM2M("llave", f"este equipo no tiene la llave privada de {nodo} (crea con --llave {nodo})")
        return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(f.read_text().strip()))

    def publica(self, nodo):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        e = self._leer().get(nodo)
        if not e:
            raise ErrorM2M("nodo", f"nodo desconocido: {nodo[:40]}")
        if e.get("revocada"):
            raise ErrorM2M("revocada", f"la llave de {nodo} está revocada")
        return Ed25519PublicKey.from_public_bytes(bytes.fromhex(e["pub"]))

    def lista(self):
        return self._leer()


# ------------------------------------------------------------------------------- la puerta
class Puerta:
    def __init__(self, nodo, dir_=DIR, dict_path=None, reloj=time.time, llavero=None, nivel=10):
        import zstandard as zstd
        self.nodo, self.reloj = nodo, reloj
        self.llavero = llavero or Llavero(dir_)
        dp = Path(dict_path) if dict_path else Path(dir_) / "arkani_v2.dict"
        crudo = dp.read_bytes()
        self.huella = huella_de(crudo)
        dic = zstd.ZstdCompressionDict(crudo)
        self._c = zstd.ZstdCompressor(level=nivel, dict_data=dic, write_content_size=True, write_checksum=False)
        self._d = zstd.ZstdDecompressor(dict_data=dic)
        self._nonces = {}          # nonce → vence (memoria; un proceso = una puerta)
        self._candado = threading.Lock()

    # firma sobre: dominio ‖ versión ‖ huella ‖ ts ‖ nonce ‖ largo ‖ JSON canónico (origen, destino, tipo, cuerpo)
    @staticmethod
    def _a_firmar(ver, huella, ts, nonce, largo, plano):
        return b"ARKANI-M2M\x00" + bytes([ver]) + huella + struct.pack(">Q", ts) + nonce + struct.pack(">I", largo) + plano

    def empaquetar(self, tipo, destino, cuerpo):
        if not NODO_OK.match(destino):
            raise ErrorM2M("nodo", "destino inválido")
        cuerpo = dict(cuerpo); cuerpo.pop("tipo", None)
        validar_cuerpo(tipo, cuerpo, self.nodo)
        textos = list(_textos(cuerpo))
        if any(SECRETO.search(t) for t in textos):
            raise ErrorM2M("secreto", "el mensaje parece llevar una contraseña o llave; no sale")
        if destino.startswith("beta_") and any(MEDICO.search(t) for t in textos):
            raise ErrorM2M("medico", "datos de un paciente hacia un Beta: no salen (lo médico vive solo en RAD)")
        plano = canon({"tipo": tipo, "origen": self.nodo, "destino": destino, "cuerpo": cuerpo})
        if len(plano) > LIMITE:
            raise ErrorM2M("tamaño", f"mensaje de {len(plano):,} bytes; el máximo es {LIMITE:,}")
        ts, nonce = int(self.reloj() * 1000), secrets.token_bytes(12)
        firma = self.llavero.privada(self.nodo).sign(self._a_firmar(VERSION, self.huella, ts, nonce, len(plano), plano))
        return CAB.pack(MAGIA, VERSION, self.huella, ts, nonce, len(plano), firma) + self._c.compress(plano)

    def abrir(self, datos):
        if not isinstance(datos, (bytes, bytearray)) or len(datos) < CAB.size:
            if isinstance(datos, (bytes, bytearray)) and datos[:1] == b"{":
                raise ErrorM2M("version", "mensaje v2 (JSON sin firma): actualiza ese nodo a M2M v3")
            raise ErrorM2M("formato", "mensaje demasiado corto o no es binario")
        if len(datos) > LIMITE + CAB.size:
            raise ErrorM2M("tamaño", "mensaje demasiado grande en el cable")
        magia, ver, huella, ts, nonce, largo, firma = CAB.unpack_from(datos)
        if magia != MAGIA:
            raise ErrorM2M("version" if datos[:1] == b"{" else "formato",
                           "mensaje v2 (JSON sin firma): actualiza ese nodo a M2M v3" if datos[:1] == b"{" else "no es un mensaje ARKANI")
        if ver not in VERSIONES_ACEPTADAS:
            raise ErrorM2M("version", f"versión {ver} no soportada (acepto {sorted(VERSIONES_ACEPTADAS)})")
        if huella != self.huella:
            raise ErrorM2M("diccionario", f"diccionario distinto: el mensaje usa {huella.hex()} y este nodo {self.huella.hex()}. Pide el diccionario vigente al Alpha.")
        if largo > LIMITE:
            raise ErrorM2M("tamaño", f"el mensaje dice medir {largo:,} bytes; el máximo es {LIMITE:,}")
        ahora = int(self.reloj() * 1000)
        if abs(ahora - ts) > VENTANA_S * 1000:
            raise ErrorM2M("tiempo", f"marca de tiempo fuera de ventana ({(ahora - ts) / 1000:+.0f} s); revisa el reloj del nodo")
        try:
            plano = self._d.stream_reader(io.BytesIO(bytes(datos[CAB.size:]))).read(LIMITE + 1)
        except Exception:
            raise ErrorM2M("formato", "no pude descomprimir (dato dañado)")
        if len(plano) > LIMITE or len(plano) != largo:
            raise ErrorM2M("tamaño", "el contenido no coincide con el largo firmado (posible bomba o daño)")
        try:
            sobre = json.loads(plano.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise ErrorM2M("formato", "JSON inválido")
        if not isinstance(sobre, dict) or set(sobre) != {"tipo", "origen", "destino", "cuerpo"}:
            raise ErrorM2M("formato", "el sobre debe tener exactamente tipo, origen, destino y cuerpo")
        origen, destino = sobre["origen"], sobre["destino"]
        if not isinstance(origen, str) or not NODO_OK.match(origen):
            raise ErrorM2M("nodo", "origen inválido")
        if destino != self.nodo:
            raise ErrorM2M("destino", f"este mensaje es para {str(destino)[:40]}, no para {self.nodo}")
        pub = self.llavero.publica(origen)                     # desconocido o revocado → error
        try:
            pub.verify(firma, self._a_firmar(ver, huella, ts, nonce, largo, plano))
        except Exception:
            raise ErrorM2M("firma", f"firma inválida de {origen}: el mensaje fue alterado o no es suyo")
        self._recordar_nonce(origen, nonce, ahora)               # solo después de la firma (nadie envenena la caché)
        validar_cuerpo(sobre["tipo"], sobre["cuerpo"], origen)
        return {"tipo": sobre["tipo"], "origen": origen, "ts": ts / 1000, "cuerpo": sobre["cuerpo"]}

    def _recordar_nonce(self, origen, nonce, ahora):
        clave = origen.encode() + b":" + nonce
        with self._candado:
            self._recordar(clave, ahora)

    def _recordar(self, clave, ahora):
        if len(self._nonces) > 50_000 or len(self._nonces) % 256 == 0:
            self._nonces = {k: v for k, v in self._nonces.items() if v > ahora}
        if self._nonces.get(clave, 0) > ahora:
            raise ErrorM2M("repeticion", "mensaje repetido (nonce ya visto): posible ataque de repetición")
        self._nonces[clave] = ahora + 2 * VENTANA_S * 1000


# ------------------------------------------------------------------------------- CLI
def _medir(dir_):
    import zstandard as zstd, random
    lla = Llavero(dir_)
    if "alpha" not in lla.lista():
        print("(no hay llave alpha; creo una temporal en memoria para medir)")
        import tempfile, shutil
        t = Path(tempfile.mkdtemp()); shutil.copy(Path(dir_) / "arkani_v2.dict", t / "arkani_v2.dict")
        lla = Llavero(t); lla.crear("alpha"); lla.agregar_publica("beta_dail", "00" * 32); dir_ = t
    p = Puerta("alpha", dir_, llavero=lla)
    random.seed(5)
    filas = []
    for i in range(300):
        c = random.choice([("llamada", {"herramienta": "buscar_memoria", "args": {"q": f"sillas low-poly {i}", "n": 4}}),
                           ("respuesta", {"llamada": f"llamada_{i}", "ok": True, "fuente": "memoria_fractal", "texto": "Busqué en la memoria y encontré tres lecciones sobre el tema. Tú decides."}),
                           ("estado", {"cpu": random.randint(1, 99), "vram_gb": 7.5, "cola": 2})])
        plano = json.dumps({"tipo": c[0], "nodo": "alpha", **c[1]}, ensure_ascii=False).encode()
        filas.append((len(plano), len(zstd.ZstdCompressor(level=10).compress(plano)), len(p.empaquetar(c[0], "beta_dail", c[1]))))
    n = len(filas)
    a, b, c = (sum(f[k] for f in filas) / n for k in range(3))
    print(f"Promedio por mensaje ({n} mensajes): JSON plano {a:.0f} B · zstd sin diccionario {b:.0f} B · M2M v3 firmado {c:.0f} B")
    print(f"   de esos {c:.0f} B, {CAB.size} son la cabecera de seguridad (firma 64 + nonce 12 + ts 8 + resto)")


def main():
    ap = argparse.ArgumentParser(description="Núcleo M2M v3 de ARKANI")
    ap.add_argument("--dir", default=str(DIR))
    ap.add_argument("--llave"); ap.add_argument("--revocar"); ap.add_argument("--llaves", action="store_true")
    ap.add_argument("--medir", action="store_true")
    ap.add_argument("--agregar", nargs=2, metavar=("NODO", "PUBLICA"), help="registra la llave pública de otro nodo")
    a = ap.parse_args()
    L = Llavero(a.dir)
    try:
        if a.llave:
            print(f"🔑 {a.llave}: pública {L.crear(a.llave)}\n   privada en {L.priv / (a.llave + '.llave')} (chmod 600, nunca a git ni a otro equipo)")
        elif a.revocar:
            L.revocar(a.revocar); print(f"⛔ {a.revocar} revocada. Sus mensajes ya no se aceptan.")
        elif a.llaves:
            for n, e in L.lista().items():
                print(f"  {n:20} {e['rol']:6} {'REVOCADA' if e.get('revocada') else 'activa':9} {e['pub'][:16]}… desde {e.get('desde', '?')}")
        elif a.agregar:
            L.agregar_publica(a.agregar[0], a.agregar[1].strip().lower())
            print(f"🤝 {a.agregar[0]} registrado: sus mensajes firmados ya se aceptan.")
        elif a.medir:
            _medir(a.dir)
        else:
            ap.print_help()
    except ErrorM2M as e:
        raise SystemExit(f"✖ {e}")


if __name__ == "__main__":
    main()
