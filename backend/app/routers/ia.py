from uuid import UUID

from fastapi import APIRouter, Response

from ..esquemas import FavoritaIn, IaAnalisisOut, IaEstadoOut, IaFoto, IaGenerar, RecomendacionOut
from ..seguridad import ClienteActual, Conn
from ..servicios import ia as svc

router = APIRouter(prefix="/ia", tags=["estilo IA"])


@router.post("/analisis", response_model=IaAnalisisOut, status_code=201)
async def analizar(datos: IaFoto, conn: Conn, cliente: ClienteActual):
    """Paso 1: la selfie. El modelo mide la forma del rostro; con el `id_analisis` se sigue al paso 2."""
    return await svc.analizar_foto(conn, cliente, datos)


@router.post("/generar", response_model=IaEstadoOut, status_code=202)
async def generar(datos: IaGenerar, conn: Conn, cliente: ClienteActual):
    """Paso 2: tipo y textura del cabello → arranca la generación de los 3 cortes (≈1 min, las imágenes van llegando)."""
    return await svc.iniciar_generacion(conn, cliente, datos)


@router.delete("/foto", status_code=204)
async def quitar_foto(conn: Conn, cliente: ClienteActual):
    """La «X»: borra tu selfie del servidor (las imágenes que ya generaste se quedan en tu galería)."""
    await svc.borrar_selfies(conn, cliente["id_cliente"])
    return Response(status_code=204)


@router.get("/analisis/{id_analisis}", response_model=IaEstadoOut)
async def estado(id_analisis: UUID, conn: Conn, cliente: ClienteActual):
    """Cómo va la generación (consultar cada pocos segundos hasta que `estado` deje de ser PENDIENTE)."""
    return await svc.estado(conn, cliente, id_analisis)


@router.get("/imagenes/{id_imagen}")
async def imagen(id_imagen: UUID, conn: Conn):
    """Imagen generada. Sin sesión (UUID imposible de adivinar) para pintarla con un <Image> normal."""
    contenido, mime = await svc.imagen(conn, id_imagen)
    return Response(contenido, media_type=mime, headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/recomendaciones", response_model=list[RecomendacionOut])
async def mis_recomendaciones(conn: Conn, cliente: ClienteActual):
    """Las propuestas que el cliente ya generó (las más recientes primero)."""
    return await svc.listar(conn, cliente)


@router.put("/recomendaciones/{id_recomendacion}/favorita", response_model=RecomendacionOut)
async def favorita(id_recomendacion: UUID, datos: FavoritaIn, conn: Conn, cliente: ClienteActual):
    """Marca (o quita) la ★ de una propuesta propia."""
    return await svc.marcar_favorita(conn, cliente, id_recomendacion, datos.favorita)
