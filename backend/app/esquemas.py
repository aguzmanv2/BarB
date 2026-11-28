from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


def _limpiar(v: str | None) -> str | None:
    if v is None:
        return None
    v = v.strip()
    return v or None


# Autenticación
class ClienteOut(BaseModel):
    id_cliente: UUID
    telefono: str | None = None
    correo: str | None = None
    nombres: str | None = None
    apellidos: str | None = None
    foto_url: str | None = None


class EmpleadoOut(BaseModel):
    id_empleado: UUID
    nombres: str
    apellidos: str
    correo: str | None = None
    rol: str                      # "BARBERO" | "JEFE"


class SesionOut(BaseModel):
    token: str
    rol: Literal["cliente", "barbero", "jefe"]
    cliente: ClienteOut | None = None
    empleado: EmpleadoOut | None = None


class PerfilEditar(BaseModel):
    nombres: str | None = Field(default=None, max_length=80)
    apellidos: str | None = Field(default=None, max_length=80)
    telefono: str | None = Field(default=None, max_length=30)

    _l = field_validator("nombres", "apellidos", "telefono")(_limpiar)


# Catálogo
class ServicioOut(BaseModel):
    id_servicio: UUID
    nombre: str
    descripcion: str | None
    duracion_minutos: int
    precio: Decimal                  # promedio del rango (lo que cuentan los reportes)
    precio_min: Decimal              # el precio al público es referencial: de precio_min a precio_max
    precio_max: Decimal
    incluye_cabello: bool
    incluye_barba: bool
    personalizado: bool
    combo: bool = False
    incluye: list[str] = []          # nombres de los servicios que agrupa un combo
    incluye_ids: list[UUID] = []     # ids de esos servicios (para no mezclar un combo con sus partes)
    ahorro: Decimal | None = None    # cuánto se ahorra frente a pedir sus servicios sueltos


class EstiloOut(BaseModel):
    id_estilo: UUID
    nombre: str
    zona: str
    imagen_url: str | None = None   # ruta de la foto (requiere sesión), None si aún no tiene


class BarberoOut(BaseModel):
    id_empleado: UUID
    nombres: str
    apellidos: str
    iniciales: str
    dias_libres: list[date] = []     # días en que este barbero no atiende (descanso, vacaciones)


class BarberiaOut(BaseModel):
    nombre: str
    zona_horaria: str
    hoy: date                      # fecha de hoy en la zona horaria de la barbería
    paso_grilla_minutos: int
    dias_reserva_max: int


class CatalogoOut(BaseModel):
    barberia: BarberiaOut
    servicios: list[ServicioOut]
    estilos: list[EstiloOut]
    barberos: list[BarberoOut]
    dias_no_laborables: list[date]


class HorarioOut(BaseModel):
    inicio: datetime
    hora: str
    disponible: bool


class DisponibilidadOut(BaseModel):
    fecha: date
    horarios: list[HorarioOut]


# Citas
class CitaCrear(BaseModel):
    # Uno o varios servicios (se suman duración y precio). `id_servicio` se mantiene por compatibilidad.
    ids_servicio: list[UUID] | None = Field(default=None, max_length=6)
    id_servicio: UUID | None = None
    id_empleado: UUID
    inicio: datetime
    alias_cliente: str | None = Field(default=None, max_length=60)
    telefono_contacto: str | None = None
    id_estilo: UUID | None = None
    id_recomendacion_ia: UUID | None = None
    nota: str | None = Field(default=None, max_length=300)

    _l = field_validator("alias_cliente", "nota", "telefono_contacto")(_limpiar)

    @field_validator("inicio")
    @classmethod
    def _con_zona(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("La fecha y hora debe incluir zona horaria.")
        return v

    @property
    def servicios(self) -> list[UUID]:
        if self.ids_servicio:
            return self.ids_servicio
        return [self.id_servicio] if self.id_servicio else []


class CitaReprogramar(BaseModel):
    inicio: datetime
    id_empleado: UUID | None = None
    id_servicio: UUID | None = None

    @field_validator("inicio")
    @classmethod
    def _con_zona(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("La fecha y hora debe incluir zona horaria.")
        return v


class HoraBloqueadaOut(BaseModel):
    """Tramo del día en que el cliente no puede reservar (ver servicios.citas.horas_bloqueadas)."""
    inicio: datetime
    fin: datetime
    motivo: Literal["persona", "tope"]


class CitaCancelar(BaseModel):
    motivo: str | None = Field(default=None, max_length=200)

    _l = field_validator("motivo")(_limpiar)


class ServicioLineaOut(BaseModel):
    id_servicio: UUID
    nombre: str
    duracion_minutos: int
    precio: Decimal
    precio_min: Decimal
    precio_max: Decimal
    es_extra: bool = False          # lo agregó el barbero durante la atención
    incluye: list[str] = []         # si la línea es un combo: nombres de los servicios que agrupa
    agregado: str | None = None     # hora (HH:MM) en que lo agregó


class CitaOut(BaseModel):
    id_cita: UUID
    estado: str
    para: str | None            # None = "Para ti"
    nota: str | None
    id_servicio: UUID           # el servicio principal (el primero)
    servicio: str               # nombres unidos: "Corte de cabello + Barba"
    servicios: list[ServicioLineaOut] = []
    id_empleado: UUID
    barbero: str
    estilo: str | None
    ia_descripcion: str | None
    ia_estilo: str | None = None
    estilo_imagen_url: str | None = None   # foto del tipo de corte o, si fue por IA, de la recomendación
    precio: Decimal                 # promedio (o el precio confirmado en un servicio personalizado)
    precio_min: Decimal             # rango referencial de la cita completa
    precio_max: Decimal
    duracion_minutos: int
    inicio: datetime
    fin: datetime
    fecha_local: date
    hora_inicio: str
    hora_fin: str
    motivo_cancelacion: str | None
    puede_modificar: bool
    personalizado: bool
    precio_por_confirmar: bool
    cancelada_por: str | None = None   # CLIENTE | EMPLEADO | SISTEMA


class AvisoCitaOut(BaseModel):
    """Aviso para el cliente: su cita fue cancelada por la barbería."""
    id_cita: UUID
    servicio: str
    barbero: str
    fecha_local: date
    hora_inicio: str
    mensaje: str
    # datos para "Reagendar": se vuelve a armar la reserva con lo mismo
    id_servicio: UUID
    ids_servicio: list[UUID] = []
    id_empleado: UUID
    barbero_disponible: bool        # el barbero sigue activo
    para: str | None = None
    nota: str | None = None
    id_estilo: UUID | None = None


# Personal (barbero / jefe)
class CitaPersonalOut(BaseModel):
    id_cita: UUID
    estado: str
    cliente: str                    # a quién se atiende (alias o nombre del cliente)
    es_para_otro: bool
    contacto: str | None            # celular o correo para avisarle
    nota: str | None
    id_servicio: UUID
    servicio: str
    id_empleado: UUID
    barbero: str
    servicios: list[ServicioLineaOut] = []
    estilo: str | None
    estilo_imagen_url: str | None = None
    ia_descripcion: str | None
    ia_estilo: str | None = None
    ia_imagen_url: str | None = None
    precio: Decimal
    precio_min: Decimal
    precio_max: Decimal
    precio_por_confirmar: bool
    personalizado: bool
    metodo_pago: str | None
    duracion_minutos: int
    inicio: datetime
    fin: datetime
    fecha_local: date
    hora_inicio: str
    hora_fin: str
    motivo_cancelacion: str | None
    cancelada_por: str | None
    puede_cancelar: bool
    puede_atender: bool
    puede_no_asistio: bool
    # Servicios extra: se pueden agregar mientras la cita esté por atender y no sea "Otro / personalizado".
    puede_extra: bool = False
    libre_minutos: int | None = None      # tiempo libre hasta la próxima cita o el fin del horario
    libre_hasta: str | None = None        # HH:MM de ese límite
    libre_tipo: str | None = None         # CITA | JORNADA


class ResumenAgenda(BaseModel):
    total: int
    por_atender: int
    atendidas: int
    no_asistio: int
    canceladas: int
    ingresos: Decimal               # suma de citas atendidas (referencial)


class AgendaOut(BaseModel):
    fecha: date
    es_hoy: bool
    id_empleado: UUID
    barbero: str
    cerrado: str | None = None      # motivo si la barbería o el barbero no atiende ese día
    resumen: ResumenAgenda
    citas: list[CitaPersonalOut]


class AtenderIn(BaseModel):
    # El cobro es solo en efectivo (la app no procesa pagos): el campo se queda por compatibilidad.
    metodo_pago: Literal["EFECTIVO"] = "EFECTIVO"
    # Lo que el barbero cobró. Debe caer dentro del rango sumado de la cita; si no se envía, se usa el promedio.
    precio: Decimal | None = Field(default=None, ge=0, le=9999, decimal_places=2)


class ExtraAgregarIn(BaseModel):
    id_servicio: UUID


class ExtraOpcionOut(BaseModel):
    id_servicio: UUID
    nombre: str
    duracion_minutos: int
    precio_min: Decimal
    precio_max: Decimal
    cabe: bool                      # cabe en el tiempo libre del barbero


class ExtrasOut(BaseModel):
    libre_minutos: int
    libre_hasta: str | None
    libre_tipo: str | None
    opciones: list[ExtraOpcionOut]


class PropuestaGuardarIn(BaseModel):
    id_recomendacion: UUID


class AvisoOut(BaseModel):
    id_notificacion: UUID
    id_cita: UUID | None
    tipo: str
    titulo: str
    detalle: str | None
    leida: bool
    fecha_creacion: datetime


class AvisosOut(BaseModel):
    no_leidos: int
    avisos: list[AvisoOut]


class DispositivoIn(BaseModel):
    token: str = Field(pattern=r"^Expo(nent)?PushToken\[[^\]\s]+\]$", max_length=200)


# Jefe
class PorBarbero(BaseModel):
    id_empleado: UUID
    barbero: str
    atendidas: int
    no_asistio: int
    canceladas: int = 0
    ingresos: Decimal
    ticket_promedio: Decimal = Decimal("0")
    variacion_pct: int | None = None     # contra el periodo anterior comparable (None = no hay con qué comparar)
    tendencia: list[Decimal] = []        # ingresos de las últimas 7 semanas (la última termina en `hasta`)


class PorServicio(BaseModel):
    servicio: str
    cantidad: int
    ingresos: Decimal


class PorDia(BaseModel):
    fecha: date
    atendidas: int
    ingresos: Decimal
    laborable: bool = True          # False: la barbería (o ese barbero) no trabajaba ese día


class PorHora(BaseModel):
    hora: int                       # 0-23, hora local de la barbería
    citas: int                      # citas no canceladas que empezaban a esa hora
    atendidas: int
    pendientes: int                 # por atender
    ingresos: Decimal               # solo lo atendido


class PorMes(BaseModel):
    mes: date                       # primer día del mes
    atendidas: int
    ingresos: Decimal
    variacion_pct: int | None = None    # contra el mes anterior
    en_curso: bool = False              # el mes incluye hoy (aún no termina)


class PorDiaHora(BaseModel):
    """Una celda del mapa de calor: cuántas citas (no canceladas) cae en ese día de la semana y hora."""
    dia: int                        # 1 = lunes … 7 = domingo
    hora: int                       # 0-23, hora local
    citas: int
    dias: int                       # cuántos de esos días de la semana hubo atención en el periodo
    promedio: Decimal               # citas / dias: se puede comparar un mes con 5 viernes con otro con 4


class Anterior(BaseModel):
    desde: date
    hasta: date
    ingresos: Decimal
    variacion_pct: int | None = None
    por_dia: list[Decimal] = []     # ingresos de cada día del periodo anterior (para dibujarlo punteado detrás)


class ConteoEstados(BaseModel):
    por_atender: int
    atendidas: int
    no_asistio: int
    canceladas: int


class ReporteOut(BaseModel):
    desde: date
    hasta: date
    ingresos: Decimal               # solo citas atendidas
    ticket_promedio: Decimal
    citas: ConteoEstados
    por_barbero: list[PorBarbero]   # siempre todos los barberos (para el ranking y para comparar)
    por_servicio: list[PorServicio]
    por_dia: list[PorDia]
    por_hora: list[PorHora] = []
    por_mes: list[PorMes] = []           # solo si el periodo abarca más de un mes
    por_dia_hora: list[PorDiaHora] = []
    anterior: Anterior | None = None
    id_empleado: UUID | None = None  # si el reporte es de un solo barbero
    barbero: str | None = None


class ReporteCitaOut(BaseModel):
    id_cita: UUID
    fecha: date
    hora_inicio: str
    cliente: str
    servicio: str
    estado: str
    precio: Decimal
    barbero: str


class ServicioAdminOut(BaseModel):
    id_servicio: UUID
    nombre: str
    descripcion: str | None
    duracion_minutos: int
    precio: Decimal                  # promedio del rango
    precio_min: Decimal
    precio_max: Decimal
    incluye_cabello: bool
    incluye_barba: bool
    personalizado: bool
    activo: bool
    combo: bool = False
    simulacion_ia: bool = False      # se suma a la cita cuando el barbero genera cortes con IA
    incluye: list[UUID] = []         # ids de los servicios que agrupa (solo combos)


class ServicioCrear(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)
    descripcion: str | None = Field(default=None, max_length=200)
    duracion_minutos: int | None = Field(default=None, ge=0, le=480)   # en un combo se calcula sola; 0 solo en la simulación con IA
    simulacion_ia: bool = False
    # Precio referencial: un rango. `precio` es un atajo para un precio sin rango (mín = máx).
    precio_min: Decimal | None = Field(default=None, ge=0, le=9999, decimal_places=2)
    precio_max: Decimal | None = Field(default=None, ge=0, le=9999, decimal_places=2)
    precio: Decimal | None = Field(default=None, ge=0, le=9999, decimal_places=2)
    incluye_cabello: bool = False
    incluye_barba: bool = False
    combo_de: list[UUID] | None = Field(default=None, max_length=6)    # con esto el servicio es un combo

    _l = field_validator("nombre", "descripcion")(_limpiar)

    @model_validator(mode="after")
    def _rango(self):
        if self.precio is not None and self.precio_min is None and self.precio_max is None:
            self.precio_min = self.precio_max = self.precio
        if self.precio_min is None or self.precio_max is None:
            raise ValueError("Indica el precio mínimo y el máximo.")
        if self.precio_max < self.precio_min:
            raise ValueError("El precio máximo no puede ser menor que el mínimo.")
        return self


class ServicioEditar(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=60)
    descripcion: str | None = Field(default=None, max_length=200)
    duracion_minutos: int | None = Field(default=None, ge=0, le=480)
    simulacion_ia: bool | None = None
    precio_min: Decimal | None = Field(default=None, ge=0, le=9999, decimal_places=2)
    precio_max: Decimal | None = Field(default=None, ge=0, le=9999, decimal_places=2)
    precio: Decimal | None = Field(default=None, ge=0, le=9999, decimal_places=2)   # atajo: mín = máx
    incluye_cabello: bool | None = None
    incluye_barba: bool | None = None
    activo: bool | None = None
    combo_de: list[UUID] | None = Field(default=None, max_length=6)    # solo combos: cambia sus componentes

    _l = field_validator("nombre", "descripcion")(_limpiar)


class EstiloAdminOut(BaseModel):
    id_estilo: UUID
    nombre: str
    zona: str
    activo: bool
    tiene_imagen: bool
    imagen_url: str | None = None


class EstiloCrear(BaseModel):
    nombre: str = Field(min_length=2, max_length=60)
    zona: Literal["CABELLO", "BARBA"] = "CABELLO"

    _l = field_validator("nombre")(_limpiar)


class EstiloEditar(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=60)
    zona: Literal["CABELLO", "BARBA"] | None = None
    activo: bool | None = None

    _l = field_validator("nombre")(_limpiar)


class ImagenSubir(BaseModel):
    tipo: Literal["image/jpeg", "image/png", "image/webp"]
    datos_base64: str = Field(max_length=700_000)


class BarberoAdminOut(BaseModel):
    id_empleado: UUID
    nombres: str
    apellidos: str
    correo: str | None
    telefono: str | None
    activo: bool
    retirado: bool = False           # quitado del equipo: ya no es barbero, entra como cliente
    citas_pendientes: int
    dias_trabaja: list[int]          # 1 = lunes … 7 = domingo


class BarberoCrear(BaseModel):
    nombres: str = Field(min_length=2, max_length=60)
    apellidos: str = Field(min_length=2, max_length=60)
    correo: str = Field(max_length=254)    # el correo de Google con el que entrará
    telefono: str | None = Field(default=None, max_length=30)

    _l = field_validator("nombres", "apellidos", "correo", "telefono")(_limpiar)


class BarberoEditar(BaseModel):
    nombres: str | None = Field(default=None, min_length=2, max_length=60)
    apellidos: str | None = Field(default=None, min_length=2, max_length=60)
    correo: str | None = Field(default=None, max_length=254)
    telefono: str | None = Field(default=None, max_length=30)

    _l = field_validator("nombres", "apellidos", "correo", "telefono")(_limpiar)


class CitaAfectadaOut(BaseModel):
    id_cita: UUID
    id_empleado: UUID
    barbero: str
    cliente: str
    servicio: str
    fecha_local: date
    hora_inicio: str


class DesactivarIn(BaseModel):
    cancelar_citas: bool = False


class BloqueHorario(BaseModel):
    dia_semana: int = Field(ge=1, le=7)       # 1 = lunes … 7 = domingo
    hora_inicio: str = Field(pattern=r"^\d{2}:\d{2}$")
    hora_fin: str = Field(pattern=r"^\d{2}:\d{2}$")


class HorarioEditar(BaseModel):
    dias: list[BloqueHorario] = Field(max_length=7)
    cancelar_afectadas: bool = False


class DiaLibreOut(BaseModel):
    fecha: date
    motivo: str | None


class DiaLibreListaOut(BaseModel):
    fecha: date
    motivo: str | None
    id_empleado: UUID
    barbero: str


class HorarioEspecialIn(BaseModel):
    fecha: date
    hora_inicio: str = Field(pattern=r"^\d{2}:\d{2}$")
    hora_fin: str = Field(pattern=r"^\d{2}:\d{2}$")
    id_empleado: UUID | None = None          # None = toda la barbería
    motivo: str | None = Field(default=None, max_length=100)
    cancelar_afectadas: bool = False

    _l = field_validator("motivo")(_limpiar)


class HorarioEspecialOut(BaseModel):
    id_horario_especial: UUID
    fecha: date
    hora_inicio: str
    hora_fin: str
    motivo: str | None
    id_empleado: UUID | None
    barbero: str | None                      # nombre; None = toda la barbería


class HoraExtraIn(BaseModel):
    fecha: date
    minutos: int = Field(ge=30, le=360)
    posicion: Literal["FINAL", "INICIO"] = "FINAL"


class HoraExtraOut(BaseModel):
    id_hora_extra: UUID
    fecha: date
    minutos: int
    posicion: Literal["FINAL", "INICIO"]
    hora_inicio: str                         # turno resultante ese día (ya con las horas sumadas)
    hora_fin: str


class HorarioSemanaOut(BaseModel):
    dias: list[BloqueHorario]
    dias_libres: list[DiaLibreOut]
    horas_extra: list[HoraExtraOut] = []


class DiaCerrarIn(BaseModel):
    fecha: date
    motivo: str | None = Field(default=None, max_length=100)
    cancelar_afectadas: bool = False

    _l = field_validator("motivo")(_limpiar)


class ResultadoCancelacion(BaseModel):
    canceladas: int


# Estilo IA
FORMAS_ROSTRO = ("OVALADO", "REDONDO", "CUADRADO", "CORAZON", "ALARGADO")
TIPOS_CABELLO = ("LISO", "ONDULADO", "RIZADO", "CRESPO")          # en la app, CRESPO se muestra como "Afro"
TEXTURAS_CABELLO = tuple(f"{n}{l}" for n in "1234" for l in "ABC")   # escala 1A-4C
TIPO_DE_TEXTURA = {"1": "LISO", "2": "ONDULADO", "3": "RIZADO", "4": "CRESPO"}


class IaFoto(BaseModel):
    """Selfie para analizar (JPG, PNG o WebP en base64; la app la achica antes de enviarla)."""
    tipo: Literal["image/jpeg", "image/png", "image/webp"]
    datos_base64: str = Field(max_length=3_000_000)


class IaBarberoFoto(IaFoto):
    """El barbero toma la foto de un cliente que tiene cita hoy."""
    id_cita: UUID
    consentimiento: bool            # el cliente aceptó que se le tome la foto y que la simulación tiene costo


class IaGenerar(BaseModel):
    """Segundo paso: con el análisis hecho, la persona elige su cabello (tipo y textura) y se generan los cortes."""
    id_analisis: UUID
    tipo_cabello: str
    textura_cabello: str
    forma_rostro: str | None = None   # solo si la persona corrige la forma que detectó el modelo

    @field_validator("forma_rostro")
    @classmethod
    def _rostro(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().upper()
        if v not in FORMAS_ROSTRO:
            raise ValueError("Forma de rostro no válida.")
        return v

    @field_validator("tipo_cabello")
    @classmethod
    def _cabello(cls, v: str) -> str:
        v = v.strip().upper()
        if v not in TIPOS_CABELLO:
            raise ValueError("Tipo de cabello no válido.")
        return v

    @field_validator("textura_cabello")
    @classmethod
    def _textura(cls, v: str) -> str:
        v = v.strip().upper()
        if v not in TEXTURAS_CABELLO:
            raise ValueError("Textura de cabello no válida (de 1A a 4C).")
        return v

    @model_validator(mode="after")
    def _coherente(self):
        if TIPO_DE_TEXTURA[self.textura_cabello[0]] != self.tipo_cabello:
            raise ValueError("La textura no corresponde al tipo de cabello.")
        return self


class IaBarberoGenerar(IaGenerar):
    """El barbero genera las propuestas para un cliente que tiene cita hoy."""
    id_cita: UUID


class RecomendacionOut(BaseModel):
    id_recomendacion: UUID
    id_analisis: UUID                 # las propuestas de una misma generación comparten este id
    favorita: bool = False
    id_estilo: UUID | None
    nombre: str
    descripcion: str | None
    imagen_url: str | None
    forma_rostro: str | None
    tipo_cabello: str | None
    textura_cabello: str | None = None
    fecha: datetime
    simulada: bool = True
    pendiente: bool = False           # el corte ya se eligió pero su imagen aún se está generando
    # Rango referencial del corte de cabello (None si la barbería no tiene un servicio de corte activo).
    precio_min: Decimal | None = None
    precio_max: Decimal | None = None


class FavoritaIn(BaseModel):
    favorita: bool


class IaCostoOut(BaseModel):
    nombre: str
    precio_min: Decimal
    precio_max: Decimal


class IaInfoOut(BaseModel):
    """Lo que el barbero necesita saber antes de generar: cuánto se cobra la simulación (None = sin cobro)."""
    costo: IaCostoOut | None = None


class IaAnalisisOut(BaseModel):
    """Resultado del análisis de la selfie: lo que midió el modelo."""
    id_analisis: UUID
    forma_detectada: str
    calvo: bool = False
    cabeza_cortada: bool = False
    aviso: str | None = None


class IaEstadoOut(BaseModel):
    """Avance de una generación: los 3 cortes aparecen enseguida y cada imagen llega cuando está lista."""
    id_analisis: UUID
    estado: str                       # PENDIENTE (generando) | COMPLETADO | ERROR
    forma_rostro: str | None = None
    tipo_cabello: str | None = None
    textura_cabello: str | None = None
    error: str | None = None
    total: int = 0
    listas: int = 0
    recomendaciones: list[RecomendacionOut] = []


class IaBarberoOut(BaseModel):
    analisis: IaEstadoOut
    extra_ia: ServicioLineaOut | None = None   # la «Simulación de corte con IA» ya sumada a la cita
    extra_ia_nuevo: bool = False               # False si ya estaba (se generó de nuevo)
    cita: CitaPersonalOut


class AvisoExtraOut(BaseModel):
    """Aviso para el cliente: el barbero agregó (o quitó) un servicio extra de su cita."""
    id_aviso: UUID
    id_cita: UUID
    tipo: str                        # EXTRA_AGREGADO | EXTRA_QUITADO
    servicio: str
    duracion_minutos: int
    precio_min: Decimal
    precio_max: Decimal
    barbero: str
    fecha_local: date
    hora_inicio: str
    hora_fin: str                    # fin actual de la cita
    precio_cita_min: Decimal         # rango actual de toda la cita
    precio_cita_max: Decimal


# Resumen del barbero ("Mi resumen")
class ResumenCitaOut(BaseModel):
    id_cita: UUID
    fecha_local: date
    hora_inicio: str
    cliente: str
    servicio: str
    precio: Decimal
    estado: str = "ATENDIDO"


class ResumenDiaOut(BaseModel):
    fecha: date
    atendidas: int


class ResumenBarberoOut(BaseModel):
    desde: date
    hasta: date
    atendidas: int
    no_asistio: int
    canceladas: int = 0
    cobrado: Decimal
    por_dia: list[ResumenDiaOut]       # una barra por día del rango (el gráfico de "Mi resumen")
    mes_pasado_hasta: date | None      # el mes pasado se ve hasta este día (solo la primera semana del mes); None = no se ve


class ResumenDiaCitasOut(BaseModel):
    fecha: date
    total: int
    monto: Decimal                     # lo cobrado ese día (solo cuenta las atendidas)
    citas: list[ResumenCitaOut]


class ResumenCitasOut(BaseModel):
    dias: list[ResumenDiaCitasOut]
    hay_mas: bool


# Jefe: agendar una cita (cliente de mostrador, solo servicios del catálogo, sin IA)
class ServicioAgendarOut(ServicioOut):
    categoria: str | None = None     # para filtrar por categoría en la ventana de servicios


class AgendarCatalogoOut(BaseModel):
    barberia: BarberiaOut
    categorias: list[str]
    servicios: list[ServicioAgendarOut]
    barberos: list[BarberoOut]
    dias_no_laborables: list[date]
    estilos: list[EstiloOut]


class JefeCitaCrear(BaseModel):
    ids_servicio: list[UUID] = Field(min_length=1, max_length=6)
    id_empleado: UUID
    inicio: datetime
    cliente: str = Field(min_length=2, max_length=60)      # nombre de quien se atiende
    telefono: str = Field(min_length=7, max_length=20)     # contacto del cliente (el barbero lo necesita)
    id_estilo: UUID | None = None                          # tipo de corte del catálogo (opcional; sin IA)

    _l = field_validator("cliente", "telefono")(_limpiar)

    @field_validator("inicio")
    @classmethod
    def _con_zona(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("La fecha y hora debe incluir zona horaria.")
        return v


class AgendaBarberoOut(BaseModel):
    id_empleado: UUID
    nombres: str
    citas: int                      # citas del día que no están canceladas


class AgendaJefeOut(BaseModel):
    """Agenda de un día de TODOS los barberos (el jefe filtra por barbero en la pantalla)."""
    fecha: date
    es_hoy: bool
    cerrado: str | None = None
    resumen: ResumenAgenda
    barberos: list[AgendaBarberoOut]
    citas: list[CitaPersonalOut]
