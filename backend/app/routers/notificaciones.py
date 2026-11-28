from fastapi import APIRouter, Response

from ..esquemas import AvisosOut, DispositivoIn
from ..seguridad import ClienteActual, Conn
from ..servicios import notificaciones as svc
from ..servicios import push as push_svc

router = APIRouter(prefix="/notificaciones", tags=["notificaciones"])


@router.get("", response_model=AvisosOut)
async def avisos(conn: Conn, cliente: ClienteActual):
    return await svc.listar(conn, cliente)


@router.post("/leer", status_code=204)
async def leer(conn: Conn, cliente: ClienteActual):
    await svc.marcar_leidos(conn, cliente)
    return Response(status_code=204)


@router.post("/dispositivo", status_code=204)
async def registrar_dispositivo(cuerpo: DispositivoIn, conn: Conn, cliente: ClienteActual):
    """El cliente registra el token de push de este teléfono (se repite al abrir la app: es idempotente)."""
    await push_svc.registrar_dispositivo_cliente(conn, cliente, cuerpo.token)
    return Response(status_code=204)


@router.post("/dispositivo/quitar", status_code=204)
async def quitar_dispositivo(cuerpo: DispositivoIn, conn: Conn, cliente: ClienteActual):
    """Al cerrar sesión: este teléfono deja de recibir los avisos de este cliente."""
    await push_svc.quitar_dispositivo_cliente(conn, cliente, cuerpo.token)
    return Response(status_code=204)
