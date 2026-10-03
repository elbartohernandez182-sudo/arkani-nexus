"""
Habilidad: indice_evans
Pedido: funcion indice_evans(ancho_astas_frontales_mm, diametro_interno_maximo_craneo_mm) que devuelva el indice de Evans y si es mayor a 0.3 indique ventriculomegalia
Generada por el Taller ARKANI (qwen3:14b) y aprobada por el Constructor.
Fecha: 2026-10-02 18:50
"""

def indice_evans(ancho_astas_frontales_mm: float, diametro_interno_maximo_craneo_mm: float) -> tuple[float, bool]:
    """
    Calcula el índice de Evans y determina si hay ventriculomegalia.

    Parámetros:
    ancho_astas_frontales_mm (float): Ancho de las astas frontales en milímetros.
    diametro_interno_maximo_craneo_mm (float): Diámetro interno máximo del craneo en milímetros.

    Retorna:
    tuple[float, bool]: El índice de Evans y un booleano indicando si hay ventriculomegalia.
    """
    if ancho_astas_frontales_mm <= 0 or diametro_interno_maximo_craneo_mm <= 0:
        raise ValueError("Los valores de ancho de astas frontales y diámetro interno máximo del craneo deben ser positivos.")
    
    indice = ancho_astas_frontales_mm / diametro_interno_maximo_craneo_mm
    ventriculomegalia = indice > 0.3
    
    return indice, ventriculomegalia
