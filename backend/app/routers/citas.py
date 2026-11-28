from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response

from ..esquemas import (AvisoCitaOut, AvisoExtraOut, CitaCancelar, CitaCrear, CitaOut, CitaReprogramar,
                        HoraBloqueadaOut)
from ..seguridad import ClienteActual, Conn
from ..servicios import citas as svc

router = APIRouter(prefix="/citas", tags=["citas"])


@router.get("", response_model=list[CitaOut])
async def mis_citas(conn: Conn, cliente: ClienteActual,
                    tab: Literal["proximas", "historial"] = "proximas"):
    return await svc.listar_citas(conn, cliente["id_cliente"], proximas=(tab == "proximas"))


@router.get("/avisos", response_model=list[AvisoCitaOut])
async def avisos(conn: Conn, cliente: ClienteActual):
    """Citas que la barbería canceló en los últimos 7 días, para invitarlo a reservar otra vez."""
    return await svc.avisos_cliente(conn, cliente["id_cliente"])


@router.get("/avisos-extra", response_model=list[AvisoExtraOut])
async def avisos_extra(conn: Conn, cliente: ClienteActual):
    """Servicios que el barbero agregó (o quitó) de sus citas y que el cliente aún no ha visto."""
    return await svc.avisos_extra(conn, cliente["id_cliente"])


@router.post("/avisos-extra/{id_aviso}/leer", status_code=204)
async def leer_aviso_extra(id_aviso: UUID, conn: Conn, cliente: ClienteActual):
    await svc.marcar_aviso_extra(conn, cliente["id_cliente"], id_aviso)
    return Response(status_code=204)


@router.get("/horas-bloqueadas", response_model=list[HoraBloqueadaOut])
async def horas_bloqueadas(fecha: date, conn: Conn, cliente: ClienteActual, para: str | None = None,
                           excluir_cita: UUID | None = None):
    """Horas del día en que esta cuenta no puede reservar para esa persona (`para` vacío = para ti):
    ya tiene otra cita a esa hora, o la cuenta llegó al tope de citas a la vez."""
    return await svc.horas_bloqueadas(conn, cliente, fecha, para, excluir_cita)


@router.get("/{id_cita}", response_model=CitaOut)
async def detalle(id_cita: UUID, conn: Conn, cliente: ClienteActual):
    return await svc.obtener_cita(conn, id_cita, cliente["id_cliente"])


@router.post("", response_model=CitaOut, status_code=201)
async def crear(datos: CitaCrear, conn: Conn, cliente: ClienteActual):
    return await svc.crear_cita(conn, cliente, datos)


@router.post("/{id_cita}/reprogramar", response_model=CitaOut)
async def reprogramar(id_cita: UUID, datos: CitaReprogramar, conn: Conn, cliente: ClienteActual):
    return await svc.reprogramar_cita(conn, cliente, id_cita, datos)


@router.post("/{id_cita}/cancelar", response_model=CitaOut)
async def cancelar(id_cita: UUID, datos: CitaCancelar, conn: Conn, cliente: ClienteActual):
    return await svc.cancelar_cita(conn, cliente, id_cita, datos.motivo)
