from habilidades.calcular_volumen_elipsoidal import *

def test_volumen_elipsoidal_normal():
    # Caso normal: diámetros 10, 10, 10 mm
    esperado = (4 / 3) * math.pi * (10 / 2) * (10 / 2) * (10 / 2) / 1000  # mm3 -> cm3
    assert abs(calcular_volumen_elipsoidal(10, 10, 10) - esperado) < 1e-6

def test_volumen_elipsoidal_borde():
    # Caso borde: diámetros 0.1, 0.1, 0.1 mm
    esperado = (4 / 3) * math.pi * (0.1 / 2) * (0.1 / 2) * (0.1 / 2) / 1000  # mm3 -> cm3
    assert abs(calcular_volumen_elipsoidal(0.1, 0.1, 0.1) - esperado) < 1e-6

def test_volumen_elipsoidal_error():
    try:
        calcular_volumen_elipsoidal(-5, 10, 10)
    except ValueError as e:
        assert str(e) == "Los diámetros deben ser valores positivos."
