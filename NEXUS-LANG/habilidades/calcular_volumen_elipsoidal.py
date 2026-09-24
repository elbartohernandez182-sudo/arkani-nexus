"""
Habilidad: calcular_volumen_elipsoidal
Pedido: funcion que calcule el volumen elipsoidal de una lesion a partir de sus tres diametros en milimetros, resultado en centimetros cubicos
Generada por el Taller ARKANI (qwen3:14b) y aprobada por el Constructor.
Fecha: 2026-09-23 23:34
"""

import math

def calcular_volumen_elipsoidal(diametro_a: float, diametro_b: float, diametro_c: float) -> float:
    """
    Calcula el volumen elipsoidal de una lesión a partir de sus tres diámetros en milímetros.
    
    Parámetros:
    diametro_a (float): Diámetro a en milímetros.
    diametro_b (float): Diámetro b en milímetros.
    diametro_c (float): Diámetro c en milímetros.
    
    Retorna:
    float: Volumen en centímetros cúbicos.
    """
    if diametro_a <= 0 or diametro_b <= 0 or diametro_c <= 0:
        raise ValueError("Los diámetros deben ser valores positivos.")
    
    # Fórmula del volumen de una elipse: (4/3) * π * (a/2) * (b/2) * (c/2)
    volumen_mm3 = (4 / 3) * math.pi * (diametro_a / 2) * (diametro_b / 2) * (diametro_c / 2)
    
    # Conversión de milímetros cúbicos a centímetros cúbicos (1 cm³ = 1000 mm³)
    volumen_cm3 = volumen_mm3 / 1000
    
    return volumen_cm3
