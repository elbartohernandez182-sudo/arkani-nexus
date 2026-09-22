"""
auth.py — NEXUS-RAD
Autenticacion ligera por token de sesion (en memoria).

LIMITACIONES HONESTAS (leer antes de usar con pacientes reales):
- Las sesiones viven en memoria: se pierden si reinicias el servidor.
- No hay contrasenas ni HTTPS -- suficiente para un solo servidor local
  que tu controlas, NO suficiente si esto llega a exponerse a internet.
- La "cedula profesional" es un filtro de conocimiento del dato, no una
  verificacion real contra una base de datos oficial (SEP/RENAPO).
"""
import secrets
from datetime import datetime, timedelta
from fastapi import Header, HTTPException
from typing import Optional

SESSION_TTL_HORAS = 12
SESIONES = {}  # token -> {"rol":..., "nombre":..., "paciente_id": opcional, "expira": datetime}

ROLES_MEDICOS = {"medico", "medico_radiologo"}
# Epidemiologia inicia sesion por el mismo flujo (nombre + cedula) pero
# NUNCA cuenta como "medico" -- no puede crear consultas, reportes ni
# liberar nada clinico, solo ver los reportes agregados por CIE-10.
ROLES_LOGIN_PROFESIONAL = ROLES_MEDICOS | {"epidemiologia"}


def crear_sesion(rol: str, nombre: str, paciente_id: Optional[int] = None,
                  cedula: Optional[str] = None, especialidad: Optional[str] = None) -> str:
    token = secrets.token_hex(24)
    SESIONES[token] = {
        "rol": rol,
        "nombre": nombre,
        "paciente_id": paciente_id,
        "cedula": cedula,
        "especialidad": especialidad,
        "expira": datetime.utcnow() + timedelta(hours=SESSION_TTL_HORAS),
    }
    return token


def _obtener_sesion(token: str) -> dict:
    sesion = SESIONES.get(token)
    if not sesion:
        raise HTTPException(status_code=401, detail="Sesion invalida, inicia sesion de nuevo")
    if sesion["expira"] < datetime.utcnow():
        del SESIONES[token]
        raise HTTPException(status_code=401, detail="Sesion expirada, inicia sesion de nuevo")
    return sesion


def sesion_actual(authorization: Optional[str] = Header(None)) -> dict:
    """Dependency: cualquier sesion valida (medico o paciente)."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Falta iniciar sesion")
    token = authorization.split(" ", 1)[1]
    return _obtener_sesion(token)


def requiere_medico(authorization: Optional[str] = Header(None)) -> dict:
    """Dependency: solo medico o medico_radiologo pueden pasar."""
    sesion = sesion_actual(authorization)
    if sesion["rol"] not in ROLES_MEDICOS:
        raise HTTPException(status_code=403,
                             detail="Esta accion requiere sesion de medico o medico radiologo")
    return sesion


def requiere_epidemiologia(authorization: Optional[str] = Header(None)) -> dict:
    """Dependency: epidemiologia o cualquier medico pueden ver los
    reportes agregados (un radiologo tambien puede necesitar consultarlos)."""
    sesion = sesion_actual(authorization)
    if sesion["rol"] not in ROLES_LOGIN_PROFESIONAL:
        raise HTTPException(status_code=403, detail="Esta accion requiere sesion profesional")
    return sesion
