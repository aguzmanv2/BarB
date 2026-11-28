from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response

from ..esquemas import (
    AgendaJefeOut,
    AgendarCatalogoOut,
    BarberoAdminOut,
    CitaPersonalOut,
    DisponibilidadOut,
    HorarioOut,
    JefeCitaCrear,
    BarberoCrear,
    BarberoEditar,
    CitaAfectadaOut,
    DesactivarIn,
    DiaCerrarIn,
    DiaLibreListaOut,
    DiaLibreOut,
    EstiloAdminOut,
    HorarioEspecialIn,
    HorarioEspecialOut,
    EstiloCrear,
    EstiloEditar,
    HoraExtraIn,
    HoraExtraOut,
    HorarioEditar,
    HorarioSemanaOut,
    ImagenSubir,
    ReporteCitaOut,
    ReporteOut,
    ResultadoCancelacion,
    ServicioAdminOut,
    ServicioCrear,
    ServicioEditar,
)
from ..seguridad import Conn, JefeActual
from ..servicios import citas as citas_svc
from ..servicios import citas_jefe as agendar_svc
from ..servicios import jefe as svc

router = APIRouter(prefix="/jefe", tags=["jefe"])
publico = APIRouter(tags=["catálogo"])


@router.get("/hoy")
async def hoy(conn: Conn, _j: JefeActual):
    """Fecha de hoy en la zona de la barbería (la app la usa para armar calendarios)."""
    return {"hoy": await svc.hoy_local(conn)}


# Reportes
@router.get("/reportes", response_model=ReporteOut)
async def reportes(conn: Conn, _j: JefeActual, desde: date | None = None, hasta: date | None = None,
                   id_empleado: UUID | None = None):
    """Reporte del periodo; con `id_empleado`, solo de ese barbero (el ranking siempre incluye a todos)."""
    return await svc.reporte(conn, desde, hasta, id_empleado)


@router.get("/reportes/citas", response_model=list[ReporteCitaOut])
async def reportes_citas(conn: Conn, _j: JefeActual, desde: date | None = None, hasta: date | None = None,
                         id_empleado: UUID | None = None):
    return await svc.reporte_citas(conn, desde, hasta, id_empleado)


# Servicios
@router.get("/servicios", response_model=list[ServicioAdminOut])
async def servicios(conn: Conn, jefe: JefeActual):
    return await svc.listar_servicios(conn, jefe["id_barberia"])


@router.post("/servicios", response_model=ServicioAdminOut, status_code=201)
async def servicio_crear(d: ServicioCrear, conn: Conn, jefe: JefeActual):
    return await svc.crear_servicio(conn, jefe, d)


@router.patch("/servicios/{id_servicio}", response_model=ServicioAdminOut)
async def servicio_editar(id_servicio: UUID, d: ServicioEditar, conn: Conn, jefe: JefeActual):
    return await svc.editar_servicio(conn, jefe, id_servicio, d)


# Estilos y fotos
@router.get("/estilos", response_model=list[EstiloAdminOut])
async def estilos(conn: Conn, jefe: JefeActual):
    return await svc.listar_estilos(conn, jefe["id_barberia"])


@router.post("/estilos", response_model=EstiloAdminOut, status_code=201)
async def estilo_crear(d: EstiloCrear, conn: Conn, jefe: JefeActual):
    return await svc.crear_estilo(conn, jefe, d)


@router.patch("/estilos/{id_estilo}", response_model=EstiloAdminOut)
async def estilo_editar(id_estilo: UUID, d: EstiloEditar, conn: Conn, jefe: JefeActual):
    return await svc.editar_estilo(conn, jefe, id_estilo, d)


@router.put("/estilos/{id_estilo}/imagen", response_model=EstiloAdminOut)
async def imagen_subir(id_estilo: UUID, d: ImagenSubir, conn: Conn, jefe: JefeActual):
    return await svc.subir_imagen(conn, jefe, id_estilo, d.tipo, d.datos_base64)


@router.delete("/estilos/{id_estilo}/imagen", response_model=EstiloAdminOut)
async def imagen_quitar(id_estilo: UUID, conn: Conn, jefe: JefeActual):
    return await svc.quitar_imagen(conn, jefe, id_estilo)


@publico.get("/estilos/{id_estilo}/imagen")
async def imagen_ver(id_estilo: UUID, conn: Conn):
    """Las fotos de los estilos son catálogo público (como el menú): se sirven sin sesión
    para que cualquier pantalla las pinte con un <Image> normal."""
    bar = await citas_svc.barberia_activa(conn)
    datos, tipo = await svc.imagen_de_estilo(conn, bar["id_barberia"], id_estilo)
    return Response(content=datos, media_type=tipo, headers={"Cache-Control": "public, max-age=86400"})


# Equipo
@router.get("/equipo", response_model=list[BarberoAdminOut])
async def equipo(conn: Conn, jefe: JefeActual):
    return await svc.listar_equipo(conn, jefe)


@router.post("/equipo", response_model=BarberoAdminOut, status_code=201)
async def barbero_crear(d: BarberoCrear, conn: Conn, jefe: JefeActual):
    return await svc.crear_barbero(conn, jefe, d)


@router.patch("/equipo/{id_empleado}", response_model=BarberoAdminOut)
async def barbero_editar(id_empleado: UUID, d: BarberoEditar, conn: Conn, jefe: JefeActual):
    return await svc.editar_barbero(conn, jefe, id_empleado, d)


@router.get("/equipo/{id_empleado}/pendientes", response_model=list[CitaAfectadaOut])
async def barbero_pendientes(id_empleado: UUID, conn: Conn, jefe: JefeActual):
    return await svc.citas_pendientes_de(conn, jefe, id_empleado)


@router.post("/equipo/{id_empleado}/desactivar", response_model=ResultadoCancelacion)
async def barbero_desactivar(id_empleado: UUID, d: DesactivarIn, conn: Conn, jefe: JefeActual):
    return {"canceladas": await svc.desactivar_barbero(conn, jefe, id_empleado, d.cancelar_citas)}


@router.post("/equipo/{id_empleado}/quitar", response_model=ResultadoCancelacion)
async def barbero_quitar(id_empleado: UUID, d: DesactivarIn, conn: Conn, jefe: JefeActual):
    return {"canceladas": await svc.quitar_barbero(conn, jefe, id_empleado, d.cancelar_citas)}


@router.post("/equipo/{id_empleado}/reactivar", response_model=BarberoAdminOut)
async def barbero_reactivar(id_empleado: UUID, conn: Conn, jefe: JefeActual):
    return await svc.reactivar_barbero(conn, jefe, id_empleado)


# Horarios y días libres de un barbero
@router.get("/equipo/{id_empleado}/horario", response_model=HorarioSemanaOut)
async def horario_ver(id_empleado: UUID, conn: Conn, jefe: JefeActual):
    return await svc.ver_horario(conn, jefe, id_empleado)


@router.post("/equipo/{id_empleado}/horario/afectadas", response_model=list[CitaAfectadaOut])
async def horario_afectadas(id_empleado: UUID, d: HorarioEditar, conn: Conn, jefe: JefeActual):
    return await svc.horario_afectadas(conn, jefe, id_empleado, d.dias)


@router.put("/equipo/{id_empleado}/horario", response_model=ResultadoCancelacion)
async def horario_guardar(id_empleado: UUID, d: HorarioEditar, conn: Conn, jefe: JefeActual):
    return {"canceladas": await svc.guardar_horario(conn, jefe, id_empleado, d.dias, d.cancelar_afectadas)}


@router.post("/equipo/{id_empleado}/horas-extra", response_model=HoraExtraOut, status_code=201)
async def hora_extra_agregar(id_empleado: UUID, d: HoraExtraIn, conn: Conn, jefe: JefeActual):
    return await svc.agregar_hora_extra(conn, jefe, id_empleado, d.fecha, d.minutos, d.posicion)


@router.get("/equipo/{id_empleado}/horas-extra/{id_hora_extra}/afectadas", response_model=list[CitaAfectadaOut])
async def hora_extra_quitar_afectadas(id_empleado: UUID, id_hora_extra: UUID, conn: Conn, jefe: JefeActual):
    return await svc.hora_extra_quitar_afectadas(conn, jefe, id_empleado, id_hora_extra)


@router.delete("/equipo/{id_empleado}/horas-extra/{id_hora_extra}", response_model=ResultadoCancelacion)
async def hora_extra_quitar(id_empleado: UUID, id_hora_extra: UUID, conn: Conn, jefe: JefeActual,
                            cancelar_afectadas: bool = False):
    return {"canceladas": await svc.quitar_hora_extra(conn, jefe, id_empleado, id_hora_extra, cancelar_afectadas)}


@router.get("/dias-libres", response_model=list[DiaLibreListaOut])
async def dias_libres(conn: Conn, jefe: JefeActual):
    return await svc.listar_dias_libres(conn, jefe)


@router.get("/equipo/{id_empleado}/dias-libres/afectadas", response_model=list[CitaAfectadaOut])
async def dia_libre_afectadas(id_empleado: UUID, fecha: date, conn: Conn, jefe: JefeActual):
    return await svc.dia_libre_afectadas(conn, jefe, id_empleado, fecha)


@router.post("/equipo/{id_empleado}/dias-libres", response_model=ResultadoCancelacion, status_code=201)
async def dia_libre_agregar(id_empleado: UUID, d: DiaCerrarIn, conn: Conn, jefe: JefeActual):
    return {"canceladas": await svc.agregar_dia_libre(conn, jefe, id_empleado, d.fecha, d.motivo, d.cancelar_afectadas)}


@router.delete("/equipo/{id_empleado}/dias-libres/{fecha}", status_code=204)
async def dia_libre_quitar(id_empleado: UUID, fecha: date, conn: Conn, jefe: JefeActual):
    await svc.quitar_dia_libre(conn, jefe, id_empleado, fecha)
    return Response(status_code=204)


# Días cerrados de toda la barbería
@router.get("/dias-cerrados", response_model=list[DiaLibreOut])
async def cerrados(conn: Conn, jefe: JefeActual):
    return await svc.listar_cerrados(conn, jefe)


@router.get("/dias-cerrados/afectadas", response_model=list[CitaAfectadaOut])
async def cerrado_afectadas(fecha: date, conn: Conn, jefe: JefeActual):
    return await svc.cerrado_afectadas(conn, jefe, fecha)


@router.post("/dias-cerrados", response_model=ResultadoCancelacion, status_code=201)
async def cerrar(d: DiaCerrarIn, conn: Conn, jefe: JefeActual):
    return {"canceladas": await svc.cerrar_dia(conn, jefe, d.fecha, d.motivo, d.cancelar_afectadas)}


@router.delete("/dias-cerrados/{fecha}", status_code=204)
async def abrir(fecha: date, conn: Conn, jefe: JefeActual):
    await svc.abrir_dia(conn, jefe, fecha)
    return Response(status_code=204)


# Horarios especiales (una fecha con horas propias)
@router.get("/horarios-especiales", response_model=list[HorarioEspecialOut])
async def especiales(conn: Conn, jefe: JefeActual):
    return await svc.listar_horarios_especiales(conn, jefe)


@router.post("/horarios-especiales/afectadas", response_model=list[CitaAfectadaOut])
async def especial_afectadas(d: HorarioEspecialIn, conn: Conn, jefe: JefeActual):
    return await svc.especial_afectadas(conn, jefe, d)


@router.post("/horarios-especiales", response_model=ResultadoCancelacion, status_code=201)
async def especial_crear(d: HorarioEspecialIn, conn: Conn, jefe: JefeActual):
    return {"canceladas": await svc.crear_horario_especial(conn, jefe, d)}


@router.get("/horarios-especiales/{id_horario}/afectadas", response_model=list[CitaAfectadaOut])
async def especial_quitar_afectadas(id_horario: UUID, conn: Conn, jefe: JefeActual):
    return await svc.quitar_afectadas(conn, jefe, id_horario)


@router.delete("/horarios-especiales/{id_horario}", response_model=ResultadoCancelacion)
async def especial_quitar(id_horario: UUID, conn: Conn, jefe: JefeActual, cancelar_afectadas: bool = False):
    return {"canceladas": await svc.quitar_horario_especial(conn, jefe, id_horario, cancelar_afectadas)}


# Agendar una cita (mostrador)
@router.get("/agendar/catalogo", response_model=AgendarCatalogoOut)
async def agendar_catalogo(conn: Conn, _j: JefeActual):
    """Servicios (sin IA ni personalizado), categorías y barberos para agendar una cita."""
    return await agendar_svc.catalogo(conn)


@router.get("/agendar/disponibilidad", response_model=DisponibilidadOut)
async def agendar_disponibilidad(conn: Conn, _j: JefeActual, id_empleado: UUID, fecha: date,
                                 ids_servicio: list[UUID] = Query(default=[])):
    from datetime import timedelta
    from ..config import get_settings
    from ..fechas import hhmm
    s = get_settings()
    bar = await citas_svc.barberia_activa(conn)
    zona = bar["zona_horaria"]
    duracion = sum(x["duracion_minutos"] for x in await citas_svc.resolver_servicios(conn, bar["id_barberia"], ids_servicio))
    emp = await citas_svc.barbero_activo(conn, bar["id_barberia"], id_empleado)
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (zona,))
    hoy = (await cur.fetchone())["hoy"]
    if fecha < hoy or fecha > hoy + timedelta(days=s.dias_reserva_max):
        raise HTTPException(422, "Esa fecha está fuera del rango de reservas.")
    cur = await conn.execute(
        "select inicio, disponible from slots_disponibles(%s::uuid, %s::date, %s::int, %s::int, %s::uuid, true)",
        (emp["id_empleado"], fecha, duracion, s.paso_grilla_minutos, None))
    return DisponibilidadOut(fecha=fecha, horarios=[
        HorarioOut(inicio=f["inicio"], hora=hhmm(f["inicio"], zona), disponible=f["disponible"])
        for f in await cur.fetchall()])


@router.post("/citas", response_model=CitaPersonalOut, status_code=201)
async def agendar_cita(d: JefeCitaCrear, conn: Conn, jefe: JefeActual):
    return await agendar_svc.crear(conn, jefe, d)


@router.get("/agenda", response_model=AgendaJefeOut)
async def agenda_del_dia(conn: Conn, _j: JefeActual, fecha: date | None = None):
    """Agenda de un día de todos los barberos (hoy por defecto)."""
    return await agendar_svc.agenda_dia(conn, fecha)
