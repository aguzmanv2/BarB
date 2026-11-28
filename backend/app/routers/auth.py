from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from psycopg import AsyncConnection

from ..config import get_settings
from ..esquemas import ClienteOut, EmpleadoOut, SesionOut
from ..google import PerfilGoogle, client_ids, normalizar_correo, verificar_id_token
from ..seguridad import Conn, crear_token

router = APIRouter(prefix="/auth", tags=["auth"])

CLIENTE_SQL = "id_cliente, telefono, correo, nombres, apellidos, foto_url, activo"


class GoogleIn(BaseModel):
    id_token: str = Field(min_length=20, max_length=4096)


class DevIn(BaseModel):
    correo: str
    nombres: str | None = Field(default=None, max_length=80)


async def sesion_para(conn: AsyncConnection, p: PerfilGoogle) -> SesionOut:
    """Decide quién es esta persona según su correo y crea su sesión."""
    # 1) ¿Es del personal? (el jefe registra su correo en Equipo). Un barbero retirado ya no cuenta: entra como cliente.
    cur = await conn.execute(
        "select id_empleado, nombres, apellidos, correo, rol::text as rol, activo, retirado_en "
        "from empleado where lower(correo) = %s", (p.correo,))
    emp = await cur.fetchone()
    if emp is not None and emp["retirado_en"] is None:
        if not emp["activo"]:
            raise HTTPException(403, "Tu acceso al personal está desactivado. Habla con el jefe.")
        rol = "jefe" if emp["rol"] == "JEFE" else "barbero"
        return SesionOut(token=crear_token(emp["id_empleado"], rol), rol=rol,
                         empleado=EmpleadoOut(**emp))

    # 2) Es un cliente: se busca por Google y, si no, por correo (une cuentas anteriores).
    fila = None
    if p.sub:
        cur = await conn.execute(f"select {CLIENTE_SQL} from cliente where google_sub = %s", (p.sub,))
        fila = await cur.fetchone()
    if fila is None:
        cur = await conn.execute(f"select {CLIENTE_SQL} from cliente where correo = %s", (p.correo,))
        fila = await cur.fetchone()
    if fila is None:
        cur = await conn.execute(
            f"""insert into cliente (google_sub, correo, correo_verificado_en, nombres, apellidos, foto_url)
                values (%s, %s, now(), %s, %s, %s) returning {CLIENTE_SQL}""",
            (p.sub, p.correo, p.nombres, p.apellidos, p.foto))
    else:
        # Lo que el cliente ya editó en su perfil no se pisa con lo de Google.
        cur = await conn.execute(
            f"""update cliente set google_sub = coalesce(google_sub, %s), correo_verificado_en = now(),
                       foto_url = coalesce(%s, foto_url), nombres = coalesce(nombres, %s),
                       apellidos = coalesce(apellidos, %s)
                where id_cliente = %s returning {CLIENTE_SQL}""",
            (p.sub, p.foto, p.nombres, p.apellidos, fila["id_cliente"]))
    fila = await cur.fetchone()
    if not fila["activo"]:
        raise HTTPException(403, "Tu cuenta está desactivada. Contacta a la barbería.")
    return SesionOut(token=crear_token(fila["id_cliente"], "cliente"), rol="cliente",
                     cliente=ClienteOut(**fila))


@router.get("/metodos")
async def metodos():
    """Qué formas de entrar hay activas (la app muestra solo esas)."""
    return {"google": bool(client_ids()), "dev": get_settings().auth_dev}


@router.post("/google", response_model=SesionOut)
async def entrar_con_google(datos: GoogleIn, conn: Conn):
    perfil = await verificar_id_token(datos.id_token)
    return await sesion_para(conn, perfil)


@router.post("/dev", response_model=SesionOut)
async def entrar_modo_desarrollo(datos: DevIn, conn: Conn):
    """Solo desarrollo/pruebas (AUTH_DEV=true): entra con cualquier correo, sin Google."""
    if not get_settings().auth_dev:
        raise HTTPException(404, "Not Found")
    return await sesion_para(conn, PerfilGoogle(
        sub=None, correo=normalizar_correo(datos.correo), nombres=datos.nombres))
