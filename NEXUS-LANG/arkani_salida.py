#!/usr/bin/env python3
"""
arkani_salida.py — FASE 0 (+0B, +0C) · ARKANI NEXUS · 13 nov 2026
======================================================
Piezas pequeñas y sin modelo que usan el cerebro, el bridge y la web para que el chat no entregue basura:

  revisar(texto)            ¿la respuesta es notación fractal, JSON de herramienta, un bucle o está vacía?
  llamadas_json(texto, ok)  saca las llamadas {"name":…, "arguments":…} escritas como texto
  recortar_bucle(texto)     corta una respuesta donde empieza a repetirse
  orden_olvidar(texto)      el tema a olvidar SOLO si la orden es explícita ("olvida: X", "olvida de la memoria X")
  SESIONES                  historial corto por sesión (cada pestaña/usuario el suyo; ya no uno para todos)
  modulo_de / herramientas_para / filtrar_memoria / ejecutar_herramienta
                            lo médico solo llega al módulo RAD (y al chat del Alpha), no a SAM, WORLD, Betas…

No importa nada de Arkani: se puede probar solo (prueba_fase0.py).
"""
import json
import re
import threading
from collections import OrderedDict, deque
from pathlib import Path

# ── 1. Revisar la salida del modelo ─────────────────────────────────────────────────────────────────────────
_PIE = re.compile(r"\n\n🔧 _Usé: [^\n]*_\s*$")
_FUENTES = re.compile(r"\n📚 Fuentes: .*$", re.S)
_NODO = re.compile(r"::[A-Za-z_][\w.\-]*(?::[\w.\-]+)?\s*\{")
_ENVOLTURA = re.compile(r"</?tool_call>|```(?:json|python)?|```", re.I)
_COMILLAS = re.compile(r'("name"\s*:\s*)([A-Za-z_]\w*)(?=\s*[,}])')
_VACIAS = ("no logre formular una respuesta", "no logré formular una respuesta")
_PREFIJO_MODULO = re.compile(r"^\[Mensaje desde el modulo ([^\]]*)\]\s*")


def sin_pie(texto: str) -> str:
    """La respuesta sin la nota de herramientas ni las fuentes (para revisarla o guardarla en el historial)."""
    return _PIE.sub("", _FUENTES.sub("", texto or "")).strip()


def es_fractal(texto: str) -> bool:
    """¿Contestó en notación Wardenclyffe (::nombre{…}[…]) sin que nadie se la pidiera?"""
    t = (texto or "").strip().lstrip("`\"' \n")
    if t.startswith("::"):
        return True
    nodos = _NODO.findall(t)
    if len(nodos) >= 3:
        en_nodos = sum(len(m.group(0)) for m in re.finditer(r"::[^\s\[\]]*\{[^{}]*\}", t))
        return en_nodos >= 0.4 * len(t)
    return False


def llamadas_json(texto: str, validos=None):
    """Llamadas a herramienta escritas como texto. Devuelve [(nombre, argumentos)].
    validos = nombres aceptados; None = cualquiera con forma de llamada."""
    t = _COMILLAS.sub(r'\1"\2"', texto or "")
    if '"name"' not in t:
        return []
    dec, i, out = json.JSONDecoder(), 0, []
    while (i := t.find("{", i)) != -1:
        try:
            d, fin = dec.raw_decode(t, i)
        except ValueError:
            i += 1
            continue
        if (isinstance(d, dict) and isinstance(d.get("name"), str) and (validos is None or d["name"] in validos)
                and ("arguments" in d or "parameters" in d or len(d) == 1)):
            a = d.get("arguments", d.get("parameters")) or {}
            if isinstance(a, str):
                try:
                    a = json.loads(a)
                except ValueError:
                    a = {}
            out.append((d["name"], a if isinstance(a, dict) else {}))
            i = fin
        else:
            i += 1
    return out


def es_json_de_herramienta(texto: str) -> bool:
    """¿La respuesta ES una llamada a herramienta en crudo (y casi nada más)?"""
    t = _COMILLAS.sub(r'\1"\2"', (texto or "").strip())
    if '"name"' not in t or not llamadas_json(t):
        return False
    dec, i, resto, ultimo = json.JSONDecoder(), 0, [], 0
    while (i := t.find("{", i)) != -1:
        try:
            d, fin = dec.raw_decode(t, i)
        except ValueError:
            i += 1
            continue
        if isinstance(d, dict) and "name" in d:
            resto.append(t[ultimo:i])
            ultimo = i = fin
        else:
            i += 1
    resto.append(t[ultimo:])
    sobra = _ENVOLTURA.sub("", "".join(resto)).strip(" \n\t,;.:[]")
    return len(sobra) < 40


def _repeticion(t: str):
    """Busca un trozo de 8 a 300 letras repetido 4 o más veces seguidas. Devuelve (inicio, largo) o None."""
    t = t[:9000]
    n = len(t)
    if n < 100:
        return None
    for p in range(8, min(300, n // 4) + 1):
        racha = 0
        for i in range(n - p):
            if t[i] == t[i + p]:
                racha += 1
                if racha >= 3 * p:                       # 3 periodos iguales al anterior = 4 copias seguidas
                    ini = i - racha + 1
                    u = t[ini:ini + p]
                    if len(set(u)) >= 5 and any(c.isalpha() for c in u):
                        return ini, p
            else:
                racha = 0
    return None


def es_bucle(texto: str) -> bool:
    t = texto or ""
    if "```" in t:                                    # el código repite líneas con razón: solo se mira fuera de él
        t = re.sub(r"```.*?(```|$)", " ", t, flags=re.S)
    if _repeticion(t):
        return True
    lineas = [l.strip() for l in t.splitlines() if len(l.strip()) >= 12]
    if len(lineas) >= 8:
        from collections import Counter
        linea, veces = Counter(lineas).most_common(1)[0]
        if veces >= 6 and veces >= 0.5 * len(lineas):
            return True
    return False


def recortar_bucle(texto: str) -> str:
    """Devuelve el texto hasta la primera vuelta de la repetición (lo que sí alcanzó a decir)."""
    r = _repeticion(texto or "")
    if not r:
        return texto or ""
    ini, largo = r
    return (texto[:ini + largo]).rstrip() + " …"


_ETIQUETA = re.compile(r"\*{0,2}\b(?:CONCLUSI[OÓ]N|AN[AÁ]LISIS|RESPUESTA|RESULTADO|RESUMEN)\b\s*:?\*{0,2}\s*:?", re.I)
_CITA = re.compile(r"\[\d{1,2}\]")


def sin_sustancia(texto: str) -> bool:
    """¿Solo etiquetas y marcas de cita, sin contenido?  '**CONCLUSION:**'  ·  '**CONCLUSION:** [1] [2] [3]'"""
    original = sin_pie(texto)
    t = _CITA.sub("", _ETIQUETA.sub("", original))
    return t != original and sum(c.isalnum() for c in t) < 3      # "Sí." o "Lo anoté." son respuestas válidas


def revisar(texto: str) -> str:
    """'' si la respuesta se puede entregar; si no, el motivo: vacia | fractal | json | bucle."""
    t = sin_pie(texto)
    if not t or any(t.lower().startswith(v) for v in _VACIAS) or (len(t) < 200 and sin_sustancia(t)):
        return "vacia"
    if es_fractal(t):
        return "fractal"
    if es_json_de_herramienta(t):
        return "json"
    if es_bucle(t):
        return "bucle"
    return ""


# ── 1b. FASE0B: encabezados SPAWN/LINK/FOLD, negativas fuera de lugar y preguntas sobre la charla ────────────
_CON_OPERACION = re.compile(r"(?m)^[ \t]*#{1,4}[ \t]*\**(?:SPAWN|LINK|FOLD|LOOP|EVOLVE|MERGE|SPLIT)\b")
_OPERACION = re.compile(r"(?m)^[ \t]*#{1,4}[ \t]*\**(SPAWN|LINK|FOLD|LOOP|EVOLVE|MERGE|SPLIT)\**[ \t]*[:.\-–]?[ \t]*")
_NEGATIVA = re.compile(r"no tengo (?:esa |la |ninguna |un |una |el )?(?:informaci[oó]n|respuesta|registro|dato)|"
                       r"no puedo (?:inventar|confirmar)|no he le[ií]do|no encontr[eé]|no lo s[eé]\b", re.I)
_PERSONAL = re.compile(r"\b(?:mi|mis|m[ií]o|m[ií]a|tengo|tenemos|agenda|citas?|archivos?|carpetas?|servidor|pacientes?|"
                       r"correos?|notas?|recordatorios?|proyectos?|memoria|biblioteca|ayer|hoy|ahorita|actual(?:es|mente)?)\b", re.I)
_VERBO_DECIR = r"(?:dije|pregunt[eé]|mencion[eé]|coment[eé]|cont[eé])"
_CHARLA = re.compile(r"\b(?:cuál|qué|cómo|cuándo|dónde)\b[^.?!,\n]{0,40}\b" + _VERBO_DECIR + r"\b|"
                     r"\ben esta (?:charla|conversaci[oó]n|pl[aá]tica)\b|\bacabo de (?:decir|preguntar|contar)\b|"
                     r"\bmi pregunta anterior\b|\blo que hablamos\b|\bde qu[eé] est[aá]bamos hablando\b|"
                     r"\brecuerdas (?:lo )?qu[eé] (?:te )?" + _VERBO_DECIR + r"\b", re.I)
_CHARLA_SIN_ACENTO = re.compile(r"(?:^|[¿\s])(?:cual|que|como)\s+(?:fue\s+lo\s+que\s+)?(?:te\s+)?" + _VERBO_DECIR + r"\b", re.I)
_BUSQUEDAS = ("buscar_memoria", "buscar_web", "buscar_fuentes", "leer_url")


def quitar_operaciones(texto: str) -> str:
    """El modelo a veces contesta con encabezados '### SPAWN … ### LINK … ### FOLD …' (su formato de
    'operaciones fractales'). Se quitan los encabezados y se deja el contenido; LINK pasa a 'Fuentes:'."""
    t = texto or ""
    if not _CON_OPERACION.search(t):
        return t.strip() if t.strip() != t else t
    t = _OPERACION.sub(lambda m: "Fuentes: " if m.group(1) == "LINK" else "", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


_MULETILLA = re.compile(r"^\s*(?:\*{0,2}CONCLUSI[OÓ]N\s*:?\*{0,2}\s*:?\s*)?(?:Analizando (?:el problema|la informaci[oó]n|la pregunta|"
                        r"los resultados|las fuentes)\s*[,:]\s*)?", re.I)


def pulir(texto: str) -> str:
    """Quita encabezados SPAWN/LINK/FOLD, la etiqueta '**CONCLUSION:**' y la muletilla 'Analizando el problema,'."""
    t = quitar_operaciones(texto or "")
    m = _MULETILLA.match(t)
    if m and m.end() > 0 and m.group(0).strip():
        t = t[m.end():]
        t = t[:1].upper() + t[1:]
    return t.strip()


def es_negativa(texto: str) -> bool:
    """Respuesta corta del tipo 'no tengo esa información / no he leído ese archivo / no encontré…'."""
    t = sin_pie(texto)
    return len(t) < 350 and bool(_NEGATIVA.search(t))


def pregunta_personal(pregunta: str) -> bool:
    """¿Pregunta por datos del usuario, del servidor o de hoy? Ahí una negativa honesta es lo correcto."""
    return bool(_PERSONAL.search(_PREFIJO_MODULO.sub("", pregunta or "")))


def sobre_la_charla(pregunta: str) -> bool:
    """'¿qué te dije…?', 'en esta charla…': se contesta con la conversación, no con herramientas.
    'olvida lo que te dije, mejor explícame X' o 'como te dije, quiero…' NO cuentan: son preguntas normales."""
    p = pregunta or ""
    return bool(_CHARLA.search(p) or ("?" in p and _CHARLA_SIN_ACENTO.search(p)))


def resultado_util(nombre: str, resultado: str) -> bool:
    """¿El resultado de la herramienta se puede entregar tal cual? (agenda, estado… sí; búsquedas y errores no)"""
    r = (resultado or "").strip()
    return bool(r) and nombre not in _BUSQUEDAS and not r.startswith(("ERROR", "Error", "Memoria no disponible"))


def salida_segura(texto) -> str:
    """Para los caminos de respaldo (motor clásico): nunca entregar fractal, JSON crudo ni un bucle."""
    t = texto if isinstance(texto, str) else ("" if texto is None else str(texto))
    motivo = revisar(t)
    if not motivo:
        return t
    if motivo == "bucle":
        r = recortar_bucle(t)
        if not revisar(r):
            return r
    return "⚠️ El motor no logró formular una respuesta clara. ¿Puedes reformular la pregunta?"


# ── 2. "Olvida": solo con orden explícita ───────────────────────────────────────────────────────────────────
_OLVIDA_DOS_PUNTOS = re.compile(r"^\s*(?:olvidar|olvida|olv[ií]date|desaprender|desaprende)\s*:\s*(.*)$", re.I | re.S)
_OLVIDA_MEMORIA = re.compile(r"^\s*(?:olvidar|olvida|olv[ií]date|desaprender|desaprende|borra|borrar|elimina|eliminar)\s+"
                             r"de\s+(?:la|tu|mi)\s+memoria\s*:?\s*(.*)$", re.I | re.S)


def orden_olvidar(texto: str):
    """Tema a olvidar si la orden es explícita; None si es una frase normal que solo empieza con 'olvida'.
       'olvida: IMSS' · 'olvida de la memoria IMSS' · 'borra de tu memoria: IMSS'  → 'IMSS'
       'olvida lo que dije, mejor explícame X'                                     → None (va al modelo)"""
    for patron in (_OLVIDA_DOS_PUNTOS, _OLVIDA_MEMORIA):
        m = patron.match(texto or "")
        if m:
            return m.group(1).strip()
    return None


# ── 3. Historial corto por sesión ───────────────────────────────────────────────────────────────────────────
def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9ñ]", "", (t or "").lower())


class Sesiones:
    """Cada sesión (pestaña, usuario o módulo+usuario) guarda sus últimos intercambios. Vive en memoria:
    al reiniciar la web empieza limpio. La bitácora larga sigue en la memoria del motor, como antes."""

    def __init__(self, max_sesiones=300, max_turnos=6):
        self._d, self._max, self._turnos = OrderedDict(), max_sesiones, max_turnos
        self._candado, self._corte = threading.Lock(), None

    def agregar(self, sesion, pregunta, respuesta):
        if not sesion:
            return
        with self._candado:
            cola = self._d.pop(sesion, None) or deque(maxlen=self._turnos)
            cola.append((pregunta or "", "(esa vez no supe responder)" if es_negativa(respuesta) else sin_pie(respuesta)))   # CONSCIENCIA_V1: no repetir negativas viejas
            self._d[sesion] = cola
            while len(self._d) > self._max:
                self._d.popitem(last=False)

    def reciente(self, sesion, pregunta="", n=3) -> str:
        if not sesion:
            return ""
        with self._candado:
            cola = list(self._d.get(sesion, ()))
        ult = [(p, r) for p, r in cola if _norm(p) != _norm(pregunta)][-n:]
        return "\n".join(f"Tu: {p[:300]}\nArkani: {r[:400]}" for p, r in ult)

    def nueva(self, sesion=None):
        with self._candado:
            if sesion is None:
                self._d.clear()
            else:
                self._d.pop(sesion, None)

    def sincronizar_corte(self, engine):
        """Si alguien pulsó 'nueva conversación' (corte_contexto del motor cambió), todas empiezan limpias."""
        try:
            corte = int(engine.mem.memoria.get("corte_contexto", 0))
        except Exception:
            return
        with self._candado:
            if self._corte is not None and corte != self._corte:
                self._d.clear()
            self._corte = corte


SESIONES = Sesiones()


# ── 4. Lo médico solo para RAD ──────────────────────────────────────────────────────────────────────────────
_ES_RAD = re.compile(r"\brad\b|nexus[-_ ]?rad|radiolog", re.I)
_FUENTE_MEDICA = re.compile(r"radiolog|seram|medic|nexus_rad|nexus-rad|dicom|epos|radiopaedia|medgemma|"
                            r"cl[ií]nic|paciente|expediente|diagnost|anatom|patolog", re.I)
_HERRAMIENTA_MEDICA = re.compile(r"nexus_rad|medgemma|paciente|dicom|radiolog|expediente|reporte_rad", re.I)


_MEDICO_FUERTE = re.compile(r"radiol|tomograf|resonancia magn|ecograf|ultrasonido|radiograf|mastograf|doppler|hounsfield|"
                            r"\b(?:bi|ti|li|pi)-?rads\b|s[ií]ndrome|enfermedad|tumor|c[aá]ncer|carcinoma|neoplas|met[aá]stas|"
                            r"quiste|n[oó]dulo|fractura|hemorrag|infarto|isquemi|absceso|estenosis|aneurisma|trombo|embolia|"
                            r"biopsia|paciente|cl[ií]nic|quir[uú]rgic|patolog[ií]|diagn[oó]stico|hallazgos|"
                            r"h[ií]gado|hep[aá]tic|ri[ñn][oó]n|\brenal|pulm[oó]n|pulmonar|card[ií]ac|cerebral|cr[aá]neo|v[eé]rtebra|"
                            r"abdom|p[eé]lvi|t[oó]rax|tor[aá]cic|tiroid|pr[oó]stata|[uú]tero|ovari|intestin|p[aá]ncreas|ves[ií]cula", re.I)
_MEDICO_MEDIO = re.compile(r"signo de|signo del|clasificaci[oó]n de|escala de|[ií]ndice de|criterios (?:de|para)", re.I)
_SOLO_RAD = re.compile(r"radiol|tomograf|resonancia magn|ecograf|radiograf|mastograf|\b(?:bi|ti|li|pi)-?rads\b|dicom", re.I)
_TECNICO = re.compile(r"pygame|python|blender|\bbpy\b|unity|c#|javascript|\bjs\b|html|css|\bsql\b|\bapi\b|linux|ubuntu|git\b|"
                      r"ollama|servidor|c[oó]digo|funci[oó]n|script|programa|sprite|videojuego|juego|archivo|carpeta|"
                      r"clase\b|variable|bucle|array|lista\b|diccionario|\bjson\b|docker|flask|pytorch|lora\b|modelo de ia|"
                      r"pel[ií]cula|qu[ií]mica|f[ií]sica|historia|matem[aá]tic", re.I)


def es_pregunta_medica(pregunta: str, patron_original=None) -> bool:
    """¿Vale la pena ir a las fuentes de radiología (Radiopaedia, EPOS, SERAM…)?
    Antes bastaba con 'qué es un…' o 'para qué sirve': '¿qué es un sprite en pygame?' buscaba en Radiopaedia.
    Ahora hace falta un término médico; con contexto técnico solo cuentan los términos de imagen médica.
    A los módulos que no son RAD nunca se les consultan fuentes médicas."""
    p = _PREFIJO_MODULO.sub("", pregunta or "")
    if restringido(modulo_de(pregunta)):
        return False
    if _TECNICO.search(p):
        return bool(_SOLO_RAD.search(p))
    return bool(_MEDICO_FUERTE.search(p) or _MEDICO_MEDIO.search(p))


def modulo_de(pregunta: str):
    """Nombre del módulo si el mensaje llegó por /api/modulo/chat; None si es el chat de la página (Alpha)."""
    m = _PREFIJO_MODULO.match(pregunta or "")
    return m.group(1).strip() if m else None


def restringido(modulo) -> bool:
    """True para módulos que NO deben ver material médico (todos menos RAD). El chat de la página no es módulo."""
    return modulo is not None and not _ES_RAD.search(modulo)


def permitida(modulo, nombre_herramienta: str) -> bool:
    return not (restringido(modulo) and _HERRAMIENTA_MEDICA.search(nombre_herramienta or ""))


def herramientas_para(modulo, esquemas: list) -> list:
    if not restringido(modulo):
        return esquemas
    return [e for e in esquemas if permitida(modulo, e.get("function", {}).get("name", ""))]


def filtrar_memoria(refs: list, pregunta: str = "", modulo="__auto__") -> list:
    """Quita de los resultados de la biblioteca (a) los fragmentos que son notación fractal y
    (b) para módulos que no son RAD, los de fuentes médicas."""
    if modulo == "__auto__":
        modulo = modulo_de(pregunta)
    salida = []
    for x in refs:
        texto = str(x.get("texto") or "")
        if es_fractal(texto) or len(_NODO.findall(texto)) >= 3:
            continue
        if restringido(modulo) and _FUENTE_MEDICA.search(str(x.get("fuente") or "")):
            continue
        salida.append(x)
    return salida


UMBRAL_MEMORIA = 0.55      # igual que arkani_cerebro.UMBRAL_MEMORIA


def sin_resultado(resultado: str) -> bool:
    """La herramienta no trajo nada útil (error, memoria vacía, sin resultados)."""
    r = (resultado or "").strip()
    return (not r or r.startswith(("ERROR", "Error", "Memoria no disponible", "La memoria no tiene nada", "No encontre resultados")))


def ejecutar_herramienta(H, nombre: str, args: dict, modulo=None) -> str:
    """Igual que H.ejecutar, pero un módulo que no es RAD no puede llamar herramientas médicas y su
    buscar_memoria no devuelve fuentes médicas."""
    if not permitida(modulo, nombre):
        return f"ERROR: la herramienta '{nombre}' no está disponible para este módulo."
    if nombre == "buscar_memoria":
        # FASE0C: la herramienta respeta el mismo umbral que el cerebro (antes devolvía lo que fuera: statistics.py
        # con 0.48 para "enlaces covalentes") y los mismos filtros (sin fractal; lo médico solo a RAD).
        consulta = str((args or {}).get("consulta", ""))

        def _buscar():
            from digestion_fractal import buscar
            return buscar(consulta, n=8)
        try:
            from concurrent.futures import ThreadPoolExecutor
            ex = ThreadPoolExecutor(max_workers=1)
            try:
                crudos = ex.submit(_buscar).result(timeout=60)
            finally:
                ex.shutdown(wait=False)
            res = filtrar_memoria([x for x in crudos if float(x.get("similitud", 0)) >= UMBRAL_MEMORIA], modulo=modulo)[:4]
        except Exception as e:
            return f"Memoria no disponible: {type(e).__name__}: {e}"
        if not res:
            return "La memoria no tiene nada sobre esto todavia."
        return "\n\n".join(f"[fuente: {Path(str(r['fuente'])).name} | similitud {r['similitud']}]\n{r['texto'][:700]}"
                           for r in res)
    return H.ejecutar(nombre, args)
