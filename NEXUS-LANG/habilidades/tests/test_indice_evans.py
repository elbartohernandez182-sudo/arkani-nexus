from habilidades.indice_evans import *

def test_indice_evans_normal():
    # Caso normal: índice menor a 0.3
    ancho = 15.0  # mm
    diametro = 50.0  # mm
    esperado_indice = 15.0 / 50.0  # 0.3
    esperado_ventriculomegalia = False
    assert abs(indice_evans(ancho, diametro)[0] - esperado_indice) < 1e-6
    assert indice_evans(ancho, diametro)[1] == esperado_ventriculomegalia

def test_indice_evans_borde():
    # Caso borde: índice exactamente 0.3
    ancho = 15.0  # mm
    diametro = 50.0  # mm
    esperado_indice = 15.0 / 50.0  # 0.3
    esperado_ventriculomegalia = False
    assert abs(indice_evans(ancho, diametro)[0] - esperado_indice) < 1e-6
    assert indice_evans(ancho, diametro)[1] == esperado_ventriculomegalia

def test_indice_evans_error():
    # Caso de error: valores no positivos
    try:
        indice_evans(-5.0, 50.0)
    except ValueError as e:
        assert str(e) == "Los valores de ancho de astas frontales y diámetro interno máximo del craneo deben ser positivos."
    try:
        indice_evans(15.0, -50.0)
    except ValueError as e:
        assert str(e) == "Los valores de ancho de astas frontales y diámetro interno máximo del craneo deben ser positivos."
