"""
fractal_lang.py v2 — Gramatica formal del Protocolo Wardenclyffe
================================================================
ARKANI NEXUS

Base: version de Kimi (gramatica, parser, forma canonica, hash).
Agregado en v2:
  1. Codec BINARIO (a_bytes / desde_bytes): el mismo arbol en dos formas.
       - Texto  ::red{capas=3}[...]  -> lo que leen y escriben los LLM
       - Bytes  NXF1 + TLV           -> lo que viaja entre maquinas (M2M)
     Ambas producen el MISMO hash_canonico: un concepto, dos caras.
  2. Validacion de FIDELIDAD (verificar_fidelidad): la gramatica solo
     garantiza que la sintaxis es correcta; esta funcion comprueba que los
     VALORES (numeros, palabras) aparezcan en el texto original. Es lo que
     impide que el digestor aprenda a inventar datos con formato perfecto.
  3. SPEC_WARDENCLYFFE con un ejemplo FIEL (el ejemplo anterior inventaba
     capas=3, fn=relu, que no estaban en el texto).

Gramatica (BNF):
  concepto  ::= "::" nombre [ ":" etiqueta ] "{"
                [ prop { "," prop } ] "}" [ "[" concepto { "," concepto } "]" ]
  prop      ::= clave "=" valor
  valor     ::= numero | identificador | "cadena entre comillas"
  nombre    ::= [A-Za-z_][A-Za-z0-9_.-]*

Uso:
  from fractal_lang import validar, renderizar, hash_canonico
  from fractal_lang import a_bytes, desde_bytes, verificar_fidelidad
  nodo = validar('::red{capas=3}[::capa{idx=0}]')
  datos = a_bytes(nodo)                 # para enviar a otra maquina
  nodo2 = desde_bytes(datos)            # hash_canonico(nodo2) == hash_canonico(nodo)

Prueba:
  python3 fractal_lang.py
"""

import re
import json
import struct
import hashlib
import unicodedata
from dataclasses import dataclass, field
from typing import Union, List, Tuple


class ErrorSintaxis(Exception):
    """La cadena no cumple la gramatica Wardenclyffe."""


class ErrorFidelidad(Exception):
    """El concepto contiene valores que no aparecen en el texto original."""


@dataclass
class Nodo:
    nombre:   str
    etiqueta: str = ""
    props:    dict = field(default_factory=dict)
    hijos:    list = field(default_factory=list)   # list[Nodo]


# ─────────────────────────────────────────────────────────────────────────────
# ESPECIFICACION PARA EL MODELO (few-shot fiel)
# ─────────────────────────────────────────────────────────────────────────────

SPEC_WARDENCLYFFE = """Eres el compilador del Protocolo Wardenclyffe. Traduces un fragmento de texto
a la notacion fractal de ARKANI: un arbol de conceptos donde cada concepto tiene
la misma forma que sus sub-conceptos.

GRAMATICA:
  concepto ::= "::" nombre [":" etiqueta] "{" [clave=valor {, clave=valor}] "}"
               ["[" concepto {, concepto} "]"]
  valor    ::= numero | identificador | "cadena entre comillas"
  nombre, etiqueta y clave: letras sin acentos, numeros, _ . -  (ej. tension_arterial)

REGLA DE COMILLAS (la causa #1 de errores):
  - Sin comillas SOLO: un numero (3, 2.5) o UNA palabra simple (relu, pip, pydicom).
  - TODO lo demas va entre comillas dobles: frases con espacios, versiones con
    guiones o rangos, rutas, comandos, simbolos (>=, /, :, -).
      version="3.6-3.9"   comando="pip install pydicom"   ruta="/usr/lib"
  - Cada { se cierra con UNA } y cada [ con UNA ]. No agregues llaves extra.

REGLAS DE FIDELIDAD (obligatorias):
  - Cada VALOR (numero, palabra o cadena) debe aparecer en el texto original.
  - Si el texto no da un dato, NO lo pongas. Nunca inventes numeros ni nombres.
  - Los nombres de concepto pueden resumir (ej. ::red, ::capa), los valores no.
  - Maximo 3 niveles de anidacion, 32 sub-conceptos por nivel, 16 propiedades.

SALIDA: exactamente dos lineas, sin JSON, sin markdown, sin explicacion:
PREGUNTA: una pregunta en espanol que este concepto responde (10 a 200 caracteres)
FRACTAL: la notacion fractal en UNA sola linea

LISTAS: un valor NO puede ser una lista [a,b]. Para varios elementos usa
sub-conceptos (::metodo{nombre=a},::metodo{nombre=b}) o una cadena "a, b".

EJEMPLO 1:
Texto: La red tiene 2 capas ocultas. La primera capa usa activacion relu y la segunda usa tanh.
PREGUNTA: Como esta compuesta la red y que activacion usa cada capa?
FRACTAL: ::red{capas_ocultas=2}[::capa{orden=1,activacion=relu},::capa{orden=2,activacion=tanh}]

EJEMPLO 2 (valores que necesitan comillas):
Texto: Instala pydicom con pip install pydicom. Requiere Python 3.6 o superior y es compatible con numpy y matplotlib.
PREGUNTA: Como se instala pydicom y que requisitos tiene?
FRACTAL: ::pydicom{instalacion="pip install pydicom"}[::requisito{nombre=Python,version="3.6 o superior"},::compatible{nombre=numpy},::compatible{nombre=matplotlib}]
"""


# ─────────────────────────────────────────────────────────────────────────────
# TOKENIZADOR Y PARSER (version Kimi, sin cambios de comportamiento)
# ─────────────────────────────────────────────────────────────────────────────

_TOKEN = re.compile(r"""
    (?P<CONCEPTO>::)
  | (?P<CADENA>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*')
  | (?P<NUMERO>-?\d+(?:\.\d+)?)
  | (?P<IDENT>[A-Za-z_][A-Za-z0-9_.\-]*)
  | (?P<SIMBOLO>[{}\[\],:=])
  | (?P<WS>\s+)
""", re.VERBOSE)


def _tokenizar(texto: str):
    tokens = []
    pos = 0
    for m in _TOKEN.finditer(texto):
        if m.start() != pos:
            raise ErrorSintaxis(f"caracter inesperado en posicion {pos}: {texto[pos]!r}")
        pos = m.end()
        if m.lastgroup == 'WS':
            continue
        tokens.append((m.lastgroup, m.group(), m.start()))
    if pos != len(texto):
        raise ErrorSintaxis(f"caracter inesperado en posicion {pos}: {texto[pos]!r}")
    return tokens


class _Parser:
    def __init__(self, tokens, max_profundidad, max_hijos, max_props):
        self.tok = tokens
        self.i = 0
        self.max_profundidad = max_profundidad
        self.max_hijos = max_hijos
        self.max_props = max_props
        self.total_nodos = 0

    def _error(self, esperado: str):
        if self.i < len(self.tok):
            _, valor, pos = self.tok[self.i]
            raise ErrorSintaxis(f"posicion {pos}: se esperaba {esperado}, se encontro {valor!r}")
        raise ErrorSintaxis(f"fin inesperado: se esperaba {esperado}")

    def _ver(self, valor: str) -> bool:
        return self.i < len(self.tok) and self.tok[self.i][1] == valor

    def _comer(self, valor: str):
        if not self._ver(valor):
            self._error(repr(valor))
        self.i += 1

    def _ident(self, que: str) -> str:
        if self.i >= len(self.tok) or self.tok[self.i][0] != 'IDENT':
            self._error(que)
        v = self.tok[self.i][1]
        self.i += 1
        return v

    def concepto(self, profundidad: int) -> Nodo:
        if profundidad > self.max_profundidad:
            raise ErrorSintaxis(f"profundidad {profundidad} supera el maximo ({self.max_profundidad})")
        self.total_nodos += 1
        if self.total_nodos > 512:
            raise ErrorSintaxis("demasiados nodos (maximo 512 por concepto raiz)")

        self._comer('::')
        nombre = self._ident("nombre de concepto")
        etiqueta = ""
        if self._ver(':'):
            self._comer(':')
            etiqueta = self._ident("etiqueta")

        self._comer('{')
        props = {}
        if not self._ver('}'):
            while True:
                clave = self._ident("clave de propiedad")
                if len(props) >= self.max_props:
                    raise ErrorSintaxis(f"demasiadas propiedades (maximo {self.max_props})")
                self._comer('=')
                if self.i >= len(self.tok):
                    self._error("valor")
                tipo, valor, pos = self.tok[self.i]
                if tipo == 'CADENA':
                    if valor.startswith("'"):          # 'cadena' con comilla simple
                        props[clave] = valor[1:-1].replace("\\'", "'")
                    else:
                        try:
                            props[clave] = json.loads(valor)
                        except json.JSONDecodeError:
                            raise ErrorSintaxis(f"posicion {pos}: cadena mal escapada")
                elif tipo == 'NUMERO':
                    props[clave] = float(valor) if ('.' in valor) else int(valor)
                elif tipo == 'IDENT':
                    props[clave] = valor
                else:
                    self._error("valor (numero, identificador o cadena)")
                self.i += 1
                if self._ver(','):
                    self._comer(',')
                    continue
                break
        self._comer('}')

        hijos = []
        if self._ver('['):
            self._comer('[')
            if not self._ver(']'):
                while True:
                    if len(hijos) >= self.max_hijos:
                        raise ErrorSintaxis(f"demasiados sub-conceptos (maximo {self.max_hijos})")
                    hijos.append(self.concepto(profundidad + 1))
                    if self._ver(','):
                        self._comer(',')
                        continue
                    break
            self._comer(']')

        return Nodo(nombre=nombre, etiqueta=etiqueta, props=props, hijos=hijos)


# ─────────────────────────────────────────────────────────────────────────────
# API TEXTO
# ─────────────────────────────────────────────────────────────────────────────

def validar(texto: str, max_profundidad: int = 3,
            max_hijos: int = 32, max_props: int = 16) -> Nodo:
    """Parsea y valida una cadena en notacion fractal. Devuelve el arbol (Nodo)."""
    if not isinstance(texto, str) or not texto.strip():
        raise ErrorSintaxis("cadena vacia")
    tokens = _tokenizar(texto.strip())
    if not tokens:
        raise ErrorSintaxis("cadena vacia")
    parser = _Parser(tokens, max_profundidad, max_hijos, max_props)
    raiz = parser.concepto(1)
    if parser.i != len(tokens):
        raise ErrorSintaxis(f"posicion {tokens[parser.i][2]}: contenido sobrante {tokens[parser.i][1]!r}")
    return raiz


def _esc_valor(v: Union[str, int, float]) -> str:
    if isinstance(v, bool):
        return '"true"' if v else '"false"'
    if isinstance(v, (int, float)):
        return repr(v)
    if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.\-]*', v):
        return v
    return json.dumps(v, ensure_ascii=False)


def renderizar(nodo: Nodo) -> str:
    """Forma canonica: estable, sin espacios, propiedades ordenadas.
    Dos conceptos equivalentes producen el mismo texto -> mismo hash."""
    s = '::' + nodo.nombre
    if nodo.etiqueta:
        s += ':' + nodo.etiqueta
    s += '{' + ','.join(f'{k}={_esc_valor(v)}' for k, v in sorted(nodo.props.items())) + '}'
    if nodo.hijos:
        s += '[' + ','.join(renderizar(h) for h in nodo.hijos) + ']'
    return s


def hash_canonico(nodo: Nodo) -> str:
    """SHA-256 de la forma canonica — identidad estable del concepto."""
    return hashlib.sha256(renderizar(nodo).encode('utf-8')).hexdigest()


def contar_nodos(nodo: Nodo) -> int:
    return 1 + sum(contar_nodos(h) for h in nodo.hijos)


_VALOR_SIMPLE = re.compile(r'-?\d+(?:\.\d+)?|[A-Za-z_][A-Za-z0-9_.\-]*')


def reparar(texto: str) -> str:
    """
    Reparacion conservadora de errores tipicos de los LLM, SIN cambiar el
    significado: pone entre comillas los valores que no son un numero ni una
    palabra simple (version=3.6-3.9 -> version="3.6-3.9").
    El resultado se vuelve a validar completo (sintaxis y fidelidad): si la
    reparacion no basta, se rechaza igual.
    """
    # Acentos y ñ FUERA de comillas (nombres y claves: tamaño -> tamano).
    # Lo que va entre comillas se respeta tal cual.
    partes = re.split(r'("(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\')', texto)
    for i in range(0, len(partes), 2):
        sin = unicodedata.normalize("NFKD", partes[i])
        partes[i] = "".join(c for c in sin if not unicodedata.combining(c))
    texto = "".join(partes)

    # Varios conceptos raiz separados por coma -> se agrupan bajo ::conjunto
    # (::a{..},::b{..}  ->  ::conjunto{}[::a{..},::b{..}])
    prof, en_cadena, comilla, raices = 0, False, '', 1
    for i, c in enumerate(texto):
        if en_cadena:
            if c == comilla and texto[i - 1] != '\\':
                en_cadena = False
        elif c in '"\'':
            en_cadena, comilla = True, c
        elif c in '{[':
            prof += 1
        elif c in '}]':
            prof -= 1
        elif c == ',' and prof == 0:
            raices += 1
    if raices > 1:
        texto = '::conjunto{}[' + texto.strip() + ']'

    # ::a{x=1}{y=2} (dos bloques de propiedades seguidos) -> ::a{x=1,y=2}
    texto = re.sub(r'\}\s*\{(?=\s*[A-Za-z_])', ',', texto)

    # clave=[a, b] (lista como valor, no permitida) -> clave="a, b"
    def _lista(m):
        items = [x.strip().strip('"\'') for x in m.group(2).split(',') if x.strip()]
        return m.group(1) + json.dumps(", ".join(items), ensure_ascii=False)
    texto = re.sub(r'([A-Za-z_][A-Za-z0-9_.\-]*\s*=\s*)\[([^\[\]:]*)\]', _lista, texto)

    def _q(m):
        valor = m.group(2).strip()
        if not valor or _VALOR_SIMPLE.fullmatch(valor):
            return m.group(0)
        return m.group(1) + json.dumps(valor, ensure_ascii=False)
    # clave=valor_sin_comillas hasta la siguiente , } o ]
    return re.sub(r'([A-Za-z_][A-Za-z0-9_.\-]*\s*=\s*)(?!["\'])([^,\}\]"\']+)', _q, texto)


def contexto_error(texto: str, error: Exception, radio: int = 25) -> str:
    """Fragmento alrededor de la posicion del error, para explicarle al
    modelo DONDE se equivoco (los LLM no cuentan caracteres)."""
    m = re.search(r'posicion (\d+)', str(error))
    if not m:
        return ""
    pos = int(m.group(1))
    ini, fin = max(0, pos - radio), min(len(texto), pos + radio)
    return f' cerca de: ...{texto[ini:pos]}<<AQUI>>{texto[pos:fin]}...'


# ─────────────────────────────────────────────────────────────────────────────
# API BINARIA (M2M) — la otra cara del mismo arbol
# ─────────────────────────────────────────────────────────────────────────────
# Formato:  b"NXF1" + tabla + nodo
#   tabla := varint(n) str*          (cada texto distinto se guarda UNA vez)
#   nodo  := ref(nombre) ref(etiqueta) varint(n_props) prop* varint(n_hijos) nodo*
#   prop  := ref(clave) tipo(1 byte) valor
#            tipo 0 = entero (varint zigzag) | 1 = float64 | 2 = texto (ref)
#   ref   := varint(indice en la tabla)
#   str   := varint(largo en bytes) + utf-8
# La tabla hace que los nombres repetidos (::serie, orden, fase...) cuesten
# 1 byte cada vez que se repiten, en vez de volver a escribirse.

_MAGIA = b"NXF1"
_T_INT, _T_FLOAT, _T_STR = 0, 1, 2


def _varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _leer_varint(datos: bytes, i: int) -> Tuple[int, int]:
    n, desplaz = 0, 0
    while True:
        if i >= len(datos):
            raise ErrorSintaxis("binario truncado (varint)")
        b = datos[i]
        i += 1
        n |= (b & 0x7F) << desplaz
        if not b & 0x80:
            return n, i
        desplaz += 7
        if desplaz > 63:
            raise ErrorSintaxis("varint demasiado largo")


def _str_b(s: str) -> bytes:
    b = s.encode('utf-8')
    return _varint(len(b)) + b


def _leer_str(datos: bytes, i: int) -> Tuple[str, int]:
    n, i = _leer_varint(datos, i)
    if i + n > len(datos):
        raise ErrorSintaxis("binario truncado (texto)")
    return datos[i:i + n].decode('utf-8'), i + n


def _valor_texto(v) -> Union[str, None]:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return None
    return str(v)


def a_bytes(nodo: Nodo) -> bytes:
    """Serializa el arbol a binario compacto para transmision M2M."""
    tabla, indice = [], {}

    def ref(s: str) -> bytes:
        if s not in indice:
            indice[s] = len(tabla)
            tabla.append(s)
        return _varint(indice[s])

    def nodo_b(n: Nodo) -> bytes:
        out = bytearray(ref(n.nombre) + ref(n.etiqueta))
        out += _varint(len(n.props))
        for k, v in sorted(n.props.items()):
            out += ref(k)
            vt = _valor_texto(v)
            if vt is not None:
                out += bytes([_T_STR]) + ref(vt)
            elif isinstance(v, int):
                out += bytes([_T_INT]) + _varint((v << 1) ^ (v >> 63))   # zigzag
            else:
                out += bytes([_T_FLOAT]) + struct.pack('<d', v)
        out += _varint(len(n.hijos))
        for h in n.hijos:
            out += nodo_b(h)
        return bytes(out)

    cuerpo = nodo_b(nodo)
    cabecera = _varint(len(tabla)) + b''.join(_str_b(s) for s in tabla)
    return _MAGIA + cabecera + cuerpo


def desde_bytes(datos: bytes, max_profundidad: int = 3) -> Nodo:
    """Reconstruye el arbol desde binario. Valida estructura y limites."""
    if not datos.startswith(_MAGIA):
        raise ErrorSintaxis("no es un concepto NXF1")
    i = len(_MAGIA)
    n_tabla, i = _leer_varint(datos, i)
    if n_tabla > 4096:
        raise ErrorSintaxis("tabla de textos demasiado grande")
    tabla = []
    for _ in range(n_tabla):
        s, i = _leer_str(datos, i)
        tabla.append(s)

    def leer_ref(j: int) -> Tuple[str, int]:
        k, j = _leer_varint(datos, j)
        if k >= len(tabla):
            raise ErrorSintaxis("referencia fuera de la tabla")
        return tabla[k], j

    def leer(j: int, prof: int) -> Tuple[Nodo, int]:
        if prof > max_profundidad:
            raise ErrorSintaxis("profundidad excedida en binario")
        nombre, j = leer_ref(j)
        etiqueta, j = leer_ref(j)
        n_props, j = _leer_varint(datos, j)
        if n_props > 16:
            raise ErrorSintaxis("demasiadas propiedades en binario")
        props = {}
        for _ in range(n_props):
            k, j = leer_ref(j)
            if j >= len(datos):
                raise ErrorSintaxis("binario truncado (tipo)")
            t = datos[j]
            j += 1
            if t == _T_INT:
                z, j = _leer_varint(datos, j)
                props[k] = (z >> 1) ^ -(z & 1)
            elif t == _T_FLOAT:
                if j + 8 > len(datos):
                    raise ErrorSintaxis("binario truncado (float)")
                props[k] = struct.unpack('<d', datos[j:j + 8])[0]
                j += 8
            elif t == _T_STR:
                props[k], j = leer_ref(j)
            else:
                raise ErrorSintaxis(f"tipo de valor desconocido: {t}")
        n_hijos, j = _leer_varint(datos, j)
        if n_hijos > 32:
            raise ErrorSintaxis("demasiados sub-conceptos en binario")
        hijos = []
        for _ in range(n_hijos):
            h, j = leer(j, prof + 1)
            hijos.append(h)
        return Nodo(nombre, etiqueta, props, hijos), j

    nodo, fin = leer(i, 1)
    if fin != len(datos):
        raise ErrorSintaxis("bytes sobrantes al final")
    return nodo


# ─────────────────────────────────────────────────────────────────────────────
# FIDELIDAD — los valores deben venir del texto original
# ─────────────────────────────────────────────────────────────────────────────

def _normalizar(s: str) -> str:
    """minusculas, sin acentos, _ y - como espacio."""
    s = unicodedata.normalize('NFKD', str(s).lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[_\-]+', ' ', s)


# Claves estructurales: su valor es la posicion del sub-concepto dentro del
# arbol (orden=1, orden=2...), no un dato del texto. Se permiten enteros
# pequenos en ellas aunque no aparezcan escritos ("la primera capa" -> orden=1).
CLAVES_ESTRUCTURALES = {"orden", "idx", "indice", "posicion", "paso", "nivel"}


def _valores(nodo: Nodo):
    for k, v in nodo.props.items():
        yield k, v
    for h in nodo.hijos:
        yield from _valores(h)


def _numero_en_texto(n: Union[int, float], texto_norm: str) -> bool:
    candidatos = {str(n)}
    if isinstance(n, float):
        if n.is_integer():
            candidatos.add(str(int(n)))
        candidatos.add(str(n).replace('.', ','))      # decimal con coma
    for c in candidatos:
        if re.search(r'(?<![\d.,])' + re.escape(c) + r'(?![\d])', texto_norm):
            return True
    return False


def verificar_fidelidad(nodo: Nodo, texto_original: str,
                        umbral_palabras: float = 0.8) -> List[str]:
    """
    Devuelve la lista de valores que NO se encontraron en el texto original.
    Lista vacia = concepto fiel.

    - Excepcion: claves estructurales (orden, idx, ...) con enteros 0..32.
    - Numeros: deben aparecer literalmente (3 -> "3", 2.5 -> "2.5" o "2,5").
    - Texto: al menos el 80% de sus palabras (de 4+ letras) deben aparecer en
      el texto; se compara por las primeras 5 letras para tolerar
      plurales/conjugaciones (activaciones ~ activacion).
    """
    texto_norm = _normalizar(texto_original)
    palabras_texto = set(re.findall(r'[a-z0-9]+', texto_norm))
    prefijos_texto = {p[:5] for p in palabras_texto if len(p) >= 4}
    faltantes = []

    for k, v in _valores(nodo):
        if isinstance(v, bool):
            continue
        if (k.lower() in CLAVES_ESTRUCTURALES and isinstance(v, int)
                and 0 <= v <= 32):
            continue
        if isinstance(v, (int, float)):
            if not _numero_en_texto(v, texto_norm):
                faltantes.append(str(v))
            continue
        palabras = [p for p in re.findall(r'[a-z0-9]+', _normalizar(v))]
        if not palabras:
            continue
        # numeros dentro de cadenas tambien deben existir
        for p in palabras:
            if p.isdigit() and p not in palabras_texto:
                faltantes.append(str(v))
                break
        else:
            largas = [p for p in palabras if len(p) >= 4 and not p.isdigit()]
            if not largas:
                continue
            encontradas = sum(1 for p in largas if p[:5] in prefijos_texto)
            if encontradas / len(largas) < umbral_palabras:
                faltantes.append(str(v))
    return faltantes


# ─────────────────────────────────────────────────────────────────────────────
# PRUEBA
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    print("── Sintaxis ──")
    for d in ['::red{capas=3,fn=relu}[::capa{idx=0}[::neurona{pesos=w0,bias=b0}]]',
              '::solitario{}',
              '::mal{sin_cierre']:
        try:
            n = validar(d)
            print(f"OK    {renderizar(n)}  ({contar_nodos(n)} nodos)")
        except ErrorSintaxis as e:
            print(f"FALLA {d!r}: {e}")

    print("\n── Texto <-> binario (mismo hash) ──")
    n = validar('::estudio:TC{region=torax,cortes=120,grosor_mm=1.25,nota="con contraste"}'
                '[::serie{orden=1,fase=arterial},::serie{orden=2,fase=venosa,retardo=-5}]')
    b = a_bytes(n)
    n2 = desde_bytes(b)
    t = renderizar(n).encode('utf-8')
    print(f"texto  : {len(t)} bytes")
    print(f"binario: {len(b)} bytes")
    print(f"hash igual: {hash_canonico(n) == hash_canonico(n2)}")

    print("\n── Fidelidad ──")
    texto = "La red tiene 2 capas ocultas. La primera usa activacion relu y la segunda tanh."
    fiel = validar('::red{capas_ocultas=2}[::capa{orden=1,activacion=relu},::capa{orden=2,activacion=tanh}]')
    inventado = validar('::red{capas=3,fn=sigmoid}[::capa{orden=1,activacion=relu}]')
    print(f"fiel      -> faltantes: {verificar_fidelidad(fiel, texto)}")
    print(f"inventado -> faltantes: {verificar_fidelidad(inventado, texto)}")
