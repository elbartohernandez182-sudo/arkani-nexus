from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime


# ── Autenticacion ─────────────────────────────────────────────

class LoginMedicoRequest(BaseModel):
    nombre: str
    cedula: str
    rol: str  # 'medico' | 'medico_radiologo'
    especialidad: Optional[str] = None


class LoginPacienteRequest(BaseModel):
    numero_expediente: str


class LoginResponse(BaseModel):
    token: str
    rol: str
    nombre: str
    usuario_id: Optional[int] = None
    paciente_id: Optional[int] = None
    verificado_manualmente: bool = False
    mensaje: str


# ── Antecedentes patologicos / heredofamiliares (texto libre) ──

class AntecedenteBase(BaseModel):
    tipo: str
    clave: Optional[str] = None
    descripcion: str


class AntecedenteCreate(AntecedenteBase):
    pass


class AntecedenteResponse(AntecedenteBase):
    id: int

    class Config:
        from_attributes = True


# ── APNP: Antecedentes Personales No Patologicos ─────────────

class APNPCreate(BaseModel):
    tipo_vivienda: Optional[str] = None
    servicios_basicos: Optional[str] = None
    hacinamiento: Optional[str] = None
    convivencia_animales: Optional[str] = None
    habitos_higiene: Optional[str] = None
    alimentacion: Optional[str] = None
    actividad_fisica: Optional[str] = None
    esquema_vacunacion: Optional[str] = None
    grupo_sanguineo: Optional[str] = None
    factor_rh: Optional[str] = None
    tabaquismo: Optional[str] = None
    alcoholismo: Optional[str] = None
    otras_sustancias: Optional[str] = None


class APNPResponse(APNPCreate):
    id: int

    class Config:
        from_attributes = True


# ── AGO: Antecedentes Gineco-Obstetricos ─────────────────────

class AGOCreate(BaseModel):
    menarca_edad: Optional[int] = None
    ciclo_frecuencia: Optional[str] = None
    ciclo_duracion: Optional[str] = None
    ciclo_cantidad: Optional[str] = None
    fum: Optional[str] = None
    ivsa_edad: Optional[int] = None
    num_companeros_sexuales: Optional[int] = None
    gestas: Optional[int] = None
    partos: Optional[int] = None
    abortos: Optional[int] = None
    cesareas: Optional[int] = None
    metodo_planificacion: Optional[str] = None
    fecha_ultimo_papanicolaou: Optional[str] = None
    resultado_papanicolaou: Optional[str] = None
    fecha_ultima_mastografia: Optional[str] = None
    resultado_mastografia: Optional[str] = None


class AGOResponse(AGOCreate):
    id: int

    class Config:
        from_attributes = True


# ── Consulta: Padecimiento Actual, IPAS, Exploracion, Diagnosticos, Plan ──

class ConsultaCreate(BaseModel):
    padecimiento_actual: Optional[str] = None
    ipas: Optional[str] = None

    peso_kg: Optional[float] = None
    talla_cm: Optional[float] = None
    imc: Optional[float] = None
    temperatura: Optional[float] = None
    presion_arterial: Optional[str] = None
    frecuencia_cardiaca: Optional[int] = None
    frecuencia_respiratoria: Optional[int] = None
    spo2: Optional[int] = None
    perimetro_abdominal: Optional[float] = None

    habitus_exterior: Optional[str] = None
    exploracion_cabeza_cuello: Optional[str] = None
    exploracion_torax: Optional[str] = None
    exploracion_abdomen: Optional[str] = None
    exploracion_extremidades: Optional[str] = None
    exploracion_columna_pelvis: Optional[str] = None
    exploracion_neurologico: Optional[str] = None

    resultados_laboratorio: Optional[str] = None

    diagnostico_sindromatico: Optional[str] = None
    diagnostico_presuntivo: Optional[str] = None
    diagnosticos_diferenciales: Optional[str] = None
    diagnostico_cie10_codigo: Optional[str] = None
    diagnostico_cie10_descripcion: Optional[str] = None

    subjetivo: Optional[str] = None
    objetivo: Optional[str] = None
    analisis: Optional[str] = None
    plan: Optional[str] = None
    estudio_rad: Optional[str] = None
    hallazgos_rad: Optional[str] = None
    conclusion_rad: Optional[str] = None


class ConsultaResponse(ConsultaCreate):
    id: int
    fecha: datetime
    nombre_medico: Optional[str] = None
    cedula_medico: Optional[str] = None
    especialidad_medico: Optional[str] = None

    class Config:
        from_attributes = True


# ── PACS Worklist ─────────────────────────────────────────────

class EstudioPACSCreate(BaseModel):
    accession_number: str = Field(..., min_length=1, description="No puede quedar vacio")
    modalidad: str
    descripcion_estudio: str
    prioridad: str = "rutina"  # 'urgente' (2h) | 'rutina' (24h)


class AsignarEstudioRequest(BaseModel):
    medico_asignado_id: Optional[int] = None
    prioridad: Optional[str] = None


class EstudioPACSResponse(BaseModel):
    id: int
    accession_number: str
    paciente_id: int
    paciente_nombre: Optional[str] = None
    paciente_numero_expediente: Optional[str] = None
    modalidad: str
    descripcion_estudio: str
    prioridad: str
    estado: str
    fecha_estudio: datetime
    ruta_archivo_nxf: Optional[str] = None
    hash_sha256: Optional[str] = None
    medico_asignado_id: Optional[int] = None
    medico_asignado_nombre: Optional[str] = None

    class Config:
        from_attributes = True


# ── Pacientes (Ficha de Identificacion) ──────────────────────

class PacienteCreate(BaseModel):
    nombre: str
    fecha_nacimiento: Optional[str] = None
    sexo: Optional[str] = None
    genero: Optional[str] = None
    estado_civil: Optional[str] = None
    ocupacion: Optional[str] = None
    escolaridad: Optional[str] = None
    lugar_origen: Optional[str] = None
    lugar_residencia: Optional[str] = None
    domicilio: Optional[str] = None
    telefono: Optional[str] = None
    contacto_emergencia_nombre: Optional[str] = None
    contacto_emergencia_parentesco: Optional[str] = None
    contacto_emergencia_telefono: Optional[str] = None
    religion: Optional[str] = None
    alergias: Optional[str] = None
    preferencia_almacenamiento: Optional[str] = "servidor"


class PacienteResponse(PacienteCreate):
    id: int
    numero_expediente: str
    fecha_registro: datetime
    antecedentes: List[AntecedenteResponse] = []
    consultas: List[ConsultaResponse] = []
    estudios_pacs: List[EstudioPACSResponse] = []
    apnp: Optional[APNPResponse] = None
    ago: Optional[AGOResponse] = None

    class Config:
        from_attributes = True


# ── Reporte radiologico ───────────────────────────────────────

class ReporteRadiologicoCreate(BaseModel):
    tecnica: Optional[str] = None
    hallazgos: Optional[str] = None
    conclusion: Optional[str] = None
    liberar: bool = False


# ── Electrocardiograma ────────────────────────────────────────

class ECGInterpretacion(BaseModel):
    interpretacion: str
    liberar: bool = False
