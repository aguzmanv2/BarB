from fastapi import APIRouter

from ..esquemas import ClienteOut, PerfilEditar
from ..seguridad import ClienteActual, Conn
from ..telefonos import normalizar_telefono

router = APIRouter(prefix="/me", tags=["perfil"])


@router.get("", response_model=ClienteOut)
async def mi_perfil(cliente: ClienteActual):
    return cliente


@router.patch("", response_model=ClienteOut)
async def editar_perfil(datos: PerfilEditar, conn: Conn, cliente: ClienteActual):
    """Solo se cambian los campos que vienen en la petición."""
    cambios = {k: getattr(datos, k) for k in datos.model_fields_set}
    if cambios.get("telefono"):
        cambios["telefono"] = normalizar_telefono(cambios["telefono"])
    if not cambios:
        return cliente
    sets = ", ".join(f"{k} = %s" for k in cambios)    # las claves salen del esquema, no del usuario
    cur = await conn.execute(
        f"""update cliente set {sets} where id_cliente = %s
            returning id_cliente, telefono, correo, nombres, apellidos, foto_url""",
        (*cambios.values(), cliente["id_cliente"]))
    return await cur.fetchone()
