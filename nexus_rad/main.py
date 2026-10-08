"""
main.py — NEXUS-RAD Core Server
Expediente Electronico Medico + Worklist PACS + subida de estudios DICOM
empaquetados en .nxf (reutiliza nexus_fractal_packager.py de NEXUS-LANG,
sin duplicar el codigo).

Aplicacion INDEPENDIENTE de arkani_web.py — proceso, puerto y base de
datos propios. Se conecta al cerebro de Arkani via arkani_bridge.py
(modo RAD), no al reves.

Arranque:
    cd ~/NEXUS/NEXUS-RAD
    uvicorn main:app --host 127.0.0.1 --port 8090 --reload
"""
import os
import sys
import shutil
import hashlib
import tempfile
from datetime import datetime

from fastapi import FastAPI, Depends, HTTPException, status, UploadFile, File, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from typing import List

import models, schemas
from database import engine, get_db, NEXUS_RAD_DIR
from receta import generar_receta_pdf
from reporte_pdf import generar_reporte_radiologico_pdf, generar_ecg_pdf
import cie10
from auth import crear_sesion, sesion_actual, requiere_medico, requiere_epidemiologia, ROLES_MEDICOS, ROLES_LOGIN_PROFESIONAL
from auth import registrar_token_arkani, requiere_lectura_clinica
import dicom_viewer

# ── Reusar NexusPackager sin duplicar codigo ─────────────────
NEXUS_LANG_DIR = os.path.expanduser("~/NEXUS/NEXUS-LANG")
if NEXUS_LANG_DIR not in sys.path:
    sys.path.insert(0, NEXUS_LANG_DIR)
try:
    from nexus_fractal_packager import NexusPackager
    PACKAGER_DISPONIBLE = True
except Exception as e:
    print(f"[NEXUS-RAD] ADVERTENCIA: no se pudo importar NexusPackager: {e}")
    print(f"[NEXUS-RAD] Verifica que nexus_fractal_packager.py exista en {NEXUS_LANG_DIR}")
    PACKAGER_DISPONIBLE = False

# Crear tablas automaticamente al iniciar
models.Base.metadata.create_all(bind=engine)

DICOM_RAW_DIR = os.path.join(NEXUS_RAD_DIR, "dicom_raw")
DICOM_NXF_DIR = os.path.join(NEXUS_RAD_DIR, "dicom_nxf")
RECETAS_DIR = os.path.join(NEXUS_RAD_DIR, "recetas")
REPORTES_DIR = os.path.join(NEXUS_RAD_DIR, "reportes_radiologicos")
ECG_DIR = os.path.join(NEXUS_RAD_DIR, "ecg")
ECG_IMAGENES_DIR = os.path.join(ECG_DIR, "imagenes")
os.makedirs(DICOM_RAW_DIR, exist_ok=True)
os.makedirs(DICOM_NXF_DIR, exist_ok=True)
os.makedirs(RECETAS_DIR, exist_ok=True)
os.makedirs(REPORTES_DIR, exist_ok=True)
os.makedirs(ECG_IMAGENES_DIR, exist_ok=True)
dicom_viewer.configurar_temp_dir(os.path.join(NEXUS_RAD_DIR, "visor_temp"))

app = FastAPI(
    title="Nexus Rad - Core Server",
    description="Expediente Electronico Medico + Worklist PACS Radiologico",
    version="1.0.0",
)

# CORS restringido a localhost — a diferencia del doc original ("*"),
# esto evita que cualquier pagina en internet pueda llamar a este API
# si el puerto llegara a quedar expuesto por error.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8081", "http://127.0.0.1:8081",
                   "http://localhost:8090", "http://127.0.0.1:8090"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── UNIDADES MÉDICAS (v2): filtro por unidad, buscador, administración ──
import unidades
app.middleware("http")(unidades.middleware_unidad)
app.include_router(unidades.router)
app.include_router(unidades.buscador)


@app.get("/unidad.html")
def pagina_unidad():
    return FileResponse(os.path.join(os.path.dirname(__file__), "templates", "unidad.html"))


app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")

# ── ENLACE CON ARKANI (v6) ─────────────────────────────────────
ARKANI_URL = os.environ.get("ARKANI_URL", "http://127.0.0.1:8081")
registrar_token_arkani()


@app.get("/arkani/estado")
def arkani_estado():
    """NEXUS-RAD pregunta si el cerebro (Arkani) esta en linea."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"{ARKANI_URL}/api/rad/ping", timeout=3) as r:
            return {"arkani": r.status == 200}
    except Exception:
        return {"arkani": False}


@app.post("/arkani/redactar_reporte")
def arkani_redactar_reporte(datos: dict, sesion: dict = Depends(requiere_medico)):
    """
    El medico pide a Arkani un BORRADOR de reporte a partir de SUS hallazgos.
    NEXUS-RAD reenvia al cerebro por el servidor (sin exponer Arkani al
    navegador). El borrador vuelve al formulario: el medico lo revisa, lo
    corrige y es quien lo firma y libera. Arkani nunca guarda ni libera.
    """
    import json as _json, urllib.request
    cuerpo = {k: str(datos.get(k, ""))[:6000] for k in
              ("modalidad", "descripcion_estudio", "tecnica", "hallazgos", "conclusion")}
    req = urllib.request.Request(f"{ARKANI_URL}/api/rad/redactar_reporte",
                                 data=_json.dumps(cuerpo).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return _json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Arkani no respondio: {e}")


# ── AUTENTICACION ─────────────────────────────────────────────

@app.post("/auth/login_medico", response_model=schemas.LoginResponse)
def login_medico(datos: schemas.LoginMedicoRequest, db: Session = Depends(get_db)):
    if datos.rol not in ROLES_LOGIN_PROFESIONAL:
        raise HTTPException(status_code=400, detail="Rol invalido para este login")

    existente = db.query(models.Usuario).filter(models.Usuario.cedula == datos.cedula).first()
    if existente:
        if existente.nombre.strip().lower() != datos.nombre.strip().lower():
            raise HTTPException(
                status_code=403,
                detail="Esta cedula ya esta registrada con otro nombre. Verifica tus datos."
            )
        usuario = existente
        mensaje = "Sesion iniciada"
    else:
        usuario = models.Usuario(nombre=datos.nombre, rol=datos.rol, cedula=datos.cedula,
                                  especialidad=datos.especialidad)
        db.add(usuario)
        db.commit()
        db.refresh(usuario)
        mensaje = ("Cedula registrada por primera vez -- sesion iniciada. "
                   "Recuerda: esto NO verifica la cedula ante la SEP, solo la registra.")

    token = crear_sesion(rol=usuario.rol, nombre=usuario.nombre,
                          cedula=usuario.cedula, especialidad=usuario.especialidad)
    return schemas.LoginResponse(token=token, rol=usuario.rol, nombre=usuario.nombre,
                                  usuario_id=usuario.id,
                                  verificado_manualmente=usuario.verificado_manualmente,
                                  mensaje=mensaje)


@app.post("/auth/login_paciente", response_model=schemas.LoginResponse)
def login_paciente(datos: schemas.LoginPacienteRequest, db: Session = Depends(get_db)):
    paciente = db.query(models.Paciente).filter(
        models.Paciente.numero_expediente == datos.numero_expediente
    ).first()
    if not paciente:
        raise HTTPException(status_code=404, detail="Numero de expediente no encontrado")

    token = crear_sesion(rol="paciente", nombre=paciente.nombre, paciente_id=paciente.id)
    return schemas.LoginResponse(
        token=token, rol="paciente", nombre=paciente.nombre,
        paciente_id=paciente.id, mensaje="Sesion iniciada"
    )


# ── RUTAS DE PACIENTES Y EXPEDIENTE ──────────────────────────

@app.post("/pacientes/", response_model=schemas.PacienteResponse,
          status_code=status.HTTP_201_CREATED)
def crear_paciente(paciente: schemas.PacienteCreate, db: Session = Depends(get_db),
                    sesion: dict = Depends(requiere_medico)):
    total = db.query(models.Paciente).count()
    num_exp = f"EXP-{str(total + 1).zfill(5)}"
    datos = paciente.dict()
    datos["nombre"] = datos["nombre"].upper()
    db_paciente = models.Paciente(numero_expediente=num_exp, **datos)
    db.add(db_paciente)
    db.commit()
    db.refresh(db_paciente)
    return db_paciente


@app.get("/pacientes/", response_model=List[schemas.PacienteResponse])
def listar_pacientes(db: Session = Depends(get_db), sesion: dict = Depends(requiere_lectura_clinica)):
    return db.query(models.Paciente).all()


@app.get("/pacientes/{paciente_id}", response_model=schemas.PacienteResponse)
def obtener_expediente(paciente_id: int, db: Session = Depends(get_db),
                        sesion: dict = Depends(sesion_actual)):
    # Un paciente solo puede ver su propio expediente, nunca el de otro
    if sesion["rol"] == "paciente" and sesion.get("paciente_id") != paciente_id:
        raise HTTPException(status_code=403, detail="No puedes ver el expediente de otro paciente")
    paciente = db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first()
    if not paciente:
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    return paciente


@app.delete("/pacientes/{paciente_id}")
def borrar_expediente(paciente_id: int, confirmar: bool = False, db: Session = Depends(get_db),
                       sesion: dict = Depends(requiere_medico)):
    """
    Borra un expediente completo (paciente + antecedentes + consultas + estudios).
    Requiere ?confirmar=true en la URL para evitar borrados accidentales
    desde un doble clic o un link mal dado.
    """
    paciente = db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first()
    if not paciente:
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    if not confirmar:
        raise HTTPException(status_code=400,
                             detail="Confirmacion requerida: agrega ?confirmar=true")

    db.query(models.Antecedente).filter(models.Antecedente.paciente_id == paciente_id).delete()
    db.query(models.ConsultaPSOAP).filter(models.ConsultaPSOAP.paciente_id == paciente_id).delete()
    db.query(models.EstudioPACS).filter(models.EstudioPACS.paciente_id == paciente_id).delete()
    db.delete(paciente)
    db.commit()
    return {"status": "OK", "mensaje": f"Expediente {paciente.numero_expediente} eliminado"}


@app.post("/pacientes/{paciente_id}/consultas/", response_model=schemas.ConsultaResponse)
def agregar_consulta(paciente_id: int, consulta: schemas.ConsultaCreate,
                      db: Session = Depends(get_db),
                      sesion: dict = Depends(requiere_medico)):
    if not db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first():
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    db_consulta = models.ConsultaPSOAP(
        **consulta.dict(), paciente_id=paciente_id,
        nombre_medico=sesion["nombre"], cedula_medico=sesion.get("cedula"),
        especialidad_medico=sesion.get("especialidad"),
    )
    db.add(db_consulta)
    db.commit()
    db.refresh(db_consulta)
    return db_consulta


@app.put("/pacientes/{paciente_id}/apnp", response_model=schemas.APNPResponse)
def actualizar_apnp(paciente_id: int, datos: schemas.APNPCreate,
                     db: Session = Depends(get_db), sesion: dict = Depends(requiere_medico)):
    if not db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first():
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    apnp = db.query(models.AntecedenteNoPatologico).filter(
        models.AntecedenteNoPatologico.paciente_id == paciente_id).first()
    if apnp:
        for k, v in datos.dict().items():
            setattr(apnp, k, v)
    else:
        apnp = models.AntecedenteNoPatologico(**datos.dict(), paciente_id=paciente_id)
        db.add(apnp)
    db.commit()
    db.refresh(apnp)
    return apnp


@app.put("/pacientes/{paciente_id}/ago", response_model=schemas.AGOResponse)
def actualizar_ago(paciente_id: int, datos: schemas.AGOCreate,
                    db: Session = Depends(get_db), sesion: dict = Depends(requiere_medico)):
    if not db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first():
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    ago = db.query(models.AntecedenteGO).filter(
        models.AntecedenteGO.paciente_id == paciente_id).first()
    if ago:
        for k, v in datos.dict().items():
            setattr(ago, k, v)
    else:
        ago = models.AntecedenteGO(**datos.dict(), paciente_id=paciente_id)
        db.add(ago)
    db.commit()
    db.refresh(ago)
    return ago


@app.get("/pacientes/{paciente_id}/consultas/{consulta_id}/receta")
def obtener_receta_pdf(paciente_id: int, consulta_id: int, db: Session = Depends(get_db),
                        sesion: dict = Depends(sesion_actual)):
    if sesion["rol"] == "paciente" and sesion.get("paciente_id") != paciente_id:
        raise HTTPException(status_code=403, detail="No puedes ver la receta de otro paciente")
    paciente = db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first()
    if not paciente:
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    consulta = db.query(models.ConsultaPSOAP).filter(
        models.ConsultaPSOAP.id == consulta_id,
        models.ConsultaPSOAP.paciente_id == paciente_id
    ).first()
    if not consulta:
        raise HTTPException(status_code=404, detail="Consulta no encontrada")

    nombre_archivo = f"receta_{paciente.numero_expediente}_{consulta_id}.pdf"
    ruta_pdf = os.path.join(RECETAS_DIR, nombre_archivo)
    generar_receta_pdf(ruta_pdf, paciente, consulta)

    return FileResponse(ruta_pdf, media_type="application/pdf", filename=nombre_archivo)


# ── CIE-10 (buscador para autocompletado) ────────────────────

@app.get("/cie10/buscar")
def cie10_buscar(q: str = "", sesion: dict = Depends(sesion_actual)):
    return {
        "resultados": cie10.buscar(q),
        "catalogo_completo_cargado": cie10.es_catalogo_completo_cargado(),
    }


# ── REPORTE RADIOLOGICO ───────────────────────────────────────

def _reporte_a_dict(reporte: "models.ReporteRadiologico") -> dict:
    return {
        "id": reporte.id, "estudio_id": reporte.estudio_id,
        "tecnica": reporte.tecnica, "hallazgos": reporte.hallazgos,
        "conclusion": reporte.conclusion, "estado": reporte.estado,
        "nombre_medico": reporte.nombre_medico, "cedula_medico": reporte.cedula_medico,
        "especialidad_medico": reporte.especialidad_medico,
        "fecha_creacion": reporte.fecha_creacion.isoformat() if reporte.fecha_creacion else None,
        "fecha_liberacion": reporte.fecha_liberacion.isoformat() if reporte.fecha_liberacion else None,
    }


@app.get("/pacs/estudios/{estudio_id}/reporte")
def obtener_reporte_radiologico(estudio_id: int, db: Session = Depends(get_db),
                                 sesion: dict = Depends(sesion_actual)):
    estudio = _validar_acceso_estudio(estudio_id, db, sesion)
    reporte = db.query(models.ReporteRadiologico).filter(
        models.ReporteRadiologico.estudio_id == estudio_id).first()
    if not reporte:
        return {"id": None, "estudio_id": estudio_id, "tecnica": "", "hallazgos": "",
                "conclusion": "", "estado": "borrador", "nombre_medico": None,
                "cedula_medico": None, "especialidad_medico": None,
                "fecha_creacion": None, "fecha_liberacion": None}
    return _reporte_a_dict(reporte)


@app.post("/pacs/estudios/{estudio_id}/reporte")
def guardar_reporte_radiologico(estudio_id: int, datos: schemas.ReporteRadiologicoCreate,
                                 db: Session = Depends(get_db),
                                 sesion: dict = Depends(requiere_medico)):
    estudio = db.query(models.EstudioPACS).filter(models.EstudioPACS.id == estudio_id).first()
    if not estudio:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")

    reporte = db.query(models.ReporteRadiologico).filter(
        models.ReporteRadiologico.estudio_id == estudio_id).first()
    if not reporte:
        reporte = models.ReporteRadiologico(estudio_id=estudio_id)
        db.add(reporte)

    reporte.tecnica = datos.tecnica
    reporte.hallazgos = datos.hallazgos
    reporte.conclusion = datos.conclusion
    reporte.nombre_medico = sesion["nombre"]
    reporte.cedula_medico = sesion.get("cedula")
    reporte.especialidad_medico = sesion.get("especialidad")
    if datos.liberar:
        reporte.estado = "liberado"
        reporte.fecha_liberacion = datetime.utcnow()
        estudio.estado = "completado"
    db.commit()
    db.refresh(reporte)
    return _reporte_a_dict(reporte)


@app.get("/pacs/estudios/{estudio_id}/reporte/pdf")
def obtener_reporte_radiologico_pdf(estudio_id: int, db: Session = Depends(get_db),
                                     sesion: dict = Depends(sesion_actual)):
    estudio = _validar_acceso_estudio(estudio_id, db, sesion)
    reporte = db.query(models.ReporteRadiologico).filter(
        models.ReporteRadiologico.estudio_id == estudio_id).first()
    if not reporte:
        raise HTTPException(status_code=404, detail="Este estudio todavia no tiene reporte guardado")
    paciente = db.query(models.Paciente).filter(models.Paciente.id == estudio.paciente_id).first()

    nombre_archivo = f"reporte_{estudio.accession_number}.pdf"
    ruta_pdf = os.path.join(REPORTES_DIR, nombre_archivo)
    generar_reporte_radiologico_pdf(ruta_pdf, paciente, estudio, reporte)
    return FileResponse(ruta_pdf, media_type="application/pdf", filename=nombre_archivo)


# ── ELECTROCARDIOGRAMA ────────────────────────────────────────

def _ecg_a_dict(ecg: "models.Electrocardiograma") -> dict:
    return {
        "id": ecg.id, "paciente_id": ecg.paciente_id, "interpretacion": ecg.interpretacion,
        "estado": ecg.estado, "nombre_medico": ecg.nombre_medico,
        "cedula_medico": ecg.cedula_medico, "especialidad_medico": ecg.especialidad_medico,
        "fecha_creacion": ecg.fecha_creacion.isoformat() if ecg.fecha_creacion else None,
        "fecha_liberacion": ecg.fecha_liberacion.isoformat() if ecg.fecha_liberacion else None,
        "tiene_imagen": bool(ecg.ruta_imagen),
    }


@app.post("/pacientes/{paciente_id}/ecg")
async def subir_ecg(paciente_id: int, imagen: UploadFile = File(...),
                     db: Session = Depends(get_db), sesion: dict = Depends(requiere_medico)):
    paciente = db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first()
    if not paciente:
        raise HTTPException(status_code=404, detail="Paciente no encontrado")

    ecg = models.Electrocardiograma(
        paciente_id=paciente_id, estado="borrador",
        nombre_medico=sesion["nombre"], cedula_medico=sesion.get("cedula"),
        especialidad_medico=sesion.get("especialidad"),
    )
    db.add(ecg)
    db.commit()
    db.refresh(ecg)

    extension = os.path.splitext(imagen.filename or "")[1] or ".jpg"
    ruta_imagen = os.path.join(ECG_IMAGENES_DIR, f"ecg_{ecg.id}{extension}")
    with open(ruta_imagen, "wb") as f:
        shutil.copyfileobj(imagen.file, f)
    ecg.ruta_imagen = ruta_imagen
    db.commit()
    db.refresh(ecg)
    return _ecg_a_dict(ecg)


@app.get("/pacientes/{paciente_id}/ecg")
def listar_ecg_paciente(paciente_id: int, db: Session = Depends(get_db),
                         sesion: dict = Depends(sesion_actual)):
    if sesion["rol"] == "paciente" and sesion.get("paciente_id") != paciente_id:
        raise HTTPException(status_code=403, detail="No puedes ver los ECG de otro paciente")
    ecgs = db.query(models.Electrocardiograma).filter(
        models.Electrocardiograma.paciente_id == paciente_id).order_by(
        models.Electrocardiograma.fecha_creacion.desc()).all()
    return [_ecg_a_dict(e) for e in ecgs]


def _obtener_ecg_y_validar(ecg_id: int, db: Session, sesion: dict) -> "models.Electrocardiograma":
    ecg = db.query(models.Electrocardiograma).filter(models.Electrocardiograma.id == ecg_id).first()
    if not ecg:
        raise HTTPException(status_code=404, detail="ECG no encontrado")
    if sesion["rol"] == "paciente" and sesion.get("paciente_id") != ecg.paciente_id:
        raise HTTPException(status_code=403, detail="No puedes ver el ECG de otro paciente")
    return ecg


@app.get("/ecg/{ecg_id}")
def obtener_ecg(ecg_id: int, db: Session = Depends(get_db), sesion: dict = Depends(sesion_actual)):
    return _ecg_a_dict(_obtener_ecg_y_validar(ecg_id, db, sesion))


@app.get("/ecg/{ecg_id}/imagen")
def obtener_ecg_imagen(ecg_id: int, db: Session = Depends(get_db),
                        sesion: dict = Depends(sesion_actual)):
    ecg = _obtener_ecg_y_validar(ecg_id, db, sesion)
    if not ecg.ruta_imagen or not os.path.exists(ecg.ruta_imagen):
        raise HTTPException(status_code=404, detail="Este ECG no tiene imagen guardada")
    return FileResponse(ecg.ruta_imagen)


@app.post("/ecg/{ecg_id}/interpretacion")
def guardar_interpretacion_ecg(ecg_id: int, datos: schemas.ECGInterpretacion,
                                db: Session = Depends(get_db),
                                sesion: dict = Depends(requiere_medico)):
    ecg = db.query(models.Electrocardiograma).filter(models.Electrocardiograma.id == ecg_id).first()
    if not ecg:
        raise HTTPException(status_code=404, detail="ECG no encontrado")
    ecg.interpretacion = datos.interpretacion
    ecg.nombre_medico = sesion["nombre"]
    ecg.cedula_medico = sesion.get("cedula")
    ecg.especialidad_medico = sesion.get("especialidad")
    if datos.liberar:
        ecg.estado = "liberado"
        ecg.fecha_liberacion = datetime.utcnow()
    db.commit()
    db.refresh(ecg)
    return _ecg_a_dict(ecg)


@app.get("/ecg/{ecg_id}/pdf")
def obtener_ecg_pdf(ecg_id: int, db: Session = Depends(get_db),
                     sesion: dict = Depends(sesion_actual)):
    ecg = _obtener_ecg_y_validar(ecg_id, db, sesion)
    paciente = db.query(models.Paciente).filter(models.Paciente.id == ecg.paciente_id).first()
    nombre_archivo = f"ecg_{ecg.id}.pdf"
    ruta_pdf = os.path.join(ECG_DIR, nombre_archivo)
    generar_ecg_pdf(ruta_pdf, paciente, ecg)
    return FileResponse(ruta_pdf, media_type="application/pdf", filename=nombre_archivo)


# ── EPIDEMIOLOGIA (resumen agregado por CIE-10) ──────────────

@app.get("/epidemiologia/resumen")
def resumen_epidemiologico(desde: str = None, hasta: str = None,
                            db: Session = Depends(get_db),
                            sesion: dict = Depends(requiere_epidemiologia)):
    """
    Cuenta consultas por codigo CIE-10 en un rango de fechas -- la base
    para armar reportes tipo SUIVE/SIS. No reproduce el formato oficial
    exacto (columnas/semana epidemiologica) porque no tenemos la
    plantilla en blanco todavia; esto da el conteo agregado que
    alimentaria ese formato.
    """
    query = db.query(models.ConsultaPSOAP).filter(
        models.ConsultaPSOAP.diagnostico_cie10_codigo.isnot(None),
        models.ConsultaPSOAP.diagnostico_cie10_codigo != "")
    if desde:
        query = query.filter(models.ConsultaPSOAP.fecha >= desde)
    if hasta:
        query = query.filter(models.ConsultaPSOAP.fecha <= hasta)

    conteo = {}
    for consulta in query.all():
        codigo = consulta.diagnostico_cie10_codigo.strip().upper()
        if codigo not in conteo:
            conteo[codigo] = {
                "codigo": codigo,
                "descripcion": consulta.diagnostico_cie10_descripcion or "",
                "casos": 0,
            }
        conteo[codigo]["casos"] += 1

    filas = sorted(conteo.values(), key=lambda r: r["casos"], reverse=True)
    return {"desde": desde, "hasta": hasta, "total_consultas_con_diagnostico": sum(r["casos"] for r in filas),
            "filas": filas}
def agregar_antecedente(paciente_id: int, antecedente: schemas.AntecedenteCreate,
                         db: Session = Depends(get_db),
                         sesion: dict = Depends(requiere_medico)):
    if not db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first():
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    db_antecedente = models.Antecedente(**antecedente.dict(), paciente_id=paciente_id)
    db.add(db_antecedente)
    db.commit()
    db.refresh(db_antecedente)
    return db_antecedente


@app.get("/usuarios/medicos")
def listar_medicos(db: Session = Depends(get_db), sesion: dict = Depends(requiere_medico)):
    medicos = db.query(models.Usuario).filter(
        models.Usuario.rol.in_(["medico", "medico_radiologo"])).all()
    return [{"id": m.id, "nombre": m.nombre, "rol": m.rol, "especialidad": m.especialidad}
            for m in medicos]



@app.post("/pacientes/{paciente_id}/pacs/estudios/", response_model=schemas.EstudioPACSResponse)
def registrar_estudio_pacs(paciente_id: int, estudio: schemas.EstudioPACSCreate,
                            db: Session = Depends(get_db),
                            sesion: dict = Depends(requiere_medico)):
    if not db.query(models.Paciente).filter(models.Paciente.id == paciente_id).first():
        raise HTTPException(status_code=404, detail="Paciente no encontrado")
    if not estudio.accession_number.strip():
        raise HTTPException(status_code=400, detail="El Accession Number no puede quedar vacio")
    existente = db.query(models.EstudioPACS).filter(
        models.EstudioPACS.accession_number == estudio.accession_number).first()
    if existente:
        raise HTTPException(status_code=409,
                             detail=f"Ya existe un estudio con Accession Number '{estudio.accession_number}'")
    db_estudio = models.EstudioPACS(**estudio.dict(), paciente_id=paciente_id)
    db.add(db_estudio)
    db.commit()
    db.refresh(db_estudio)
    return db_estudio


@app.get("/pacs/worklist/", response_model=List[schemas.EstudioPACSResponse])
def obtener_worklist_pacs(db: Session = Depends(get_db), sesion: dict = Depends(requiere_lectura_clinica)):
    return db.query(models.EstudioPACS).order_by(models.EstudioPACS.fecha_estudio.desc()).all()


@app.patch("/pacs/estudios/{estudio_id}/asignar", response_model=schemas.EstudioPACSResponse)
def asignar_estudio(estudio_id: int, datos: schemas.AsignarEstudioRequest,
                     db: Session = Depends(get_db), sesion: dict = Depends(requiere_medico)):
    estudio = db.query(models.EstudioPACS).filter(models.EstudioPACS.id == estudio_id).first()
    if not estudio:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    if datos.medico_asignado_id is not None:
        estudio.medico_asignado_id = datos.medico_asignado_id
    if datos.prioridad is not None:
        if datos.prioridad not in ("urgente", "rutina"):
            raise HTTPException(status_code=400, detail="prioridad debe ser 'urgente' o 'rutina'")
        estudio.prioridad = datos.prioridad
    db.commit()
    db.refresh(estudio)
    return estudio


@app.patch("/pacs/estudios/{estudio_id}/estado")
def actualizar_estado_estudio(estudio_id: int, estado: str, db: Session = Depends(get_db),
                               sesion: dict = Depends(requiere_medico)):
    estudio = db.query(models.EstudioPACS).filter(models.EstudioPACS.id == estudio_id).first()
    if not estudio:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    estudio.estado = estado
    db.commit()
    return {"message": "Estado actualizado correctamente", "estado": estado}


@app.delete("/pacs/estudios/{estudio_id}")
def borrar_estudio(estudio_id: int, confirmar: bool = False, db: Session = Depends(get_db),
                    sesion: dict = Depends(requiere_medico)):
    """Borra el registro del estudio y su .nxf en disco (si existe)."""
    estudio = db.query(models.EstudioPACS).filter(models.EstudioPACS.id == estudio_id).first()
    if not estudio:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    if not confirmar:
        raise HTTPException(status_code=400, detail="Confirmacion requerida: agrega ?confirmar=true")

    if estudio.ruta_archivo_nxf and os.path.exists(estudio.ruta_archivo_nxf):
        os.remove(estudio.ruta_archivo_nxf)
    carpeta_temp = os.path.join(NEXUS_RAD_DIR, "visor_temp", estudio.accession_number)
    if os.path.isdir(carpeta_temp):
        shutil.rmtree(carpeta_temp, ignore_errors=True)

    db.delete(estudio)
    db.commit()
    return {"status": "OK", "mensaje": f"Estudio {estudio.accession_number} eliminado"}


# ── SUBIDA DE DICOM Y EMPAQUETADO .nxf ───────────────────────

EXTENSIONES_DICOM_PERMITIDAS = {".dcm", ".dicom", ""}  # DICOM a veces no trae extension


@app.post("/pacs/estudios/{estudio_id}/upload_dicom")
async def subir_dicom(estudio_id: int, archivos: List[UploadFile] = File(...),
                       db: Session = Depends(get_db),
                       sesion: dict = Depends(sesion_actual)):
    """
    Recibe UNO O VARIOS archivos DICOM (un estudio real trae un archivo
    por corte/imagen -- puede ser cientos), los guarda temporalmente,
    los empaqueta TODOS JUNTOS en un solo .nxf via NexusPackager
    (SHA256 + compresion), y actualiza el EstudioPACS con la ruta final.

    Tanto medicos/radiologos como el propio paciente pueden subir el
    estudio (ej. si un gabinete se lo entrega al paciente en lugar de
    mandarlo directo a la clinica). Un paciente solo puede subir a un
    estudio que sea suyo.
    """
    if sesion["rol"] == "paciente":
        estudio_check = db.query(models.EstudioPACS).filter(
            models.EstudioPACS.id == estudio_id
        ).first()
        if not estudio_check or estudio_check.paciente_id != sesion.get("paciente_id"):
            raise HTTPException(status_code=403, detail="No puedes subir un estudio que no es tuyo")

    if not PACKAGER_DISPONIBLE:
        raise HTTPException(
            status_code=503,
            detail="NexusPackager no disponible — verifica nexus_fractal_packager.py en NEXUS-LANG"
        )

    estudio = db.query(models.EstudioPACS).filter(models.EstudioPACS.id == estudio_id).first()
    if not estudio:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")

    for archivo in archivos:
        ext = os.path.splitext(archivo.filename)[1].lower()
        if ext not in EXTENSIONES_DICOM_PERMITIDAS:
            raise HTTPException(status_code=400,
                                 detail=f"Extension no reconocida como DICOM: {archivo.filename}")

    # 1. Guardar todos los archivos crudos en una subcarpeta propia del estudio
    carpeta_raw = os.path.join(DICOM_RAW_DIR, estudio.accession_number)
    os.makedirs(carpeta_raw, exist_ok=True)
    rutas_raw = []
    for archivo in archivos:
        nombre_seguro = archivo.filename.replace(" ", "_")
        ruta_raw = os.path.join(carpeta_raw, nombre_seguro)
        os.makedirs(os.path.dirname(ruta_raw), exist_ok=True)
        with open(ruta_raw, "wb") as f:
            shutil.copyfileobj(archivo.file, f)
        rutas_raw.append((ruta_raw, archivo.filename))

    # 2. Empaquetar TODOS los archivos juntos en un solo .nxf
    try:
        pack = NexusPackager()
        for ruta_raw, nombre_original in rutas_raw:
            ok = pack.agregar_archivo(ruta_raw, nombre_interno=nombre_original)
            if not ok:
                raise HTTPException(status_code=500,
                                     detail=f"Fallo al empaquetar: {nombre_original}")

        ruta_nxf = os.path.join(DICOM_NXF_DIR, f"{estudio.accession_number}.nxf")
        pack.crear_nxf(ruta_nxf)

        # Hash del paquete .nxf completo (integridad de todo el estudio junto)
        with open(ruta_nxf, "rb") as f:
            hash_sha256 = hashlib.sha256(f.read()).hexdigest()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error empaquetando DICOM: {e}")
    finally:
        # Limpiar los crudos -- ya viven dentro del .nxf
        for ruta_raw, _ in rutas_raw:
            if os.path.exists(ruta_raw):
                os.remove(ruta_raw)
        if os.path.isdir(carpeta_raw):
            shutil.rmtree(carpeta_raw, ignore_errors=True)

    # 3. Actualizar el estudio en la base de datos
    estudio.ruta_archivo_nxf = ruta_nxf
    estudio.hash_sha256 = hash_sha256
    estudio.estado = "pendiente"  # listo para interpretacion
    db.commit()
    db.refresh(estudio)

    return {
        "status": "OK",
        "estudio_id": estudio_id,
        "archivos_empaquetados": len(archivos),
        "ruta_nxf": ruta_nxf,
        "hash_sha256": hash_sha256,
    }


# ── Interfaz web ──────────────────────────────────────────────

# ── VISOR DICOM (Fase 3) ──────────────────────────────────────

def _obtener_estudio_y_validar(estudio_id: int, db: Session, sesion: dict) -> models.EstudioPACS:
    estudio = db.query(models.EstudioPACS).filter(models.EstudioPACS.id == estudio_id).first()
    if not estudio:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    if sesion["rol"] == "paciente" and estudio.paciente_id != sesion.get("paciente_id"):
        raise HTTPException(status_code=403, detail="No puedes ver un estudio que no es tuyo")
    if not estudio.ruta_archivo_nxf or not os.path.exists(estudio.ruta_archivo_nxf):
        raise HTTPException(status_code=404, detail="Este estudio todavia no tiene un archivo DICOM cargado")
    return estudio


def _validar_acceso_estudio(estudio_id: int, db: Session, sesion: dict) -> models.EstudioPACS:
    """Igual que _obtener_estudio_y_validar pero SIN exigir que ya tenga
    un archivo DICOM cargado -- el reporte de texto del radiologo no
    depende de que el DICOM siga disponible en el servidor (a diferencia
    del visor, que si lo necesita para renderizar las imagenes)."""
    estudio = db.query(models.EstudioPACS).filter(models.EstudioPACS.id == estudio_id).first()
    if not estudio:
        raise HTTPException(status_code=404, detail="Estudio no encontrado")
    if sesion["rol"] == "paciente" and estudio.paciente_id != sesion.get("paciente_id"):
        raise HTTPException(status_code=403, detail="No puedes ver un estudio que no es tuyo")
    return estudio


def _rutas_axiales(estudio: models.EstudioPACS, rutas: list) -> list:
    """Rutas de la serie axial ya filtrada (sin mezclar con coronal/
    sagital/scout de otras series del mismo estudio) -- usada por la
    vista axial 'plana' y todas las mediciones."""
    try:
        return dicom_viewer.obtener_rutas_axiales_ordenadas(rutas, estudio.accession_number)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error seleccionando la serie axial: {e}")


@app.get("/pacs/estudios/{estudio_id}/visor/info")
def visor_info(estudio_id: int, db: Session = Depends(get_db),
                sesion: dict = Depends(sesion_actual)):
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        rutas_axiales = dicom_viewer.obtener_rutas_axiales_ordenadas(rutas, estudio.accession_number)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error seleccionando la serie axial: {e}")
    metadata = dicom_viewer.leer_metadata_estudio(rutas_axiales)
    metadata["accession_number"] = estudio.accession_number
    metadata["modalidad_registrada"] = estudio.modalidad
    metadata["descripcion_registrada"] = estudio.descripcion_estudio
    return metadata


@app.get("/pacs/estudios/{estudio_id}/visor/planos_info")
def visor_planos_info(estudio_id: int, db: Session = Depends(get_db),
                       sesion: dict = Depends(sesion_actual)):
    """Numero de cortes disponibles en cada plano (axial/coronal/sagital)
    tras construir el volumen 3D real a partir de los cortes axiales originales."""
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        return dicom_viewer.info_planos(rutas, estudio.accession_number)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error construyendo el volumen 3D: {e}")


@app.get("/pacs/estudios/{estudio_id}/visor/plano/{plano}/corte/{indice}")
def visor_plano_corte(estudio_id: int, plano: str, indice: int,
                       wc: float = None, ww: float = None,
                       db: Session = Depends(get_db),
                       sesion: dict = Depends(sesion_actual)):
    """Reconstruccion MPR real (axial/coronal/sagital) por reslicing
    geometrico del volumen 3D -- matematica pura, sin IA."""
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        png_bytes = dicom_viewer.renderizar_plano(rutas, estudio.accession_number, plano, indice, wc, ww)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error renderizando plano: {e}")
    return Response(content=png_bytes, media_type="image/png")


@app.get("/pacs/estudios/{estudio_id}/visor/corte/{indice}")
def visor_corte(estudio_id: int, indice: int,
                 wc: float = None, ww: float = None,
                 db: Session = Depends(get_db),
                 sesion: dict = Depends(sesion_actual)):
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    rutas_axiales = _rutas_axiales(estudio, rutas)
    if indice < 0 or indice >= len(rutas_axiales):
        raise HTTPException(status_code=404, detail=f"Corte {indice} no existe (hay {len(rutas_axiales)})")
    try:
        png_bytes = dicom_viewer.renderizar_corte(rutas_axiales[indice], window_center=wc, window_width=ww)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error renderizando corte: {e}")
    return Response(content=png_bytes, media_type="image/png")


@app.get("/pacs/estudios/{estudio_id}/visor/series")
def visor_series(estudio_id: int, db: Session = Depends(get_db),
                  sesion: dict = Depends(sesion_actual)):
    """Todas las series reales del estudio (Sag T1, Cor PD FS, etc.) --
    no solo axial/coronal/sagital reconstruidos."""
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        series = dicom_viewer.listar_series_estudio(rutas)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listando series: {e}")
    # No se exponen las rutas de archivo reales al cliente, solo lo necesario.
    return [{"serie_uid": s["serie_uid"], "descripcion": s["descripcion"], "cantidad": s["cantidad"]}
            for s in series]


@app.get("/pacs/estudios/{estudio_id}/visor/serie/{serie_uid}/miniatura")
def visor_serie_miniatura(estudio_id: int, serie_uid: str,
                           db: Session = Depends(get_db),
                           sesion: dict = Depends(sesion_actual)):
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        rutas_serie = dicom_viewer.obtener_serie_por_uid(rutas, serie_uid)
        png_bytes = dicom_viewer.generar_miniatura_serie(rutas_serie)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generando miniatura: {e}")
    return Response(content=png_bytes, media_type="image/png")


@app.get("/pacs/estudios/{estudio_id}/visor/serie/{serie_uid}/corte/{indice}")
def visor_serie_corte(estudio_id: int, serie_uid: str, indice: int,
                       wc: float = None, ww: float = None,
                       db: Session = Depends(get_db),
                       sesion: dict = Depends(sesion_actual)):
    """Imagen nativa (sin reconstruir) de una serie real -- el modo
    'navegador de secuencias' propiamente dicho."""
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        rutas_serie = dicom_viewer.obtener_serie_por_uid(rutas, serie_uid)
        if indice < 0 or indice >= len(rutas_serie):
            raise HTTPException(status_code=404, detail=f"Corte {indice} no existe (hay {len(rutas_serie)})")
        png_bytes = dicom_viewer.renderizar_corte(rutas_serie[indice], window_center=wc, window_width=ww)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error renderizando corte: {e}")
    return Response(content=png_bytes, media_type="image/png")


@app.get("/pacs/estudios/{estudio_id}/visor/miniatura/{plano}")
def visor_miniatura(estudio_id: int, plano: str,
                     db: Session = Depends(get_db),
                     sesion: dict = Depends(sesion_actual)):
    """Miniatura pequena para el panel de vistas izquierdo (Axial/Coronal/
    Sagital/3D), igual que las tarjetas de miniatura de Medcloud."""
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        png_bytes = dicom_viewer.generar_miniatura_plano(rutas, estudio.accession_number, plano)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generando miniatura: {e}")
    return Response(content=png_bytes, media_type="image/png")


@app.get("/pacs/estudios/{estudio_id}/visor/mip")
def visor_mip(estudio_id: int, eje: str = "axial", wc: float = None, ww: float = None,
              db: Session = Depends(get_db),
              sesion: dict = Depends(sesion_actual)):
    """Proyeccion de Maxima Intensidad (MIP) real sobre todo el volumen --
    lo que alimenta el boton '3D' del panel de vistas."""
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        png_bytes = dicom_viewer.renderizar_mip(rutas, estudio.accession_number, eje, wc, ww)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generando MIP: {e}")
    return Response(content=png_bytes, media_type="image/png")


@app.get("/pacs/estudios/{estudio_id}/visor/corte/{indice}/medir_region")
def visor_medir_region(estudio_id: int, indice: int, forma: str,
                        x0: float, y0: float, x1: float, y1: float,
                        plano: str = "axial",
                        db: Session = Depends(get_db),
                        sesion: dict = Depends(sesion_actual)):
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        if plano == "axial":
            rutas_axiales = _rutas_axiales(estudio, rutas)
            if indice < 0 or indice >= len(rutas_axiales):
                raise HTTPException(status_code=404, detail="Corte no existe")
            return dicom_viewer.medir_region(rutas_axiales[indice], forma, x0, y0, x1, y1)
        return dicom_viewer.medir_region_plano(rutas, estudio.accession_number, plano, indice, forma, x0, y0, x1, y1)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error midiendo: {e}")


@app.get("/pacs/estudios/{estudio_id}/visor/corte/{indice}/medir_distancia")
def visor_medir_distancia(estudio_id: int, indice: int,
                           x0: float, y0: float, x1: float, y1: float,
                           plano: str = "axial",
                           db: Session = Depends(get_db),
                           sesion: dict = Depends(sesion_actual)):
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        if plano == "axial":
            rutas_axiales = _rutas_axiales(estudio, rutas)
            if indice < 0 or indice >= len(rutas_axiales):
                raise HTTPException(status_code=404, detail="Corte no existe")
            return dicom_viewer.medir_distancia(rutas_axiales[indice], x0, y0, x1, y1)
        return dicom_viewer.medir_distancia_plano(rutas, estudio.accession_number, plano, indice, x0, y0, x1, y1)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error midiendo: {e}")


@app.get("/pacs/estudios/{estudio_id}/visor/corte/{indice}/medir_punto")
def visor_medir_punto(estudio_id: int, indice: int, x: float, y: float,
                       plano: str = "axial",
                       db: Session = Depends(get_db),
                       sesion: dict = Depends(sesion_actual)):
    estudio = _obtener_estudio_y_validar(estudio_id, db, sesion)
    rutas = dicom_viewer.extraer_estudio(estudio.ruta_archivo_nxf, estudio.accession_number)
    try:
        if plano == "axial":
            rutas_axiales = _rutas_axiales(estudio, rutas)
            if indice < 0 or indice >= len(rutas_axiales):
                raise HTTPException(status_code=404, detail="Corte no existe")
            return dicom_viewer.medir_punto(rutas_axiales[indice], x, y)
        return dicom_viewer.medir_punto_plano(rutas, estudio.accession_number, plano, indice, x, y)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error midiendo: {e}")


@app.get("/pacs/estudios/{estudio_id}/visor/corte/{indice}/medir_cobb")
def visor_medir_cobb(estudio_id: int, indice: int,
                      x0: float, y0: float, x1: float, y1: float,
                      x2: float, y2: float, x3: float, y3: float,
                      db: Session = Depends(get_db),
                      sesion: dict = Depends(sesion_actual)):
    # Angulo de Cobb es geometria pura (angulo entre 2 lineas definidas
    # por los puntos que ya mando el navegador) -- no necesita leer ningun
    # archivo ni volumen, asi que funciona igual en axial/coronal/sagital
    # sin cambios.
    _obtener_estudio_y_validar(estudio_id, db, sesion)  # solo valida permisos/acceso
    try:
        return dicom_viewer.medir_angulo_cobb(None, x0, y0, x1, y1, x2, y2, x3, y3)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error midiendo: {e}")


@app.get("/")
def index():
    ruta_html = os.path.join(os.path.dirname(__file__), "templates", "login.html")
    return FileResponse(ruta_html)


@app.get("/expediente.html")
def pagina_expediente():
    ruta_html = os.path.join(os.path.dirname(__file__), "templates", "expediente.html")
    return FileResponse(ruta_html)


@app.get("/visor.html")
def pagina_visor():
    ruta_html = os.path.join(os.path.dirname(__file__), "templates", "visor.html")
    return FileResponse(ruta_html)


@app.get("/estudios.html")
def pagina_estudios():
    ruta_html = os.path.join(os.path.dirname(__file__), "templates", "estudios.html")
    return FileResponse(ruta_html)


@app.get("/reporte.html")
def pagina_reporte():
    ruta_html = os.path.join(os.path.dirname(__file__), "templates", "reporte.html")
    return FileResponse(ruta_html)


@app.get("/ecg.html")
def pagina_ecg():
    ruta_html = os.path.join(os.path.dirname(__file__), "templates", "ecg.html")
    return FileResponse(ruta_html)


@app.get("/epidemiologia.html")
def pagina_epidemiologia():
    ruta_html = os.path.join(os.path.dirname(__file__), "templates", "epidemiologia.html")
    return FileResponse(ruta_html)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8090)
