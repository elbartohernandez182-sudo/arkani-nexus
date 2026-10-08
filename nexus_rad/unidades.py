"""
NEXUS-RAD · unidades.py — Unidades médicas (v2)
================================================
- Unidad ACTIVA por sesión: el usuario elige con qué unidad trabaja.
- FILTRO AUTOMÁTICO: con una unidad activa, TODAS las consultas a pacientes y estudios
  (de cualquier pantalla existente) solo devuelven datos de esa unidad. Se hace en el servidor,
  en un solo lugar, sin tocar cada endpoint.
- Lo nuevo que se crea (pacientes, estudios) queda en la unidad activa.
- Buscador unificado y administración de la unidad (datos, logo, colores, personal).
"""
import os
import shutil
from contextvars import ContextVar
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Header, Request
from sqlalchemy import event, or_
from sqlalchemy.orm import Session, with_loader_criteria

from database import get_db
from models import Paciente, EstudioPACS, Usuario, UnidadMedica, UsuarioUnidad
import auth

UNIDAD_ACTUAL: ContextVar[Optional[int]] = ContextVar("unidad_actual", default=None)
LOGOS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "logos")
os.makedirs(LOGOS_DIR, exist_ok=True)
router = APIRouter(prefix="/api/unidades", tags=["unidades"])


# ── Filtro automático por unidad ────────────────────────────────────────────
@event.listens_for(Session, "do_orm_execute")
def _filtrar_por_unidad(estado):
    u = UNIDAD_ACTUAL.get()
    if u is None or not estado.is_select or estado.execution_options.get("sin_filtro_unidad"):
        return
    estado.statement = estado.statement.options(
        with_loader_criteria(Paciente, lambda c: c.unidad_id == u, include_aliases=True),
        with_loader_criteria(EstudioPACS, lambda c: c.unidad_id == u, include_aliases=True))


@event.listens_for(Session, "before_flush")
def _asignar_unidad(sesion, contexto, instancias):
    u = UNIDAD_ACTUAL.get() or 1
    for obj in sesion.new:
        if isinstance(obj, (Paciente, EstudioPACS)) and getattr(obj, "unidad_id", None) is None:
            obj.unidad_id = u


async def middleware_unidad(request: Request, call_next):
    """Lee la sesión (Bearer) y fija la unidad activa para esta petición."""
    tok = None
    a = request.headers.get("authorization", "")
    if a.startswith("Bearer "):
        tok = a.split(" ", 1)[1]
    sesion = auth.SESIONES.get(tok) if tok else None
    if sesion is not None and sesion.get("rol") != "paciente" and not sesion.get("unidad_id"):
        _unidad_por_defecto(sesion)          # separación estricta: nunca trabajar "sin unidad"
    marca = UNIDAD_ACTUAL.set(sesion.get("unidad_id") if sesion else None)
    try:
        return await call_next(request)
    finally:
        UNIDAD_ACTUAL.reset(marca)


def _unidad_por_defecto(sesion: dict):
    from database import SessionLocal
    db = SessionLocal()
    try:
        u = _usuario(sesion, db)
        r = (db.query(UsuarioUnidad).filter_by(usuario_id=u.id, activo=True).order_by(UsuarioUnidad.unidad_id).first()
             if u else None)
        sesion["unidad_id"] = r.unidad_id if r else -1        # -1 = sin unidad asignada → no ve pacientes
    finally:
        db.close()


# ── Ayudantes ───────────────────────────────────────────────────────────────
def _token(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Falta iniciar sesion")
    return authorization.split(" ", 1)[1]


def _usuario(sesion: dict, db: Session) -> Optional[Usuario]:
    if sesion.get("cedula"):
        return db.query(Usuario).filter(Usuario.cedula == sesion["cedula"]).first()
    return db.query(Usuario).filter(Usuario.nombre == sesion.get("nombre")).first()


def _rol_en(db, usuario_id, unidad_id):
    r = db.query(UsuarioUnidad).filter_by(usuario_id=usuario_id, unidad_id=unidad_id, activo=True).first()
    return r.rol if r else None


def _admin(sesion, db, unidad_id):
    u = _usuario(sesion, db)
    if not u or _rol_en(db, u.id, unidad_id) != "admin_unidad":
        raise HTTPException(403, "Solo el administrador de la unidad puede hacer esto")
    return u


def _dict(un: UnidadMedica):
    return {c.name: getattr(un, c.name) for c in un.__table__.columns}


# ── Rutas ───────────────────────────────────────────────────────────────────
@router.get("/mias")
def mis_unidades(sesion: dict = Depends(auth.sesion_actual), db: Session = Depends(get_db)):
    u = _usuario(sesion, db)
    if not u:
        return {"unidades": [], "activa": sesion.get("unidad_id")}
    filas = (db.query(UnidadMedica, UsuarioUnidad.rol).join(UsuarioUnidad, UsuarioUnidad.unidad_id == UnidadMedica.id)
             .filter(UsuarioUnidad.usuario_id == u.id, UsuarioUnidad.activo == True, UnidadMedica.activa == True).all())
    return {"activa": sesion.get("unidad_id"),
            "unidades": [{"id": un.id, "nombre": un.nombre, "tipo": un.tipo, "rol": rol,
                          "logo": un.logo_ruta, "color": un.color_primario} for un, rol in filas]}


@router.post("/activa")
def elegir_activa(datos: dict, authorization: Optional[str] = Header(None), db: Session = Depends(get_db)):
    tok = _token(authorization)
    sesion = auth._obtener_sesion(tok)
    uid = int(datos.get("unidad_id", 0))
    u = _usuario(sesion, db)
    if not u or not _rol_en(db, u.id, uid):
        raise HTTPException(403, "No perteneces a esa unidad")
    auth.SESIONES[tok]["unidad_id"] = uid
    return {"ok": True, "activa": uid}


@router.get("/{unidad_id}")
def ver_unidad(unidad_id: int, sesion: dict = Depends(auth.sesion_actual), db: Session = Depends(get_db)):
    u = _usuario(sesion, db)
    if not u or not _rol_en(db, u.id, unidad_id):
        raise HTTPException(404, "Unidad no encontrada")
    return _dict(db.get(UnidadMedica, unidad_id))


EDITABLES = {"nombre", "tipo", "clues", "razon_social", "rfc", "direccion", "municipio", "estado", "codigo_postal",
             "telefono", "correo", "responsable_sanitario", "cedula_responsable", "color_primario",
             "color_secundario", "encabezado_reporte", "pie_reporte"}


@router.put("/{unidad_id}")
def editar_unidad(unidad_id: int, datos: dict, sesion: dict = Depends(auth.sesion_actual), db: Session = Depends(get_db)):
    _admin(sesion, db, unidad_id)
    un = db.get(UnidadMedica, unidad_id)
    for k, v in datos.items():
        if k in EDITABLES:
            setattr(un, k, v)
    db.commit()
    return {"ok": True, "unidad": _dict(un)}


@router.post("/nueva")
def nueva_unidad(datos: dict, sesion: dict = Depends(auth.sesion_actual), db: Session = Depends(get_db)):
    """Solo un administrador de alguna unidad (el Alpha de NEXUS-RAD) crea unidades nuevas."""
    u = _usuario(sesion, db)
    if not u or not db.query(UsuarioUnidad).filter_by(usuario_id=u.id, rol="admin_unidad", activo=True).first():
        raise HTTPException(403, "Solo un administrador puede crear unidades")
    if not (datos.get("nombre") or "").strip():
        raise HTTPException(400, "Falta el nombre")
    un = UnidadMedica(nombre=datos["nombre"].strip(), tipo=datos.get("tipo", "consultorio"),
                      clues=datos.get("clues"), fecha_alta=datetime.now().isoformat(timespec="seconds"))
    db.add(un); db.flush()
    db.add(UsuarioUnidad(usuario_id=u.id, unidad_id=un.id, rol="admin_unidad"))
    db.commit()
    return {"ok": True, "id": un.id}


@router.post("/{unidad_id}/logo")
async def subir_logo(unidad_id: int, archivo: UploadFile = File(...), sesion: dict = Depends(auth.sesion_actual),
                     db: Session = Depends(get_db)):
    _admin(sesion, db, unidad_id)
    ext = os.path.splitext(archivo.filename or "")[1].lower()
    if ext not in (".png", ".jpg", ".jpeg"):
        raise HTTPException(400, "El logo debe ser PNG o JPG")
    destino = os.path.join(LOGOS_DIR, f"unidad_{unidad_id}{ext}")
    with open(destino, "wb") as f:
        shutil.copyfileobj(archivo.file, f)
    un = db.get(UnidadMedica, unidad_id); un.logo_ruta = destino; db.commit()
    return {"ok": True, "logo": f"/static/logos/unidad_{unidad_id}{ext}"}


@router.get("/{unidad_id}/personal")
def personal(unidad_id: int, sesion: dict = Depends(auth.sesion_actual), db: Session = Depends(get_db)):
    _admin(sesion, db, unidad_id)
    filas = (db.query(Usuario, UsuarioUnidad.rol, UsuarioUnidad.activo)
             .join(UsuarioUnidad, UsuarioUnidad.usuario_id == Usuario.id).filter(UsuarioUnidad.unidad_id == unidad_id).all())
    return {"personal": [{"id": u.id, "nombre": u.nombre, "cedula": u.cedula, "rol": r, "activo": a} for u, r, a in filas]}


@router.post("/{unidad_id}/personal")
def asignar_personal(unidad_id: int, datos: dict, sesion: dict = Depends(auth.sesion_actual), db: Session = Depends(get_db)):
    """Agrega (o cambia de rol) a un usuario ya registrado, buscándolo por cédula."""
    _admin(sesion, db, unidad_id)
    usr = db.query(Usuario).filter(Usuario.cedula == (datos.get("cedula") or "").strip()).first()
    if not usr:
        raise HTTPException(404, "No hay usuario con esa cédula (debe registrarse primero)")
    rol = datos.get("rol", "radiologo")
    if rol not in {"admin_unidad", "radiologo", "medico_referente", "tecnico", "recepcion"}:
        raise HTTPException(400, "Rol inválido")
    r = db.query(UsuarioUnidad).filter_by(usuario_id=usr.id, unidad_id=unidad_id).first()
    if r:
        r.rol, r.activo = rol, bool(datos.get("activo", True))
    else:
        db.add(UsuarioUnidad(usuario_id=usr.id, unidad_id=unidad_id, rol=rol))
    db.commit()
    return {"ok": True}


# ── Buscador unificado (siempre dentro de la unidad activa) ─────────────────
buscador = APIRouter(prefix="/api", tags=["buscador"])


@buscador.get("/buscar")
def buscar(q: str, pagina: int = 1, sesion: dict = Depends(auth.sesion_actual), db: Session = Depends(get_db)):
    if not sesion.get("unidad_id"):
        raise HTTPException(400, "Elige primero tu unidad activa")
    q = f"%{q.strip()}%"
    tam, salto = 20, (max(1, pagina) - 1) * 20
    pacientes = (db.query(Paciente).filter(or_(Paciente.nombre.ilike(q), Paciente.numero_expediente.ilike(q)))
                 .order_by(Paciente.nombre).offset(salto).limit(tam).all())
    estudios = (db.query(EstudioPACS).filter(or_(EstudioPACS.accession_number.ilike(q),
                                                 EstudioPACS.descripcion_estudio.ilike(q),
                                                 EstudioPACS.modalidad.ilike(q)))
                .order_by(EstudioPACS.fecha_estudio.desc()).offset(salto).limit(tam).all())
    return {"pacientes": [{"id": p.id, "expediente": p.numero_expediente, "nombre": p.nombre} for p in pacientes],
            "estudios": [{"id": e.id, "accession": e.accession_number, "modalidad": e.modalidad,
                          "descripcion": e.descripcion_estudio, "estado": e.estado,
                          "fecha": e.fecha_estudio.isoformat() if e.fecha_estudio else None} for e in estudios],
            "pagina": pagina}
