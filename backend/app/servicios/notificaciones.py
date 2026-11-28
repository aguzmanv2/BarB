"""Pantalla «Avisos» del cliente: lo que la barbería le canceló."""
from psycopg import AsyncConnection


async def listar(conn: AsyncConnection, cliente: dict) -> dict:
    cur = await conn.execute(
        "select id_notificacion, id_cita, tipo, titulo, detalle, (leida_en is not null) as leida, fecha_creacion "
        "from notificacion_cliente where id_cliente = %s order by fecha_creacion desc limit 50",
        (cliente["id_cliente"],))
    avisos = await cur.fetchall()
    cur = await conn.execute(
        "select count(*) as n from notificacion_cliente where id_cliente = %s and leida_en is null",
        (cliente["id_cliente"],))
    return {"no_leidos": (await cur.fetchone())["n"], "avisos": avisos}


async def marcar_leidos(conn: AsyncConnection, cliente: dict) -> None:
    await conn.execute(
        "update notificacion_cliente set leida_en = now() where id_cliente = %s and leida_en is null",
        (cliente["id_cliente"],))
