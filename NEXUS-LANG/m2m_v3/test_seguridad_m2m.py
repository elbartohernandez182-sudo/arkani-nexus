#!/usr/bin/env python3
"""
Pruebas de seguridad del núcleo M2M v3. No toca las llaves reales: todo pasa en una carpeta temporal.
  python3 test_seguridad_m2m.py                 usa /opt/arkani/NEXUS/memoria_fractal/m2m/arkani_v2.dict
  python3 test_seguridad_m2m.py --dict RUTA     usa otro diccionario
Debe terminar en «OK». Cada prueba es un ataque o un error real que la puerta debe frenar.
"""
import os, sys, json, shutil, struct, tempfile, unittest, argparse
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import m2m_v3 as m
import zstandard as zstd

DICT = None


class Reloj:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class PruebasM2M(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="m2m_test_"))
        shutil.copy(DICT, self.dir / "arkani_v2.dict")
        self.L = m.Llavero(self.dir)
        for n in ("alpha", "beta_dail", "beta_memo"):
            self.L.crear(n)
        self.reloj = Reloj()
        self.alpha = m.Puerta("alpha", self.dir, reloj=self.reloj)
        self.dail = m.Puerta("beta_dail", self.dir, reloj=self.reloj)
        self.memo = m.Puerta("beta_memo", self.dir, reloj=self.reloj)
        self.llamada = {"herramienta": "buscar_memoria", "args": {"q": "sillas low-poly", "n": 4}}

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def falla(self, codigo, fn, *a):
        with self.assertRaises(m.ErrorM2M) as c:
            fn(*a)
        self.assertEqual(c.exception.codigo, codigo, str(c.exception))

    # ---------------- lo normal funciona
    def test_ida_y_vuelta(self):
        r = self.alpha.abrir(self.dail.empaquetar("llamada", "alpha", self.llamada))
        self.assertEqual(r["origen"], "beta_dail"); self.assertEqual(r["cuerpo"], self.llamada)

    def test_todos_los_tipos(self):
        casos = [("respuesta", {"llamada": "l1", "ok": True, "texto": "Listo. Tú decides."}),
                 ("estado", {"cpu": 12, "vram_gb": 7.5, "cola": 1}),
                 ("aprendido", {"titulo": "Lección 1", "fuente": "memoria_fractal"}),
                 ("presencia", {"eph_id": "a1b2c3d4e5f6", "zona": "parque", "ttl": 60, "edad_verif": True}),
                 ("item", {"item_id": "it_1", "titulo": "silla de madera", "precio": 350, "zona": "centro"})]
        for t, c in casos:
            self.assertEqual(self.alpha.abrir(self.dail.empaquetar(t, "alpha", c))["cuerpo"], c)
        a = {"version": "alpha5.1", "sha256": "ab" * 32, "archivos": 3}
        self.assertEqual(self.dail.abrir(self.alpha.empaquetar("actualizacion", "beta_dail", a))["cuerpo"], a)

    # ---------------- ataques
    def test_repeticion(self):
        x = self.dail.empaquetar("llamada", "alpha", self.llamada)
        self.alpha.abrir(x)
        self.falla("repeticion", self.alpha.abrir, x)

    def test_destino_equivocado(self):
        x = self.alpha.empaquetar("llamada", "beta_memo", self.llamada)
        self.falla("destino", self.dail.abrir, x)

    def test_mensaje_viejo_y_futuro(self):
        x = self.dail.empaquetar("llamada", "alpha", self.llamada)
        self.reloj.t += 61
        self.falla("tiempo", self.alpha.abrir, x)
        self.reloj.t -= 200
        self.falla("tiempo", self.alpha.abrir, x)

    def test_alterar_un_byte(self):
        x = bytearray(self.dail.empaquetar("llamada", "alpha", self.llamada))
        for pos in (3, 10, 20, 40, len(x) - 1):          # huella, ts, nonce, firma, contenido
            y = bytearray(x); y[pos] ^= 1
            with self.assertRaises(m.ErrorM2M):
                self.alpha.abrir(bytes(y))

    def test_cambiar_cabecera_y_refirmar_con_otra_llave(self):
        # beta_memo intenta hacerse pasar por beta_dail: firma con SU llave un sobre que dice origen beta_dail
        plano = m.canon({"tipo": "llamada", "origen": "beta_dail", "destino": "alpha", "cuerpo": self.llamada})
        ts, nonce = int(self.reloj() * 1000), b"\x01" * 12
        f = self.L.privada("beta_memo").sign(m.Puerta._a_firmar(3, self.alpha.huella, ts, nonce, len(plano), plano))
        x = m.CAB.pack(m.MAGIA, 3, self.alpha.huella, ts, nonce, len(plano), f) + self.alpha._c.compress(plano)
        self.falla("firma", self.alpha.abrir, x)

    def test_bomba_de_descompresion(self):
        plano = b'{"tipo":"estado","origen":"beta_dail","destino":"alpha","cuerpo":{"x":"' + b"A" * 5_000_000 + b'"}}'
        comp = self.alpha._c.compress(plano)
        self.assertLess(len(comp), 64 * 1024)               # la bomba sí cabe en el cable…
        x = m.CAB.pack(m.MAGIA, 3, self.alpha.huella, int(self.reloj() * 1000), b"\x02" * 12, 100, b"\x00" * 64) + comp
        self.falla("tamaño", self.alpha.abrir, x)           # …pero no se descomprime más de 64 KB

    def test_largo_declarado_gigante(self):
        x = m.CAB.pack(m.MAGIA, 3, self.alpha.huella, int(self.reloj() * 1000), b"\x03" * 12, 10**9, b"\x00" * 64) + b"x"
        self.falla("tamaño", self.alpha.abrir, x)

    def test_diccionario_distinto(self):
        x = bytearray(self.dail.empaquetar("llamada", "alpha", self.llamada))
        x[3:7] = b"\xde\xad\xbe\xef"
        self.falla("diccionario", self.alpha.abrir, bytes(x))

    def test_version_vieja(self):
        self.falla("version", self.alpha.abrir, json.dumps({"tipo": "llamada", "nodo": "beta_dail"}).encode() + b" " * 120)
        x = bytearray(self.dail.empaquetar("llamada", "alpha", self.llamada)); x[2] = 2
        self.falla("version", self.alpha.abrir, bytes(x))

    def test_llave_revocada_y_nodo_desconocido(self):
        x = self.dail.empaquetar("llamada", "alpha", self.llamada)
        self.L.revocar("beta_dail")
        self.falla("revocada", self.alpha.abrir, x)
        self.falla("llave", self.dail.empaquetar, "llamada", "alpha", self.llamada)    # su privada ya no se usa

    def test_beta_no_manda_actualizaciones_ni_moderacion(self):
        self.falla("rol", self.dail.empaquetar, "actualizacion", "alpha", {"version": "x", "sha256": "ab" * 32})
        self.falla("rol", self.dail.empaquetar, "moderacion", "alpha", {"item_id": "it_1", "estado": "oculto"})

    def test_inyeccion_en_args(self):
        malos = [{"herramienta": "ejecutar_shell", "args": {"cmd": "rm -rf /"}},
                 {"herramienta": "ejecutar_en_sandbox", "args": {"codigo": "print(1)"}},
                 {"herramienta": "consultar_nexus_rad", "args": {"q": "x"}},
                 {"herramienta": "buscar_memoria", "args": {"q": "x" * 5000}},
                 {"herramienta": "buscar_memoria", "args": {"__class__": "x"}},
                 {"herramienta": "buscar_memoria", "args": {"q": {"a": {"b": {"c": {"d": 1}}}}}},
                 {"herramienta": "buscar_memoria", "args": {"q": "x"}, "extra": "campo colado"}]
        for c in malos:
            with self.assertRaises(m.ErrorM2M, msg=str(c)[:60]):
                self.dail.empaquetar("llamada", "alpha", c)

    def test_inyeccion_llega_por_el_cable_firmada(self):
        # aunque un Beta modificado firme algo fuera de esquema, el Alpha lo rechaza al abrir
        plano = m.canon({"tipo": "llamada", "origen": "beta_dail", "destino": "alpha",
                         "cuerpo": {"herramienta": "ejecutar_shell", "args": {"cmd": "rm -rf /"}}})
        ts, nonce = int(self.reloj() * 1000), b"\x04" * 12
        f = self.L.privada("beta_dail").sign(m.Puerta._a_firmar(3, self.alpha.huella, ts, nonce, len(plano), plano))
        x = m.CAB.pack(m.MAGIA, 3, self.alpha.huella, ts, nonce, len(plano), f) + self.alpha._c.compress(plano)
        self.falla("herramienta", self.alpha.abrir, x)

    def test_json_anidado_hasta_reventar(self):
        plano = (b'{"tipo":"estado","origen":"beta_dail","destino":"alpha","cuerpo":' + b"[" * 30000 + b"]" * 30000 + b"}")
        x = m.CAB.pack(m.MAGIA, 3, self.alpha.huella, int(self.reloj() * 1000), b"\x05" * 12, len(plano), b"\x00" * 64) + self.alpha._c.compress(plano)
        with self.assertRaises(m.ErrorM2M):
            self.alpha.abrir(x)

    def test_basura(self):
        for x in (b"", b"AK", os.urandom(200), b"AK\x03" + os.urandom(150)):
            with self.assertRaises(m.ErrorM2M):
                self.alpha.abrir(x)

    # ---------------- lo que nunca sale
    def test_no_salen_llaves(self):
        self.falla("secreto", self.alpha.empaquetar, "respuesta", "beta_dail", {"llamada": "l", "ok": True, "texto": "api_key = sk-abcdefghijklmnopqrstu"})

    def test_nada_medico_a_betas(self):
        self.falla("medico", self.alpha.empaquetar, "respuesta", "beta_dail", {"llamada": "l", "ok": True, "texto": "El paciente Juan tiene un nódulo"})

    def test_conocimiento_medico_si_sale(self):
        c = {"llamada": "l", "ok": True, "texto": "En el paciente con hidrocefalia el índice de Evans es mayor de 0.3 (DICOM no aplica)."}
        self.assertEqual(self.dail.abrir(self.alpha.empaquetar("respuesta", "beta_dail", c))["cuerpo"], c)

    def test_identificadores_de_paciente_no_salen(self):
        for t in ("expediente 123456 con TC", "CURP GOMC800101HVZRRS09", "NSS: 12345678901", "PatientName=X", "ver estudio.dcm"):
            self.falla("medico", self.alpha.empaquetar, "respuesta", "beta_dail", {"llamada": "l", "ok": True, "texto": t})

    def test_privada_con_permisos_600(self):
        self.assertEqual(oct((self.dir / "llaves" / "alpha.llave").stat().st_mode & 0o777), "0o600")
        self.assertNotIn("llave", json.dumps(self.L.lista()).replace("llaves", ""))   # el registro solo trae públicas


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dict", default=str(m.DICT_DEF))
    a, resto = ap.parse_known_args()
    DICT = Path(a.dict)
    if not DICT.exists():
        sys.exit(f"✖ No encuentro el diccionario {DICT} (usa --dict RUTA)")
    unittest.main(argv=[sys.argv[0]] + resto, verbosity=2)
