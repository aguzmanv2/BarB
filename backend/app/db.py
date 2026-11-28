"""Pool de conexiones a Postgres (psycopg 3, async).

Cada petición corre dentro de UNA transacción: si el endpoint lanza una
excepción (HTTPException incluida), todo se revierte.
"""
from collections.abc import AsyncIterator

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from .config import get_settings

_pool: AsyncConnectionPool | None = None


async def abrir_pool() -> None:
    global _pool
    if _pool is not None:
        return
    s = get_settings()
    _pool = AsyncConnectionPool(
        s.database_url,
        min_size=1,
        max_size=10,
        open=False,
        # prepare_threshold=None: compatible con el pooler de Supabase (modo transacción).
        kwargs={"row_factory": dict_row, "prepare_threshold": None},
    )
    await _pool.open(wait=True)


async def cerrar_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


async def get_conn() -> AsyncIterator[AsyncConnection]:
    """Dependencia de FastAPI: conexión con transacción por petición."""
    assert _pool is not None, "El pool no está abierto"
    async with _pool.connection() as conn:
        async with conn.transaction():
            yield conn
