from datetime import date
from uuid import UUID

from fastapi import APIRouter, Response

from ..esquemas import (
    AgendaOut,
    AtenderIn,
    AvisosOut,
    CitaPersonalOut,
    DispositivoIn,
    EmpleadoOut,
    ExtraAgregarIn,
    ExtrasOut,
    IaAnalisisOut,
    IaBarberoFoto,
    IaBarberoGenerar,
    IaBarberoOut,
    IaEstadoOut,
    IaInfoOut,
    PropuestaGuardarIn,
    ResumenBarberoOut,
    ResumenCitasOut,
)
from ..seguridad import Conn, EmpleadoActual
from ..servicios import personal as svc
from ..servicios import push as push_svc

router = APIRouter(prefix="/personal", tags=["personal"])


@router.get("/yo", response_model=EmpleadoOut)
async def mi_ficha(empleado: EmpleadoActual):
    return empleado


@router.get("/agenda", response_model=AgendaOut)
async def agenda(conn: Conn, empleado: EmpleadoActual, fecha: date | None = None,
                 id_empleado: UUID | None = None):
    """Agenda de un día (hoy por defecto). El barbero ve la suya; el jefe elige barbero."""
    return await svc.agenda(conn, empleado, fecha, id_empleado)


@router.get("/resumen", response_model=ResumenBarberoOut)
async def resumen(conn: Conn, empleado: EmpleadoActual, desde: date | None = None, hasta: date | None = None):
    """Lo que el barbero atendió (por defecto, este mes). Solo barberos, y solo lo suyo."""
    return await svc.resumen_barbero(conn, empleado, desde, hasta)


@router.get("/resumen/citas", response_model=ResumenCitasOut)
async def resumen_citas(conn: Conn, empleado: EmpleadoActual, estado: str = "ATENDIDO", desde: date | None = None,
                        hasta: date | None = None, saltar: int = 0):
    """«Mis citas»: las del rango de un estado, agrupadas por día, de a 5 días (`saltar` = días ya mostrados)."""
    return await svc.resumen_citas(conn, empleado, desde, hasta, estado, saltar)


@router.get("/avisos", response_model=AvisosOut)
async def avisos(conn: Conn, empleado: EmpleadoActual):
    return await svc.listar_avisos(conn, empleado)


@router.post("/avisos/leer", status_code=204)
async def leer_avisos(conn: Conn, empleado: EmpleadoActual):
    await svc.marcar_leidos(conn, empleado)
    return Response(status_code=204)


@router.post("/dispositivo", status_code=204)
async def registrar_dispositivo(cuerpo: DispositivoIn, conn: Conn, empleado: EmpleadoActual):
    """El barbero registra el token de push de este teléfono (se repite al abrir la app: es idempotente)."""
    await push_svc.registrar_dispositivo(conn, empleado, cuerpo.token)
    return Response(status_code=204)


@router.post("/dispositivo/quitar", status_code=204)
async def quitar_dispositivo(cuerpo: DispositivoIn, conn: Conn, empleado: EmpleadoActual):
    """Al cerrar sesión: este teléfono deja de recibir los avisos de este barbero."""
    await push_svc.quitar_dispositivo(conn, empleado, cuerpo.token)
    return Response(status_code=204)


@router.get("/citas/{id_cita}", response_model=CitaPersonalOut)
async def detalle(id_cita: UUID, conn: Conn, empleado: EmpleadoActual):
    return await svc.detalle(conn, empleado, id_cita)


@router.post("/citas/{id_cita}/atender", response_model=CitaPersonalOut)
async def atender(id_cita: UUID, datos: AtenderIn, conn: Conn, empleado: EmpleadoActual):
    return await svc.atender(conn, empleado, id_cita, datos)


@router.post("/citas/{id_cita}/no-asistio", response_model=CitaPersonalOut)
async def no_asistio(id_cita: UUID, conn: Conn, empleado: EmpleadoActual):
    return await svc.no_asistio(conn, empleado, id_cita)


@router.post("/citas/{id_cita}/cancelar", response_model=CitaPersonalOut)
async def cancelar(id_cita: UUID, conn: Conn, empleado: EmpleadoActual):
    """Cancela con el mensaje estándar; el cliente lo verá en la app."""
    return await svc.cancelar(conn, empleado, id_cita)


@router.get("/citas/{id_cita}/extras", response_model=ExtrasOut)
async def extras(id_cita: UUID, conn: Conn, empleado: EmpleadoActual):
    """Servicios del catálogo que se pueden sumar a esta cita y cuáles caben en el tiempo libre."""
    return await svc.extras_disponibles(conn, empleado, id_cita)


@router.post("/citas/{id_cita}/extras", response_model=CitaPersonalOut, status_code=201)
async def agregar_extra(id_cita: UUID, datos: ExtraAgregarIn, conn: Conn, empleado: EmpleadoActual):
    """Suma un servicio extra: alarga la cita, suma el rango y avisa al cliente."""
    return await svc.agregar_extra(conn, empleado, id_cita, datos.id_servicio)


@router.delete("/citas/{id_cita}/extras/{id_servicio}", response_model=CitaPersonalOut)
async def quitar_extra(id_cita: UUID, id_servicio: UUID, conn: Conn, empleado: EmpleadoActual):
    return await svc.quitar_extra(conn, empleado, id_cita, id_servicio)


@router.get("/ia/info", response_model=IaInfoOut)
async def ia_info(conn: Conn, empleado: EmpleadoActual):
    """Cuánto cuesta la simulación con IA (para decírselo al cliente antes de generar)."""
    return await svc.ia_info(conn, empleado)


@router.post("/ia/analisis", response_model=IaAnalisisOut, status_code=201)
async def ia_analizar(datos: IaBarberoFoto, conn: Conn, empleado: EmpleadoActual):
    """Estilo IA del barbero, paso 1: la foto del cliente (cita de hoy). Devuelve la forma de rostro detectada."""
    return await svc.ia_analizar(conn, empleado, datos)


@router.post("/ia/generar", response_model=IaBarberoOut, status_code=202)
async def ia_generar(datos: IaBarberoGenerar, conn: Conn, empleado: EmpleadoActual):
    """Paso 2: cabello del cliente → arranca la generación (las imágenes llegan en ≈1 min) y se suma la simulación a la cita."""
    return await svc.ia_generar(conn, empleado, datos)


@router.delete("/citas/{id_cita}/ia/foto", status_code=204)
async def ia_quitar_foto(id_cita: UUID, conn: Conn, empleado: EmpleadoActual):
    """La «X» del barbero: borra la foto que tomó del cliente de esa cita (las imágenes generadas se quedan)."""
    await svc.ia_quitar_foto(conn, empleado, id_cita)
    return Response(status_code=204)


@router.get("/citas/{id_cita}/ia/{id_analisis}", response_model=IaEstadoOut)
async def ia_estado(id_cita: UUID, id_analisis: UUID, conn: Conn, empleado: EmpleadoActual):
    """Cómo va la generación (consultar cada pocos segundos hasta que el estado deje de ser PENDIENTE)."""
    return await svc.ia_estado(conn, empleado, id_cita, id_analisis)


@router.post("/citas/{id_cita}/propuesta", response_model=CitaPersonalOut)
async def guardar_propuesta(id_cita: UUID, datos: PropuestaGuardarIn, conn: Conn, empleado: EmpleadoActual):
    """Guarda una propuesta de Estilo IA en la cita de hoy del cliente."""
    return await svc.guardar_propuesta(conn, empleado, id_cita, datos.id_recomendacion)
