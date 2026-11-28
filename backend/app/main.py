import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import db
from .config import get_settings
from .routers import auth, catalogo, citas, ia, jefe, notificaciones, perfil, personal
from .servicios import ia as ia_svc
from .servicios import push as push_svc

logging.basicConfig(format="%(levelname)s:     %(name)s - %(message)s")
logging.getLogger("barb").setLevel(logging.INFO)   # que la consola muestre los avisos push enviados


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await db.abrir_pool()
    tareas = [asyncio.create_task(ia_svc.ciclo_limpieza())]   # borra las selfies vencidas (privacidad)
    if get_settings().push_modo == "real":
        tareas.append(asyncio.create_task(push_svc.ciclo_push()))
    yield
    for t in tareas:
        t.cancel()
    for t in tareas:
        with suppress(asyncio.CancelledError):
            await t
    await db.cerrar_pool()


app = FastAPI(title="BarB API", version="0.1.0", lifespan=lifespan)

origenes = [o.strip() for o in get_settings().cors_origins.split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origenes, allow_methods=["*"],
                   allow_headers=["*"])

app.include_router(auth.router)
app.include_router(catalogo.router)
app.include_router(citas.router)
app.include_router(perfil.router)
app.include_router(notificaciones.router)
app.include_router(ia.router)
app.include_router(personal.router)
app.include_router(jefe.router)
app.include_router(jefe.publico)


@app.get("/salud", tags=["salud"])
async def salud():
    async with db._pool.connection() as conn:  # type: ignore[union-attr]
        await conn.execute("select 1")
    return {"ok": True}
