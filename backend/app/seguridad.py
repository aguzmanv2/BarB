"""Sesión: JWT firmado por el backend, con rol. Entran todos con Google (o /auth/dev en desarrollo): si el correo es de un
empleado activo el rol es "barbero" o "jefe", si no "cliente". El id sale SIEMPRE del token, nunca de lo que envíe la app.
"""
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg import AsyncConnection

from .config import get_settings
from .db import get_conn

_bearer = HTTPBearer(auto_error=False)
ALG = "HS256"
ROLES = ("cliente", "barbero", "jefe")


def crear_token(id_: UUID, rol: str) -> str:
    assert rol in ROLES
    s = get_settings()
    ahora = datetime.now(timezone.utc)
    payload = {"sub": str(id_), "rol": rol, "iat": ahora,
               "exp": ahora + timedelta(days=s.jwt_expire_days)}
    return jwt.encode(payload, s.jwt_secret, algorithm=ALG)


def _leer_token(cred: HTTPAuthorizationCredentials | None) -> tuple[UUID, str]:
    if cred is None:
        raise HTTPException(401, "Inicia sesión para continuar.")
    try:
        data = jwt.decode(cred.credentials, get_settings().jwt_secret, algorithms=[ALG])
        if data.get("rol") not in ROLES:
            raise jwt.InvalidTokenError("rol")
        return UUID(data["sub"]), data["rol"]
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Tu sesión expiró. Inicia sesión otra vez.") from None


async def cliente_actual(
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    conn: Annotated[AsyncConnection, Depends(get_conn)],
) -> dict:
    id_cliente, rol = _leer_token(cred)
    if rol != "cliente":
        raise HTTPException(403, "Esta sección es para clientes.")
    cur = await conn.execute(
        "select id_cliente, telefono, correo, nombres, apellidos, foto_url from cliente "
        "where id_cliente = %s and activo", (id_cliente,))
    cliente = await cur.fetchone()
    if cliente is None:
        raise HTTPException(401, "Tu sesión ya no es válida.")
    return cliente


async def empleado_actual(
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    conn: Annotated[AsyncConnection, Depends(get_conn)],
) -> dict:
    id_empleado, rol = _leer_token(cred)
    if rol == "cliente":
        raise HTTPException(403, "Esta sección es para el personal de la barbería.")
    # El rol vigente sale de la base: si el jefe cambió o desactivó a alguien, se nota al instante.
    cur = await conn.execute(
        "select id_empleado, id_barberia, nombres, apellidos, correo, rol::text as rol "
        "from empleado where id_empleado = %s and activo", (id_empleado,))
    empleado = await cur.fetchone()
    if empleado is None:
        raise HTTPException(401, "Tu sesión ya no es válida.")
    return empleado


async def jefe_actual(empleado: Annotated[dict, Depends(empleado_actual)]) -> dict:
    if empleado["rol"] != "JEFE":
        raise HTTPException(403, "Solo el jefe puede hacer esto.")
    return empleado


ClienteActual = Annotated[dict, Depends(cliente_actual)]
EmpleadoActual = Annotated[dict, Depends(empleado_actual)]
JefeActual = Annotated[dict, Depends(jefe_actual)]
Conn = Annotated[AsyncConnection, Depends(get_conn)]
