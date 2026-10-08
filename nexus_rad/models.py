"""
models.py — NEXUS-RAD
Historia clinica completa: Usuario (roles), Paciente (ficha de
identificacion), AntecedenteNoPatologico (APNP), AntecedenteGO
(gineco-obstetricos), Antecedente (patologicos/heredofamiliares en
texto libre), ConsultaPSOAP (padecimiento actual, IPAS, exploracion
fisica, diagnosticos, plan), EstudioPACS.

NOTA DE SEGURIDAD:
La cedula profesional se registra la primera vez que un medico/
radiologo entra; login posterior debe coincidir nombre+cedula.
NO se verifica contra una base de datos oficial (SEP/RENAPO) --
ver Usuario.verificado_manualmente para el paso intermedio honesto.
"""
import datetime
from sqlalchemy import Column, Integer, String, Float, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from database import Base


class Usuario(Base):
    """
    rol: 'paciente' | 'medico' | 'medico_radiologo'.
    verificado_manualmente: bandera para que el administrador del
    sistema confirme a mano que reviso la cedula en el portal oficial
    de la SEP -- sustituto honesto de una verificacion automatica que
    no existe de forma confiable y gratuita.
    preferencia_almacenamiento: 'local' | 'servidor' -- ver notas de
    la conversacion, pendiente de definir que controla exactamente.
    """
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    rol = Column(String, nullable=False, default="medico")
    cedula = Column(String, unique=True, nullable=True, index=True)
    especialidad = Column(String, nullable=True)
    verificado_manualmente = Column(Boolean, default=False)
    preferencia_almacenamiento = Column(String, default="servidor")
    activo = Column(Boolean, default=True)
    fecha_registro = Column(DateTime, default=datetime.datetime.utcnow)


class Paciente(Base):
    """Ficha de Identificacion (seccion 1 de la historia clinica)."""
    __tablename__ = "pacientes"
    id = Column(Integer, primary_key=True, index=True)
    unidad_id = Column(Integer, ForeignKey("unidades_medicas.id"), index=True, nullable=True)
    numero_expediente = Column(String, unique=True, index=True)  # Ej: EXP-00001
    nombre = Column(String, nullable=False)
    fecha_nacimiento = Column(String, nullable=True)
    sexo = Column(String, nullable=True)          # biologico, para uso clinico
    genero = Column(String, nullable=True)
    estado_civil = Column(String, nullable=True)
    ocupacion = Column(String, nullable=True)
    escolaridad = Column(String, nullable=True)
    lugar_origen = Column(String, nullable=True)
    lugar_residencia = Column(String, nullable=True)
    domicilio = Column(String, nullable=True)
    telefono = Column(String, nullable=True)
    contacto_emergencia_nombre = Column(String, nullable=True)
    contacto_emergencia_parentesco = Column(String, nullable=True)
    contacto_emergencia_telefono = Column(String, nullable=True)
    religion = Column(String, nullable=True)  # relevante para decisiones bioeticas (ej. transfusiones)
    alergias = Column(Text, nullable=True)    # campo critico, visible de inmediato en la ficha
    preferencia_almacenamiento = Column(String, default="servidor")  # 'local' | 'servidor'
    fecha_registro = Column(DateTime, default=datetime.datetime.utcnow)

    consultas = relationship("ConsultaPSOAP", back_populates="paciente")
    antecedentes = relationship("Antecedente", back_populates="paciente")
    estudios_pacs = relationship("EstudioPACS", back_populates="paciente")
    apnp = relationship("AntecedenteNoPatologico", back_populates="paciente",
                         uselist=False)
    ago = relationship("AntecedenteGO", back_populates="paciente", uselist=False)


class AntecedenteNoPatologico(Base):
    """APNP (seccion 3): vivienda, habitos, alimentacion, vacunacion, toxicomanias."""
    __tablename__ = "antecedentes_no_patologicos"
    id = Column(Integer, primary_key=True, index=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), unique=True)

    tipo_vivienda = Column(String, nullable=True)
    servicios_basicos = Column(String, nullable=True)
    hacinamiento = Column(String, nullable=True)
    convivencia_animales = Column(String, nullable=True)
    habitos_higiene = Column(Text, nullable=True)
    alimentacion = Column(Text, nullable=True)
    actividad_fisica = Column(String, nullable=True)
    esquema_vacunacion = Column(String, nullable=True)
    grupo_sanguineo = Column(String, nullable=True)
    factor_rh = Column(String, nullable=True)
    tabaquismo = Column(String, nullable=True)      # ej. indice tabaquico, paquetes/ano
    alcoholismo = Column(String, nullable=True)
    otras_sustancias = Column(Text, nullable=True)

    paciente = relationship("Paciente", back_populates="apnp")


class AntecedenteGO(Base):
    """AGO (seccion 5): aplica en pacientes femeninas."""
    __tablename__ = "antecedentes_go"
    id = Column(Integer, primary_key=True, index=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), unique=True)

    menarca_edad = Column(Integer, nullable=True)
    ciclo_frecuencia = Column(String, nullable=True)
    ciclo_duracion = Column(String, nullable=True)
    ciclo_cantidad = Column(String, nullable=True)
    fum = Column(String, nullable=True)  # Fecha de Ultima Menstruacion
    ivsa_edad = Column(Integer, nullable=True)
    num_companeros_sexuales = Column(Integer, nullable=True)
    gestas = Column(Integer, nullable=True)
    partos = Column(Integer, nullable=True)
    abortos = Column(Integer, nullable=True)
    cesareas = Column(Integer, nullable=True)
    metodo_planificacion = Column(String, nullable=True)
    fecha_ultimo_papanicolaou = Column(String, nullable=True)
    resultado_papanicolaou = Column(String, nullable=True)
    fecha_ultima_mastografia = Column(String, nullable=True)
    resultado_mastografia = Column(String, nullable=True)

    paciente = relationship("Paciente", back_populates="ago")


class Antecedente(Base):
    """APP y AHF en texto libre (secciones 2 y 4): tipo 'Patologico' o 'Heredofamiliar'."""
    __tablename__ = "antecedentes"
    id = Column(Integer, primary_key=True, index=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"))
    tipo = Column(String)  # Patologico, Heredofamiliar
    clave = Column(String, nullable=True)  # ej. "Diabetes", "Traumatismo"
    descripcion = Column(Text, nullable=False)

    paciente = relationship("Paciente", back_populates="antecedentes")


class ConsultaPSOAP(Base):
    """
    Una consulta completa: Padecimiento Actual (6), IPAS (7),
    Exploracion Fisica (8), Resultados de estudios (9),
    Diagnosticos (10), y Plan PSOAP (11). Firma del medico (12)
    se captura automaticamente de la sesion activa al guardar.
    """
    __tablename__ = "consultas_psoap"
    id = Column(Integer, primary_key=True, index=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"))
    fecha = Column(DateTime, default=datetime.datetime.utcnow)

    # 6. Padecimiento Actual (con mnemotecnia ALICIA en texto libre)
    padecimiento_actual = Column(Text, nullable=True)

    # 7. Interrogatorio por Aparatos y Sistemas
    ipas = Column(Text, nullable=True)

    # 8A. Signos vitales y somatometria
    peso_kg = Column(Float, nullable=True)
    talla_cm = Column(Float, nullable=True)
    imc = Column(Float, nullable=True)
    temperatura = Column(Float, nullable=True)
    presion_arterial = Column(String, nullable=True)  # Ej: 120/80
    frecuencia_cardiaca = Column(Integer, nullable=True)
    frecuencia_respiratoria = Column(Integer, nullable=True)
    spo2 = Column(Integer, nullable=True)
    perimetro_abdominal = Column(Float, nullable=True)

    # 8B/8C. Habitus exterior y exploracion segmentaria
    habitus_exterior = Column(Text, nullable=True)
    exploracion_cabeza_cuello = Column(Text, nullable=True)
    exploracion_torax = Column(Text, nullable=True)
    exploracion_abdomen = Column(Text, nullable=True)
    exploracion_extremidades = Column(Text, nullable=True)
    exploracion_columna_pelvis = Column(Text, nullable=True)
    exploracion_neurologico = Column(Text, nullable=True)

    # 9. Resultados de laboratorio (los de gabinete/imagen viven en EstudioPACS)
    resultados_laboratorio = Column(Text, nullable=True)

    # 10. Diagnosticos
    diagnostico_sindromatico = Column(String, nullable=True)
    diagnostico_presuntivo = Column(String, nullable=True)
    # CIE-10 estructurado (codigo + descripcion tecleados a mano -- sin catalogo
    # completo cargado todavia, no hay autocompletado contra la lista oficial)
    diagnostico_cie10_codigo = Column(String, nullable=True)
    diagnostico_cie10_descripcion = Column(String, nullable=True)
    diagnosticos_diferenciales = Column(Text, nullable=True)

    # 11. Notas PSOAP (plan de manejo y tratamiento)
    subjetivo = Column(Text, nullable=True)
    objetivo = Column(Text, nullable=True)
    analisis = Column(Text, nullable=True)
    plan = Column(Text, nullable=True)

    # Radiologia (si la consulta incluye interpretacion de estudio)
    estudio_rad = Column(String, nullable=True)
    hallazgos_rad = Column(Text, nullable=True)
    conclusion_rad = Column(Text, nullable=True)

    # 12. Firma y datos del medico (capturado de la sesion al crear la consulta)
    nombre_medico = Column(String, nullable=True)
    cedula_medico = Column(String, nullable=True)
    especialidad_medico = Column(String, nullable=True)

    paciente = relationship("Paciente", back_populates="consultas")


class ReporteRadiologico(Base):
    """
    Reporte del radiologo para un estudio PACS especifico -- lo que antes
    faltaba: el expediente ya registraba el estudio, pero no habia donde
    guardar la interpretacion final ni generar el PDF.
    """
    __tablename__ = "reportes_radiologicos"
    id = Column(Integer, primary_key=True, index=True)
    estudio_id = Column(Integer, ForeignKey("estudios_pacs.id"), unique=True, index=True)

    tecnica = Column(Text, nullable=True)
    hallazgos = Column(Text, nullable=True)
    conclusion = Column(Text, nullable=True)
    estado = Column(String, default="borrador")  # 'borrador' | 'liberado'

    medico_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    nombre_medico = Column(String, nullable=True)
    cedula_medico = Column(String, nullable=True)
    especialidad_medico = Column(String, nullable=True)

    fecha_creacion = Column(DateTime, default=datetime.datetime.utcnow)
    fecha_liberacion = Column(DateTime, nullable=True)

    estudio = relationship("EstudioPACS")


class Electrocardiograma(Base):
    """Imagen de un ECG + interpretacion del medico, con el mismo patron
    que el reporte radiologico (imagen subida + texto + PDF firmado)."""
    __tablename__ = "electrocardiogramas"
    id = Column(Integer, primary_key=True, index=True)
    paciente_id = Column(Integer, ForeignKey("pacientes.id"), index=True)

    ruta_imagen = Column(String, nullable=True)
    interpretacion = Column(Text, nullable=True)
    estado = Column(String, default="borrador")  # 'borrador' | 'liberado'

    medico_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    nombre_medico = Column(String, nullable=True)
    cedula_medico = Column(String, nullable=True)
    especialidad_medico = Column(String, nullable=True)

    fecha_creacion = Column(DateTime, default=datetime.datetime.utcnow)
    fecha_liberacion = Column(DateTime, nullable=True)

    paciente = relationship("Paciente")


class EstudioPACS(Base):
    __tablename__ = "estudios_pacs"
    id = Column(Integer, primary_key=True, index=True)
    unidad_id = Column(Integer, ForeignKey("unidades_medicas.id"), index=True, nullable=True)
    accession_number = Column(String, unique=True, index=True)  # ID unico PACS
    paciente_id = Column(Integer, ForeignKey("pacientes.id"))
    modalidad = Column(String, nullable=False)  # DX, CT, MR, US, etc.
    descripcion_estudio = Column(String, nullable=False)
    estado = Column(String, default="pendiente")  # pendiente, en_interpretacion, completado
    fecha_estudio = Column(DateTime, default=datetime.datetime.utcnow)

    # Prioridad / reloj de interpretacion (2h urgente, 24h rutina)
    prioridad = Column(String, default="rutina")  # 'urgente' | 'rutina'
    medico_asignado_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)

    # Archivo original subido (temporal, se borra tras empaquetar)
    ruta_archivo_original = Column(String, nullable=True)
    # Archivo .nxf final (comprimido via nexus_fractal_packager, SHA256 verificado)
    ruta_archivo_nxf = Column(String, nullable=True)
    hash_sha256 = Column(String, nullable=True)

    paciente = relationship("Paciente", back_populates="estudios_pacs")
    medico_asignado = relationship("Usuario")

    @property
    def medico_asignado_nombre(self):
        return self.medico_asignado.nombre if self.medico_asignado else None

    @property
    def paciente_nombre(self):
        return self.paciente.nombre if self.paciente else None

    @property
    def paciente_numero_expediente(self):
        return self.paciente.numero_expediente if self.paciente else None




# ── UNIDADES MÉDICAS (v2) ─────────────────────────────────────────────────
class UnidadMedica(Base):
    """Hospital, clínica, consultorio o gabinete. Todo dato clínico pertenece a una unidad."""
    __tablename__ = "unidades_medicas"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    tipo = Column(String, default="consultorio")
    clues = Column(String, nullable=True)
    razon_social = Column(String, nullable=True)
    rfc = Column(String, nullable=True)
    direccion = Column(String, nullable=True)
    municipio = Column(String, nullable=True)
    estado = Column(String, nullable=True)
    codigo_postal = Column(String, nullable=True)
    telefono = Column(String, nullable=True)
    correo = Column(String, nullable=True)
    responsable_sanitario = Column(String, nullable=True)
    cedula_responsable = Column(String, nullable=True)
    logo_ruta = Column(String, nullable=True)
    color_primario = Column(String, default="#0b5ed7")
    color_secundario = Column(String, default="#00b3a4")
    encabezado_reporte = Column(Text, nullable=True)
    pie_reporte = Column(Text, nullable=True)
    activa = Column(Boolean, default=True)
    fecha_alta = Column(String, nullable=True)


class UsuarioUnidad(Base):
    """Rol de cada usuario en cada unidad: admin_unidad, radiologo, medico_referente, tecnico, recepcion."""
    __tablename__ = "usuario_unidad"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    unidad_id = Column(Integer, ForeignKey("unidades_medicas.id"), nullable=False)
    rol = Column(String, default="radiologo")
    activo = Column(Boolean, default=True)
