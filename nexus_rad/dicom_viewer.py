"""
dicom_viewer.py — NEXUS-RAD
Visor DICOM real usando pydicom. Extrae el estudio empaquetado en .nxf,
lee metadata y renderiza cada corte como PNG aplicando ventana/nivel
(windowing) -- el ajuste de brillo/contraste estandar en radiologia.
"""
import os
import sys
import shutil
import numpy as np
import pydicom
from PIL import Image
from io import BytesIO
from functools import lru_cache

NEXUS_LANG_DIR = os.path.expanduser("~/NEXUS/NEXUS-LANG")

VISOR_TEMP_DIR = None  # se configura desde main.py (NEXUS_RAD_DIR/visor_temp)


def configurar_temp_dir(ruta: str):
    global VISOR_TEMP_DIR
    VISOR_TEMP_DIR = ruta
    os.makedirs(VISOR_TEMP_DIR, exist_ok=True)


def _carpeta_extraida(accession_number: str) -> str:
    return os.path.join(VISOR_TEMP_DIR, accession_number)


def _listar_archivos_recursivo(carpeta: str) -> list:
    """Recorre subcarpetas (los estudios reales vienen organizados por
    serie) e ignora archivos ocultos/de sistema (.DS_Store, DICOMDIR, etc)."""
    archivos = []
    for root, dirs, files in os.walk(carpeta):
        for f in files:
            if not f.startswith("."):
                archivos.append(os.path.join(root, f))
    archivos.sort()
    return archivos


def extraer_estudio(ruta_nxf: str, accession_number: str) -> list:
    """
    Extrae el .nxf a una carpeta temporal usando el NexusPackager real
    del proyecto (formato propio, NO es un ZIP estandar), y devuelve la
    lista de rutas a los archivos DICOM.

    Si una extraccion anterior quedo a medias (carpeta cacheada pero sin
    archivos reales dentro, por una falla previa), se vuelve a intentar
    desde cero en lugar de asumir que ya estaba lista -- ese fue el bug
    real detras del "Estudio vacio".
    """
    carpeta = _carpeta_extraida(accession_number)

    def _intentar_extraer():
        os.makedirs(carpeta, exist_ok=True)
        if NEXUS_LANG_DIR not in sys.path:
            sys.path.insert(0, NEXUS_LANG_DIR)
        from nexus_fractal_packager import NexusPackager
        ok = NexusPackager.extraer_nxf(ruta_nxf, carpeta)
        if not ok:
            raise RuntimeError(f"NexusPackager.extraer_nxf fallo para {ruta_nxf}")

    ya_existe = os.path.isdir(carpeta) and os.listdir(carpeta)
    archivos = _listar_archivos_recursivo(carpeta) if ya_existe else []

    if not archivos:
        # No hay cache valido (o quedo vacio de un intento previo fallido):
        # limpiar y reintentar desde cero.
        if os.path.isdir(carpeta):
            shutil.rmtree(carpeta, ignore_errors=True)
        _intentar_extraer()
        archivos = _listar_archivos_recursivo(carpeta)

    if not archivos:
        raise RuntimeError(
            f"El .nxf se extrajo pero no se encontro ningun archivo dentro "
            f"({carpeta}). Verifica que {ruta_nxf} realmente contenga datos."
        )
    return archivos


@lru_cache(maxsize=32)
def _leer_dataset_cacheado(ruta_dcm: str):
    """
    Cachea el dataset de pydicom en memoria mientras el visor esta activo,
    para no releer el archivo del disco en cada ajuste del slider de
    Nivel/Ventana (rendimiento -- sugerencia valida de la revision).
    """
    return pydicom.dcmread(ruta_dcm, force=True)


def leer_metadata_estudio(rutas_dcm: list) -> dict:
    """Lee metadata basica del primer corte LEGIBLE (no asume que el
    primer archivo de la lista necesariamente tiene matriz de imagen)."""
    if not rutas_dcm:
        return {"error": "Estudio vacio"}

    ds = None
    ultimo_error = None
    for ruta in rutas_dcm:
        try:
            candidato = _leer_dataset_cacheado(ruta)
            _ = candidato.pixel_array  # forzar la decodificacion real aqui
            ds = candidato
            break
        except Exception as e:
            ultimo_error = str(e)
            continue

    if ds is None:
        return {
            "error": "No se encontraron archivos DICOM validos con matriz de imagen",
            "detalle_tecnico": ultimo_error,
            "num_cortes": len(rutas_dcm),
        }

    return {
        "num_cortes": len(rutas_dcm),
        "paciente_dicom": str(getattr(ds, "PatientName", "N/D")),
        "modalidad": str(getattr(ds, "Modality", "N/D")),
        "fecha_estudio": str(getattr(ds, "StudyDate", "N/D")),
        "descripcion": str(getattr(ds, "StudyDescription", "N/D")),
        "filas": int(getattr(ds, "Rows", 0)),
        "columnas": int(getattr(ds, "Columns", 0)),
        "window_center_default": _valor_o_none(getattr(ds, "WindowCenter", None)),
        "window_width_default": _valor_o_none(getattr(ds, "WindowWidth", None)),
    }


def _valor_o_none(v):
    """pydicom a veces regresa MultiValue (varias ventanas) -- tomamos la primera."""
    if v is None:
        return None
    try:
        if hasattr(v, "__iter__") and not isinstance(v, str):
            return float(list(v)[0])
        return float(v)
    except Exception:
        return None


def _pixel_spacing(ds) -> tuple:
    """
    Devuelve (espaciado_fila_mm, espaciado_columna_mm).
    Tag DICOM (0028,0030): ps[0] = espaciado entre filas (eje Y),
    ps[1] = espaciado entre columnas (eje X). Si no viene, usa 1.0mm
    como aproximacion (se reporta en pixel_spacing_asumido).
    """
    ps = getattr(ds, "PixelSpacing", None)
    if ps and len(ps) == 2:
        return float(ps[0]), float(ps[1])
    return 1.0, 1.0


def _unidad_intensidad(modalidad: str) -> str:
    """
    HU (Hounsfield) es una escala fisica exclusiva de TC -- calibrada
    contra agua=0/aire=-1000 mediante RescaleSlope/Intercept. En MR (y
    cualquier otra modalidad) el valor del pixel es intensidad de senal
    sin una escala fisica fija (depende de la secuencia, la bobina, el
    equipo) -- etiquetarlo "HU" seria incorrecto y enganoso clinicamente.
    """
    return "HU" if str(modalidad).upper() == "CT" else "señal (u.a.)"


def _medir_region_en_array(pixel_array: "np.ndarray", forma: str, x0: float, y0: float,
                            x1: float, y1: float, espaciado_fila: float, espaciado_col: float,
                            pixel_spacing_asumido: bool, modalidad: str = "CT") -> dict:
    xi0, xi1 = sorted((int(round(x0)), int(round(x1))))
    yi0, yi1 = sorted((int(round(y0)), int(round(y1))))
    xi0, yi0 = max(xi0, 0), max(yi0, 0)
    xi1 = min(xi1, pixel_array.shape[1])
    yi1 = min(yi1, pixel_array.shape[0])

    yy, xx = np.mgrid[yi0:yi1, xi0:xi1]
    if forma == "elipse":
        cx, cy = (xi0 + xi1) / 2, (yi0 + yi1) / 2
        rx, ry = max((xi1 - xi0) / 2, 0.5), max((yi1 - yi0) / 2, 0.5)
        mask = ((xx - cx) ** 2) / (rx ** 2) + ((yy - cy) ** 2) / (ry ** 2) <= 1
    else:  # rectangulo
        mask = np.ones_like(xx, dtype=bool)

    region = pixel_array[yi0:yi1, xi0:xi1][mask]
    if region.size == 0:
        return {"error": "Region vacia o fuera de la imagen"}

    return {
        "forma": forma,
        "area_mm2": round(float(mask.sum()) * espaciado_fila * espaciado_col, 2),
        "mean_hu": round(float(np.mean(region)), 2),
        "std_hu": round(float(np.std(region)), 2),
        "min_hu": round(float(np.min(region)), 2),
        "max_hu": round(float(np.max(region)), 2),
        "unidad": _unidad_intensidad(modalidad),
        "pixel_spacing_asumido": pixel_spacing_asumido,
    }


def medir_region(ruta_dcm: str, forma: str, x0: float, y0: float,
                  x1: float, y1: float) -> dict:
    """
    Mide una region (elipse o rectangulo) dibujada sobre el corte axial
    original. Coordenadas en pixeles de la imagen original.
    """
    ds = _leer_dataset_cacheado(ruta_dcm)
    pixel_array = ds.pixel_array.astype(np.float64)
    slope = float(getattr(ds, "RescaleSlope", 1))
    intercept = float(getattr(ds, "RescaleIntercept", 0))
    pixel_array = pixel_array * slope + intercept

    espaciado_fila, espaciado_col = _pixel_spacing(ds)
    return _medir_region_en_array(pixel_array, forma, x0, y0, x1, y1,
                                   espaciado_fila, espaciado_col,
                                   getattr(ds, "PixelSpacing", None) is None,
                                   getattr(ds, "Modality", "CT"))


def medir_region_plano(rutas_dcm: list, accession_number: str, plano: str, indice: int,
                        forma: str, x0: float, y0: float, x1: float, y1: float) -> dict:
    """Igual que medir_region, pero sobre un corte coronal o sagital
    reconstruido del volumen (antes solo funcionaba en axial)."""
    corte, mm_por_pixel = obtener_corte_hu_coronal_sagital(rutas_dcm, accession_number, plano, indice)
    modalidad = obtener_modalidad(rutas_dcm, accession_number)
    return _medir_region_en_array(corte, forma, x0, y0, x1, y1, mm_por_pixel, mm_por_pixel, False, modalidad)


def _medir_distancia_en_valores(x0: float, y0: float, x1: float, y1: float,
                                 espaciado_fila: float, espaciado_col: float,
                                 pixel_spacing_asumido: bool) -> dict:
    dx_mm = (x1 - x0) * espaciado_col
    dy_mm = (y1 - y0) * espaciado_fila
    distancia = float(np.sqrt(dx_mm ** 2 + dy_mm ** 2))
    return {
        "distancia_mm": round(distancia, 2),
        "pixel_spacing_asumido": pixel_spacing_asumido,
    }


def medir_distancia(ruta_dcm: str, x0: float, y0: float, x1: float, y1: float) -> dict:
    """Distancia en mm entre dos puntos del corte axial original."""
    ds = _leer_dataset_cacheado(ruta_dcm)
    espaciado_fila, espaciado_col = _pixel_spacing(ds)
    return _medir_distancia_en_valores(x0, y0, x1, y1, espaciado_fila, espaciado_col,
                                        getattr(ds, "PixelSpacing", None) is None)


def medir_distancia_plano(rutas_dcm: list, accession_number: str, plano: str, indice: int,
                           x0: float, y0: float, x1: float, y1: float) -> dict:
    """Igual que medir_distancia, pero sobre coronal o sagital."""
    _, mm_por_pixel = obtener_corte_hu_coronal_sagital(rutas_dcm, accession_number, plano, indice)
    return _medir_distancia_en_valores(x0, y0, x1, y1, mm_por_pixel, mm_por_pixel, False)


def _medir_punto_en_array(pixel_array: "np.ndarray", x: float, y: float, modalidad: str = "CT") -> dict:
    xi, yi = int(round(x)), int(round(y))
    if yi < 0 or yi >= pixel_array.shape[0] or xi < 0 or xi >= pixel_array.shape[1]:
        return {"error": "Punto fuera de la imagen"}
    return {"hu": round(float(pixel_array[yi, xi]), 1), "unidad": _unidad_intensidad(modalidad)}


def medir_punto(ruta_dcm: str, x: float, y: float) -> dict:
    """
    Sonda de intensidad: valor exacto de un solo pixel bajo el cursor (no
    un rectangulo pequeno simulando un punto -- lectura precisa real)
    sobre el corte axial original. En CT es HU real (Hounsfield); en
    otras modalidades (MR, etc.) es intensidad de senal sin escala fisica
    fija, por eso la unidad se etiqueta segun la Modality real del DICOM.
    """
    ds = _leer_dataset_cacheado(ruta_dcm)
    pixel_array = ds.pixel_array.astype(np.float64)
    slope = float(getattr(ds, "RescaleSlope", 1))
    intercept = float(getattr(ds, "RescaleIntercept", 0))
    pixel_array = pixel_array * slope + intercept
    return _medir_punto_en_array(pixel_array, x, y, getattr(ds, "Modality", "CT"))


def medir_punto_plano(rutas_dcm: list, accession_number: str, plano: str, indice: int,
                       x: float, y: float) -> dict:
    """Igual que medir_punto, pero sobre coronal o sagital."""
    corte, _ = obtener_corte_hu_coronal_sagital(rutas_dcm, accession_number, plano, indice)
    modalidad = obtener_modalidad(rutas_dcm, accession_number)
    return _medir_punto_en_array(corte, x, y, modalidad)


def medir_angulo_cobb(ruta_dcm: str, x0: float, y0: float, x1: float, y1: float,
                       x2: float, y2: float, x3: float, y3: float) -> dict:
    """
    Angulo de Cobb clinico real: dos lineas independientes definidas por
    4 puntos (linea A: p0-p1, linea B: p2-p3), se mide el angulo entre
    ambas (o su suplementario, se reporta el menor de los dos como es
    la convencion clinica). Puramente geometrico, no requiere leer HU,
    pero se deja aqui para mantener toda la logica de medicion junta.
    """
    ax, ay = x1 - x0, y1 - y0
    bx, by = x3 - x2, y3 - y2
    dot = ax * bx + ay * by
    mag_a = np.sqrt(ax ** 2 + ay ** 2)
    mag_b = np.sqrt(bx ** 2 + by ** 2)
    if mag_a == 0 or mag_b == 0:
        return {"error": "Linea de longitud cero"}
    coseno = max(-1.0, min(1.0, dot / (mag_a * mag_b)))
    angulo = float(np.degrees(np.arccos(coseno)))
    angulo_menor = min(angulo, 180 - angulo)
    return {"angulo_cobb_grados": round(angulo_menor, 1)}


_CACHE_VOLUMENES = {}


def _posicion_z(ds) -> float:
    """Posicion anatomica real del corte, para ordenar el volumen correctamente
    (mas confiable que el orden alfabetico de los nombres de archivo)."""
    try:
        pos = getattr(ds, "ImagePositionPatient", None)
        if pos and len(pos) == 3:
            return float(pos[2])
    except Exception:
        pass
    try:
        return float(getattr(ds, "SliceLocation"))
    except Exception:
        pass
    try:
        return float(getattr(ds, "InstanceNumber"))
    except Exception:
        return 0.0


def _serie_uid(ds) -> str:
    return str(getattr(ds, "SeriesInstanceUID", "serie_desconocida"))


def _es_orientacion_axial(ds):
    """
    Usa ImageOrientationPatient (los cosenos directores de fila/columna)
    para saber si un corte es axial de verdad -- el vector normal del
    plano debe apuntar principalmente en el eje Z. Devuelve None si el
    DICOM no trae esa etiqueta (no se puede saber).
    """
    iop = getattr(ds, "ImageOrientationPatient", None)
    if not iop or len(iop) != 6:
        return None
    fila = np.array(iop[0:3], dtype=float)
    col = np.array(iop[3:6], dtype=float)
    normal = np.cross(fila, col)
    eje_dominante = int(np.argmax(np.abs(normal)))
    return eje_dominante == 2  # normal principalmente en Z = corte axial


def _elegir_mejor_serie(rutas_dcm: list):
    """
    Agrupa los cortes por SeriesInstanceUID real y elige la mejor serie
    axial, devolviendo (ruta, dataset) en orden anatomico real (por
    posicion Z, no alfabetico).

    Se comparte entre construir_volumen (el MPR) y la vista axial "plana"
    + mediciones -- antes cada una filtraba distinto: el MPR si agrupaba
    por serie, pero la vista axial plana usaba TODOS los archivos del
    estudio ordenados alfabeticamente. En un estudio real con varias
    series en la misma carpeta (axial + reconstrucciones coronal/sagital
    del propio equipo, por ejemplo) eso mezclaba series -- el visor
    mostraba "Axial" pero el corte en realidad podia ser de la serie
    coronal. Ahora ambas rutas usan esta misma seleccion.
    """
    por_serie = {}
    for ruta in rutas_dcm:
        try:
            ds = _leer_dataset_cacheado(ruta)
        except Exception:
            continue
        por_serie.setdefault(_serie_uid(ds), []).append((ruta, ds))

    if not por_serie:
        raise RuntimeError("No se encontro ningun corte legible en el estudio")

    mejor_uid, mejor_es_axial, mejor_cantidad = None, False, -1
    for uid, entradas in por_serie.items():
        _, ds_muestra = entradas[0]
        es_axial = bool(_es_orientacion_axial(ds_muestra))
        cantidad = len(entradas)
        if mejor_uid is None or (es_axial and not mejor_es_axial) or \
           (es_axial == mejor_es_axial and cantidad > mejor_cantidad):
            mejor_uid, mejor_es_axial, mejor_cantidad = uid, es_axial, cantidad

    return sorted(por_serie[mejor_uid], key=lambda t: _posicion_z(t[1]))


_CACHE_RUTAS_AXIALES = {}


def listar_series_estudio(rutas_dcm: list) -> list:
    """
    Agrupa TODOS los archivos del estudio por SeriesInstanceUID real --
    a diferencia de _elegir_mejor_serie (que escoge solo UNA serie axial
    para el MPR), esto devuelve TODAS las series tal como vienen grabadas
    (Sag T1, Cor PD FS, Ax DP FS, etc. en un estudio de RM, por ejemplo),
    para el navegador de secuencias real -- cada serie es una adquisicion
    propia, no una reconstruccion.

    Devuelve una lista de dicts, ordenada por SeriesNumber (si viene) y
    luego por descripcion, cada una con sus rutas ya ordenadas por
    posicion anatomica real (o InstanceNumber si no hay geometria).
    """
    por_serie = {}
    for ruta in rutas_dcm:
        try:
            ds = _leer_dataset_cacheado(ruta)
        except Exception:
            continue
        uid = _serie_uid(ds)
        por_serie.setdefault(uid, []).append((ruta, ds))

    series = []
    for uid, entradas in por_serie.items():
        _, ds_muestra = entradas[0]
        try:
            entradas_ordenadas = sorted(entradas, key=lambda t: _posicion_z(t[1]))
        except Exception:
            entradas_ordenadas = sorted(
                entradas, key=lambda t: int(getattr(t[1], "InstanceNumber", 0) or 0))

        descripcion = str(getattr(ds_muestra, "SeriesDescription", "") or "").strip()
        if not descripcion:
            descripcion = str(getattr(ds_muestra, "Modality", "Serie"))
        try:
            numero_serie = int(getattr(ds_muestra, "SeriesNumber", 0) or 0)
        except (ValueError, TypeError):
            numero_serie = 0

        series.append({
            "serie_uid": uid,
            "descripcion": descripcion,
            "cantidad": len(entradas_ordenadas),
            "numero_serie": numero_serie,
            "rutas": [ruta for ruta, _ds in entradas_ordenadas],
        })

    series.sort(key=lambda s: (s["numero_serie"], s["descripcion"]))
    return series


def obtener_serie_por_uid(rutas_dcm: list, serie_uid: str) -> list:
    """Rutas (ya ordenadas) de UNA serie especifica por su UID -- para ver
    o medir sobre su stack nativo, sin pasar por el volumen/MPR."""
    for serie in listar_series_estudio(rutas_dcm):
        if serie["serie_uid"] == serie_uid:
            return serie["rutas"]
    raise ValueError(f"No se encontro la serie {serie_uid} en este estudio")


def generar_miniatura_serie(rutas_serie: list, tam: int = 72) -> bytes:
    """Miniatura del corte central de una serie nativa (sin pasar por el
    volumen/MPR) -- para las tarjetas del navegador de secuencias real."""
    indice_central = len(rutas_serie) // 2
    png_bytes = renderizar_corte(rutas_serie[indice_central])
    img = Image.open(BytesIO(png_bytes))
    img.thumbnail((tam, tam))
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()
def obtener_rutas_axiales_ordenadas(rutas_dcm: list, accession_number: str) -> list:
    """Rutas de la serie axial elegida, en orden anatomico real -- lo que
    debe usar la vista axial 'plana' y las mediciones, para que coincidan
    exactamente con el volumen 3D/MPR y no se mezclen cortes de otra
    serie. Cacheado por estudio (igual que el volumen)."""
    if accession_number not in _CACHE_RUTAS_AXIALES:
        entradas = _elegir_mejor_serie(rutas_dcm)
        _CACHE_RUTAS_AXIALES[accession_number] = [ruta for ruta, _ds in entradas]
    return _CACHE_RUTAS_AXIALES[accession_number]


_CACHE_MODALIDAD = {}


def obtener_modalidad(rutas_dcm: list, accession_number: str) -> str:
    """Modality real leida del propio DICOM (CT, MR, etc.) de la serie
    axial elegida -- usada para decidir si las mediciones de intensidad
    se etiquetan como HU (solo valido en CT) o como senal/unidades
    arbitrarias (MR y demas). Cacheado por estudio."""
    if accession_number not in _CACHE_MODALIDAD:
        modalidad = "CT"
        rutas_axiales = obtener_rutas_axiales_ordenadas(rutas_dcm, accession_number)
        if rutas_axiales:
            try:
                ds = _leer_dataset_cacheado(rutas_axiales[0])
                modalidad = str(getattr(ds, "Modality", "CT"))
            except Exception:
                pass
        _CACHE_MODALIDAD[accession_number] = modalidad
    return _CACHE_MODALIDAD[accession_number]


def construir_volumen(rutas_dcm: list):
    """
    Apila los cortes de UNA SOLA SERIE axial coherente (ordenados por su
    posicion anatomica real) en un volumen 3D real. Matematica pura
    (reslicing geometrico) -- NO usa ningun modelo de IA.
    """
    entradas_ordenadas = _elegir_mejor_serie(rutas_dcm)

    entradas_serie = []
    ref_shape = None
    espaciado_fila = espaciado_col = 1.0
    photometric = "MONOCHROME2"

    for ruta, ds in entradas_ordenadas:
        try:
            arr = ds.pixel_array.astype(np.float64)
            slope = float(getattr(ds, "RescaleSlope", 1))
            intercept = float(getattr(ds, "RescaleIntercept", 0))
            arr = arr * slope + intercept
        except Exception:
            continue

        if ref_shape is None:
            ref_shape = arr.shape
            espaciado_fila, espaciado_col = _pixel_spacing(ds)
            photometric = str(getattr(ds, "PhotometricInterpretation", "MONOCHROME2"))
        if arr.shape != ref_shape:
            continue  # dentro de la misma serie no deberia pasar, pero por seguridad

        entradas_serie.append((_posicion_z(ds), arr))

    if not entradas_serie:
        raise RuntimeError("No se pudo construir el volumen: la serie elegida no tiene cortes legibles")

    entradas_serie.sort(key=lambda t: t[0])

    espaciado_z = 1.0
    if len(entradas_serie) > 1:
        zs = [e[0] for e in entradas_serie]
        diffs = [abs(zs[i + 1] - zs[i]) for i in range(len(zs) - 1) if zs[i + 1] != zs[i]]
        if diffs:
            espaciado_z = float(np.median(diffs))

    volumen = np.stack([e[1] for e in entradas_serie], axis=0)
    return volumen, (espaciado_z, espaciado_fila, espaciado_col), photometric


def obtener_volumen_cacheado(rutas_dcm: list, accession_number: str):
    """Construir el volumen es costoso (lee y decodifica cientos de archivos),
    asi que se cachea en memoria por estudio mientras el servidor este activo."""
    if accession_number not in _CACHE_VOLUMENES:
        _CACHE_VOLUMENES[accession_number] = construir_volumen(rutas_dcm)
    return _CACHE_VOLUMENES[accession_number]


def info_planos(rutas_dcm: list, accession_number: str) -> dict:
    volumen, _, _ = obtener_volumen_cacheado(rutas_dcm, accession_number)
    z, filas, cols = volumen.shape
    return {"axial": {"num_cortes": z}, "coronal": {"num_cortes": filas}, "sagital": {"num_cortes": cols}}


def _aplicar_ventana(pixel_array: "np.ndarray", window_center, window_width, photometric: str) -> bytes:
    if window_center is None or window_width is None or window_width <= 0:
        window_center = float(np.mean(pixel_array))
        window_width = float(np.max(pixel_array) - np.min(pixel_array)) or 1.0

    minimo = window_center - window_width / 2
    maximo = window_center + window_width / 2
    imagen = np.clip(pixel_array, minimo, maximo)
    imagen = ((imagen - minimo) / (maximo - minimo) * 255.0).astype(np.uint8)

    if photometric == "MONOCHROME1":
        imagen = 255 - imagen

    img = Image.fromarray(imagen)
    if img.mode != "L":
        img = img.convert("L")
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def obtener_corte_hu_coronal_sagital(rutas_dcm: list, accession_number: str, plano: str, indice: int):
    """
    Devuelve (corte_hu, mm_por_pixel) para un corte coronal o sagital --
    el mismo corte geometrico real (con el flip vertical corregido y el
    reescalado a pixel isotropico) que usa renderizar_plano, pero SIN
    aplicar ventana/nivel, para poder MEDIR (HU, distancia, area) sobre
    estos planos igual que en axial.

    Al reescalar el eje Z al mismo espaciado que el eje en pantalla, el
    pixel queda cuadrado -- por eso mm_por_pixel es un solo numero, igual
    en X que en Y (a diferencia de axial, que puede tener espaciado de
    fila y columna distintos).
    """
    volumen, (espaciado_z, espaciado_fila, espaciado_col), _ = obtener_volumen_cacheado(
        rutas_dcm, accession_number)
    z, filas, cols = volumen.shape

    if plano == "coronal":
        if indice < 0 or indice >= filas:
            raise ValueError(f"Indice {indice} fuera de rango (coronal tiene {filas} cortes)")
        corte = np.flipud(volumen[:, indice, :])
        mm_por_pixel = espaciado_col if espaciado_col else 1.0
        ratio_alto = espaciado_z / espaciado_col if espaciado_col else 1.0
    elif plano == "sagital":
        if indice < 0 or indice >= cols:
            raise ValueError(f"Indice {indice} fuera de rango (sagital tiene {cols} cortes)")
        corte = np.flipud(volumen[:, :, indice])
        mm_por_pixel = espaciado_fila if espaciado_fila else 1.0
        ratio_alto = espaciado_z / espaciado_fila if espaciado_fila else 1.0
    else:
        raise ValueError("Solo coronal o sagital -- axial usa el archivo DICOM original directamente")

    if abs(ratio_alto - 1.0) > 0.01:
        alto_nuevo = max(1, int(round(corte.shape[0] * ratio_alto)))
        img_f = Image.fromarray(corte.astype(np.float32), mode='F')
        img_f = img_f.resize((corte.shape[1], alto_nuevo), Image.BICUBIC)
        corte = np.array(img_f, dtype=np.float64)

    return corte, mm_por_pixel


def renderizar_plano(rutas_dcm: list, accession_number: str, plano: str, indice: int,
                      window_center=None, window_width=None) -> bytes:
    """
    Extrae un corte de cualquiera de los 3 planos (axial/coronal/sagital)
    del volumen 3D real, corrige el aspecto geometrico segun el espaciado
    real entre cortes (para que no salga la imagen estirada), y aplica
    ventana/nivel. Reslicing puro -- sin IA.
    """
    volumen, _, photometric = obtener_volumen_cacheado(rutas_dcm, accession_number)
    z, filas, cols = volumen.shape

    if plano == "axial":
        if indice < 0 or indice >= z:
            raise ValueError(f"Indice {indice} fuera de rango (axial tiene {z} cortes)")
        corte = volumen[indice, :, :]
    elif plano in ("coronal", "sagital"):
        corte, _ = obtener_corte_hu_coronal_sagital(rutas_dcm, accession_number, plano, indice)
    else:
        raise ValueError(f"Plano invalido: {plano} (usa axial, coronal o sagital)")

    return _aplicar_ventana(corte, window_center, window_width, photometric)


def renderizar_mip(rutas_dcm: list, accession_number: str, eje: str = "axial",
                    window_center=None, window_width=None) -> bytes:
    """
    Proyeccion de Maxima Intensidad (MIP) real sobre todo el volumen 3D --
    tecnica estandar de radiologia (muy usada en angio-TC) para dar una
    vista tipo "3D" rapida sin necesitar un motor de raycasting/volume
    rendering completo. Matematica pura: np.max a lo largo de un eje del
    volumen ya construido. No es raycasting con opacidad ni iluminacion
    (eso es una fase futura si se justifica), pero es una proyeccion 3D
    real, no un mockup.
    """
    volumen, _, photometric = obtener_volumen_cacheado(rutas_dcm, accession_number)
    eje_idx = {"axial": 0, "coronal": 1, "sagital": 2}.get(eje, 0)
    proyeccion = np.max(volumen, axis=eje_idx)
    return _aplicar_ventana(proyeccion, window_center, window_width, photometric)


def generar_miniatura_plano(rutas_dcm: list, accession_number: str, plano: str,
                             tam: int = 72) -> bytes:
    """Miniatura PNG pequena del corte central de un plano (o de la
    proyeccion MIP si plano == '3d'), para el panel de vistas izquierdo --
    igual que las tarjetas de miniatura de Medcloud."""
    if plano == "3d":
        png_bytes = renderizar_mip(rutas_dcm, accession_number, eje="axial")
    else:
        volumen, _, _ = obtener_volumen_cacheado(rutas_dcm, accession_number)
        z, filas, cols = volumen.shape
        indice_central = {"axial": z, "coronal": filas, "sagital": cols}.get(plano, z) // 2
        png_bytes = renderizar_plano(rutas_dcm, accession_number, plano, indice_central)

    img = Image.open(BytesIO(png_bytes))
    img.thumbnail((tam, tam))
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def renderizar_corte(ruta_dcm: str, window_center: float = None,
                      window_width: float = None) -> bytes:
    """
    Lee un corte DICOM y lo convierte a PNG, aplicando ventana/nivel.
    Si no se especifica wc/ww, usa los valores del propio archivo o,
    si tampoco los trae, un rango automatico basado en el pixel_array.
    """
    ds = _leer_dataset_cacheado(ruta_dcm)
    pixel_array = ds.pixel_array.astype(np.float64)

    slope = float(getattr(ds, "RescaleSlope", 1))
    intercept = float(getattr(ds, "RescaleIntercept", 0))
    pixel_array = pixel_array * slope + intercept

    if window_center is None:
        window_center = _valor_o_none(getattr(ds, "WindowCenter", None))
    if window_width is None:
        window_width = _valor_o_none(getattr(ds, "WindowWidth", None))

    if window_center is None or window_width is None or window_width <= 0:
        window_center = float(np.mean(pixel_array))
        window_width = float(np.max(pixel_array) - np.min(pixel_array)) or 1.0

    minimo = window_center - window_width / 2
    maximo = window_center + window_width / 2

    imagen = np.clip(pixel_array, minimo, maximo)
    imagen = ((imagen - minimo) / (maximo - minimo) * 255.0).astype(np.uint8)

    # MONOCHROME1: convencion invertida (0=blanco) usada en algunas
    # radiografias digitales CR/DX -- sin esto se verian en negativo.
    photometric = str(getattr(ds, "PhotometricInterpretation", "MONOCHROME2"))
    if photometric == "MONOCHROME1":
        imagen = 255 - imagen

    img = Image.fromarray(imagen)
    if img.mode != "L":
        img = img.convert("L")

    buffer = BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()
