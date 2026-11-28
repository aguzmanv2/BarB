"""Estilo IA, igual para el cliente y el barbero: `analizar_foto` mide el rostro, `iniciar_generacion` crea los 3 cortes del TOP3
y sus imágenes en segundo plano, y `estado` lo consulta la app.

Privacidad: la selfie se borra con la «X» (`borrar_selfies`), al subir otra o sola a los `MINUTOS_FOTO` minutos sin actividad
(`vence_en`, que barre `ciclo_limpieza`). Las imágenes GENERADAS no se tocan.

`ia_modo` = "real" (MediaPipe + flux-3-image, cada imagen cuesta) o "simulado" (sin gastar), ver config.py.
"""
import asyncio
import base64
import binascii
import logging
import time
from uuid import UUID

from fastapi import HTTPException
from psycopg import AsyncConnection

from .. import db
from ..config import get_settings
from ..ia_modelo import analisis as analisis_ia_mp
from ..ia_modelo import catalogo, generador

log = logging.getLogger("barb.ia")

MODELO_REAL = "flux3-v1"
MODELO_SIMULADO = "simulado-v1"      # las propuestas viejas de prueba ("simulado-v0") también cuentan como simuladas
LIMITE_DIARIO = 20
MAX_FOTO = 2_000_000                 # 2 MB (lo mismo que permite la tabla imagen_ia)
MINUTOS_MAXIMOS = 10                 # una generación pendiente por más tiempo se da por fallida
MINUTOS_FOTO = 30                    # la selfie se borra sola tras este tiempo sin actividad (privacidad)
CADA_LIMPIEZA_SEG = 300              # cada cuánto se barren las selfies vencidas
INTENTOS_IMAGEN = 2                  # si una imagen falla (el generador ya reintentó por su lado), se vuelve a pedir una vez
SEGUNDOS_MAX_REINTENTO = 180         # no se vuelve a pedir si la generación ya lleva más de 3 min (la app espera hasta ~9)
ESPERA_REINTENTO_SEG = 2
# Errores que no se arreglan repitiendo la petición (clave mala, sin saldo...): se avisa de una vez y no se gasta más.
_NO_REINTENTABLES = ('401', '402', '403', 'unauthenticated', 'unauthorized', 'credit', 'billing', 'invalid')

CONSEJO_ROSTRO = {
    "OVALADO": "tu rostro ovalado va bien con casi todo, así que puedes jugar con el volumen",
    "REDONDO": "le da altura arriba y laterales más limpios para alargar el rostro",
    "CUADRADO": "suaviza la mandíbula con textura arriba y transiciones graduales",
    "CORAZON": "equilibra la frente con algo de volumen a los lados y un largo medio",
    "ALARGADO": "evita el exceso de altura y busca volumen a los lados",
}
TIPO_TEXTO = {"LISO": "liso", "ONDULADO": "ondulado", "RIZADO": "rizado", "CRESPO": "afro"}

_tareas: set = set()                 # referencias a las tareas en segundo plano (si no, Python podría descartarlas)


def _reintentable(e: Exception) -> bool:
    return not any(s in str(e).lower() for s in _NO_REINTENTABLES)


def _modo_real() -> bool:
    return get_settings().ia_modo.strip().lower() != "simulado"


def _firma_valida(tipo: str, b: bytes) -> bool:
    """No basta con confiar en el tipo que declara la app: se revisa la firma real del archivo."""
    if tipo == "image/jpeg":
        return b[:3] == b"\xff\xd8\xff"
    if tipo == "image/png":
        return b[:8] == b"\x89PNG\r\n\x1a\n"
    return b[:4] == b"RIFF" and b[8:12] == b"WEBP"


SQL_REC = """
select r.id_recomendacion, r.id_analisis, r.favorita, r.id_estilo,
       coalesce(e.nombre, r.nombre_corte, 'Corte sugerido') as nombre, r.descripcion,
       case when rim.id_imagen is not null then '/ia/imagenes/' || rim.id_imagen
            when e.imagen is not null then '/estilos/' || e.id_estilo || '/imagen?v=' ||
                 floor(extract(epoch from e.imagen_fecha))::bigint end as imagen_url,
       (r.corte_codigo is not null and rim.id_imagen is null) as pendiente,
       a.forma_rostro::text as forma_rostro, a.tipo_cabello::text as tipo_cabello, a.textura_cabello,
       r.fecha_generacion as fecha, starts_with(coalesce(a.modelo_version, ''), 'simulado') as simulada,
       p.precio_min, p.precio_max
from recomendacion_ia r
join analisis_ia a on a.id_analisis = r.id_analisis
left join estilo_corte e on e.id_estilo = r.id_estilo
left join imagen_ia rim on rim.id_recomendacion = r.id_recomendacion and rim.tipo = 'GENERADA'
-- Precio referencial de la recomendación: el rango de los servicios de corte de cabello (no combos ni personalizado)
-- de la barbería. Se calcula al consultar, así sigue al día si el jefe cambia los rangos.
left join lateral (
  select min(s.precio_min) as precio_min, max(s.precio_max) as precio_max
  from servicio s
  where s.id_barberia = coalesce(e.id_barberia, (select id_barberia from barberia where activa limit 1))
    and s.activo and s.incluye_cabello and not s.es_combo and not s.es_personalizado
) p on true
"""


# Las selfies de «un actor»: las del cliente (id_empleado nulo) o las que un barbero tomó de ese cliente. Cada «volver a
# generar» deja una copia, por eso se borran y se renuevan todas juntas.
_ANALISIS_DEL_ACTOR = ("select a2.id_analisis from analisis_ia a2 "
                       "where a2.id_cliente = %s and a2.id_empleado is not distinct from %s::uuid")


async def borrar_selfies(conn: AsyncConnection, id_cliente: UUID, id_empleado: UUID | None = None) -> int:
    """Borra la selfie (y sus copias) de esa persona. No toca las imágenes generadas. Devuelve cuántas borró."""
    cur = await conn.execute(
        f"delete from imagen_ia where tipo = 'ORIGINAL' and id_analisis in ({_ANALISIS_DEL_ACTOR})",
        (id_cliente, id_empleado))
    return cur.rowcount


async def _renovar_selfies(conn: AsyncConnection, id_analisis: UUID) -> None:
    """Otros MINUTOS_FOTO minutos de vida para las selfies vigentes del mismo cliente/actor que ese análisis."""
    await conn.execute(
        "update imagen_ia i set vence_en = now() + make_interval(mins => %s) "
        "where i.tipo = 'ORIGINAL' and i.vence_en > now() and i.id_analisis in ("
        "  select b.id_analisis from analisis_ia a join analisis_ia b on b.id_cliente = a.id_cliente "
        "  and b.id_empleado is not distinct from a.id_empleado where a.id_analisis = %s)",
        (MINUTOS_FOTO, id_analisis))


async def limpiar_selfies_vencidas() -> int:
    """Borra las selfies cuyo plazo terminó (corre sola, con su propia conexión). Devuelve cuántas borró."""
    pool = db._pool
    assert pool is not None
    async with pool.connection() as conn:
        cur = await conn.execute("delete from imagen_ia where tipo = 'ORIGINAL' and vence_en < now()")
        return cur.rowcount


async def ciclo_limpieza(cada_segundos: int = CADA_LIMPIEZA_SEG) -> None:
    """Tarea de fondo del servidor: barre las selfies vencidas al arrancar y luego cada pocos minutos."""
    while True:
        try:
            n = await limpiar_selfies_vencidas()
            if n:
                log.info("Se borraron %s selfies vencidas", n)
        except Exception:   # noqa: BLE001  (un fallo puntual no debe detener la limpieza)
            log.exception("Falló la limpieza de selfies vencidas")
        await asyncio.sleep(cada_segundos)


async def _limite_diario(conn: AsyncConnection, id_cliente: UUID) -> None:
    cur = await conn.execute(
        "select count(*) as n from analisis_ia where id_cliente = %s and fecha_analisis > now() - interval '1 day'",
        (id_cliente,))
    if (await cur.fetchone())["n"] >= LIMITE_DIARIO:
        raise HTTPException(429, "Ya generaste muchas propuestas hoy. Prueba de nuevo mañana.")


# 1. análisis de la selfie
def _analizar_sincrono(crudo: bytes) -> dict:
    if not _modo_real():
        return dict(ok=True, forma="ovalado", calvo=False, cabeza_cortada=False)
    return analisis_ia_mp.analizar(crudo, get_settings().ia_modelos_dir)


async def analizar_foto(conn: AsyncConnection, cliente: dict, d, id_empleado: UUID | None = None) -> dict:
    """Si lo hace un barbero (`id_empleado`), el análisis queda como BARBERO a nombre del cliente de la cita."""
    try:
        crudo = base64.b64decode(d.datos_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "La foto no es válida.") from None
    if not crudo or not _firma_valida(d.tipo, crudo):
        raise HTTPException(422, "El archivo no es una imagen válida.")
    if len(crudo) > MAX_FOTO:
        raise HTTPException(413, "La foto es demasiado grande (máximo 2 MB).")
    await _limite_diario(conn, cliente["id_cliente"])
    try:
        res = await asyncio.to_thread(_analizar_sincrono, crudo)
    except Exception:   # noqa: BLE001  (imagen corrupta, modelo que no baja, etc.)
        log.exception("Falló el análisis de la selfie")
        raise HTTPException(422, "No pudimos analizar la foto. Prueba con otra.") from None
    if not res["ok"]:
        raise HTTPException(422, "No detectamos un rostro. Toma la foto de frente, con buena luz y sin gorra.")
    forma = res["forma"].upper()
    await borrar_selfies(conn, cliente["id_cliente"], id_empleado)    # la foto nueva reemplaza a la anterior
    cur = await conn.execute(
        "insert into analisis_ia (id_cliente, id_empleado, tipo_origen, imagen_original_path, forma_rostro, forma_detectada, "
        "estado_analisis, modelo_version) values (%s, %s, %s, 'db:imagen_ia', %s, %s, 'PENDIENTE', %s) returning id_analisis",
        (cliente["id_cliente"], id_empleado, "BARBERO" if id_empleado else "CLIENTE", forma, forma,
         MODELO_REAL if _modo_real() else MODELO_SIMULADO))
    id_analisis = (await cur.fetchone())["id_analisis"]
    await conn.execute(
        "insert into imagen_ia (id_analisis, tipo, contenido, mime, vence_en) "
        "values (%s, 'ORIGINAL', %s, %s, now() + make_interval(mins => %s))", (id_analisis, crudo, d.tipo, MINUTOS_FOTO))
    aviso = None
    if res.get("calvo"):
        aviso = "Detectamos muy poco cabello en la foto. El resultado puede no verse bien: la versión para cabeza rapada aún no está disponible."
    elif res.get("cabeza_cortada"):
        aviso = "Parece que la cabeza sale cortada arriba. Si puedes, toma la foto otra vez con toda la cabeza."
    return {"id_analisis": id_analisis, "forma_detectada": forma, "calvo": bool(res.get("calvo")),
            "cabeza_cortada": bool(res.get("cabeza_cortada")), "aviso": aviso}


# 2. generación
async def _clonar_analisis(conn: AsyncConnection, ana: dict) -> UUID:
    """«Volver a generar» con la misma foto: se crea un análisis nuevo con la selfie del anterior."""
    cur = await conn.execute(
        "insert into analisis_ia (id_cliente, id_empleado, tipo_origen, imagen_original_path, forma_rostro, forma_detectada, "
        "estado_analisis, modelo_version) values (%s, %s, %s, 'db:imagen_ia', %s, %s, 'PENDIENTE', %s) returning id_analisis",
        (ana["id_cliente"], ana["id_empleado"], ana["tipo_origen"], ana["forma_detectada"] or ana["forma_rostro"],
         ana["forma_detectada"] or ana["forma_rostro"], MODELO_REAL if _modo_real() else MODELO_SIMULADO))
    nuevo = (await cur.fetchone())["id_analisis"]
    await conn.execute(
        "insert into imagen_ia (id_analisis, tipo, contenido, mime, vence_en) "
        "select %s, 'ORIGINAL', contenido, mime, now() + make_interval(mins => %s) "
        "from imagen_ia where id_analisis = %s and tipo = 'ORIGINAL'",
        (nuevo, MINUTOS_FOTO, ana["id_analisis"]))
    return nuevo


async def iniciar_generacion(conn: AsyncConnection, cliente: dict, d, id_empleado: UUID | None = None) -> dict:
    """Crea las 3 propuestas del TOP3 y lanza la generación de sus imágenes en segundo plano. Devuelve el estado."""
    if _modo_real() and not get_settings().replicate_api_token.strip():
        raise HTTPException(503, "La IA no está configurada en el servidor (falta REPLICATE_API_TOKEN).")
    cur = await conn.execute(
        "select a.*, a.forma_rostro::text as forma_txt from analisis_ia a "
        "where a.id_analisis = %s and a.id_cliente = %s for update", (d.id_analisis, cliente["id_cliente"]))
    ana = await cur.fetchone()
    if ana is None or ana["id_empleado"] != id_empleado:    # cada quien solo usa los análisis que hizo (cliente: None)
        raise HTTPException(404, "No encontramos ese análisis. Toma la foto otra vez.")
    cur = await conn.execute("select vence_en > now() as vigente from imagen_ia where id_analisis = %s and tipo = 'ORIGINAL'",
                             (d.id_analisis,))
    foto = await cur.fetchone()
    if foto is None or not foto["vigente"]:
        raise HTTPException(410, f"Tu foto ya no está disponible: por tu privacidad se borra a los {MINUTOS_FOTO} minutos "
                                 "o al quitarla. Toma otra para continuar.")
    await _renovar_selfies(conn, d.id_analisis)
    id_analisis = d.id_analisis
    if ana["tipo_cabello"] is not None:            # ya se generó con este análisis: se vuelve a generar con una copia
        await _limite_diario(conn, cliente["id_cliente"])
        id_analisis = await _clonar_analisis(conn, ana)
    forma = d.forma_rostro or ana["forma_txt"]
    estilos = catalogo.seleccionar_estilos(forma.lower(), d.textura_cabello)
    tipo_txt = TIPO_TEXTO[d.tipo_cabello]
    await conn.execute(
        "update analisis_ia set forma_rostro = %s, tipo_cabello = %s, textura_cabello = %s, observaciones = %s, "
        "estado_analisis = 'PENDIENTE', error_mensaje = null where id_analisis = %s",
        (forma, d.tipo_cabello, d.textura_cabello, f"Cabello {tipo_txt} {d.textura_cabello}", id_analisis))
    for n, corte in enumerate(estilos, start=1):
        nombre = catalogo.NOMBRES[corte]
        desc = f"{nombre}: {CONSEJO_ROSTRO[forma]}. Pensado para cabello {tipo_txt} {d.textura_cabello}."
        await conn.execute(
            "insert into recomendacion_ia (id_analisis, id_cliente, corte_codigo, nombre_corte, zona, numero_opcion, descripcion) "
            "values (%s, %s, %s, %s, 'CABELLO', %s, %s)",
            (id_analisis, cliente["id_cliente"], corte, nombre, n, desc))
    # Cuando se llega aquí la transacción de la petición aún no se confirmó: el trabajo espera a ver los datos (ver _trabajo).
    tarea = asyncio.create_task(_trabajo(id_analisis, forma.lower(), d.textura_cabello))
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)
    return await _estado(conn, id_analisis)


def _generar_sincrono(foto: bytes, mime: str, prompt: str) -> tuple[bytes, str]:
    if not _modo_real():                      # simulado: la misma foto, sin llamar a nadie ni gastar
        return foto, mime
    return generador.generar_imagen(foto, prompt, get_settings().replicate_api_token.strip()), "image/jpeg"


async def _trabajo(id_analisis: UUID, forma: str, textura: str) -> None:
    """Genera las imágenes de un análisis (corre sola, después de la respuesta). Cada imagen se guarda al terminar."""
    error = None
    try:
        pool = db._pool
        assert pool is not None
        recs, foto, mime = [], None, None
        for _ in range(100):                      # espera (hasta 30 s) a que se confirme la transacción de la petición
            async with pool.connection() as conn:
                cur = await conn.execute(
                    "select r.id_recomendacion, r.corte_codigo from recomendacion_ia r where r.id_analisis = %s "
                    "order by r.numero_opcion", (id_analisis,))
                recs = await cur.fetchall()
                cur = await conn.execute("select contenido, mime from imagen_ia where id_analisis = %s and tipo = 'ORIGINAL'",
                                         (id_analisis,))
                f = await cur.fetchone()
            if recs and f:
                foto, mime = bytes(f["contenido"]), f["mime"]
                break
            await asyncio.sleep(0.3)
        if not recs or foto is None:
            raise RuntimeError("no se vieron los datos del análisis")

        inicio = time.monotonic()

        async def una(rec) -> str | None:
            """Genera y guarda la imagen de un corte. Si falla, se vuelve a pedir (hasta INTENTOS_IMAGEN veces)."""
            prompt = catalogo.construir_prompt(rec["corte_codigo"], forma, textura)
            img = mime_img = None
            ultimo = None
            for intento in range(1, INTENTOS_IMAGEN + 1):
                try:
                    img, mime_img = await asyncio.to_thread(_generar_sincrono, foto, mime, prompt)
                    ultimo = None
                    break
                except Exception as e:   # noqa: BLE001
                    ultimo = str(e)[:300] or type(e).__name__
                    log.exception("Falló la imagen de %s (intento %s de %s)", rec["corte_codigo"], intento, INTENTOS_IMAGEN)
                    if (intento == INTENTOS_IMAGEN or not _reintentable(e)
                            or time.monotonic() - inicio > SEGUNDOS_MAX_REINTENTO):
                        break
                    await asyncio.sleep(ESPERA_REINTENTO_SEG)
            if ultimo is not None:
                return ultimo
            try:       # guardar no se repite con el modelo: si la base falla, no se vuelve a pagar la imagen
                async with pool.connection() as conn:
                    await conn.execute(
                        "insert into imagen_ia (id_analisis, id_recomendacion, tipo, contenido, mime) "
                        "values (%s, %s, 'GENERADA', %s, %s)", (id_analisis, rec["id_recomendacion"], img, mime_img))
                return None
            except Exception as e:   # noqa: BLE001
                log.exception("No se pudo guardar la imagen de %s", rec["corte_codigo"])
                return str(e)[:300] or type(e).__name__

        fallos = await asyncio.gather(*(una(r) for r in recs))
        malos = [r for r, f in zip(recs, fallos) if f]
        async with pool.connection() as conn:
            if malos:      # las propuestas sin imagen se quitan
                await conn.execute("delete from recomendacion_ia where id_recomendacion = any(%s)",
                                   ([r["id_recomendacion"] for r in malos],))
            if len(malos) == len(recs):
                error = next(f for f in fallos if f)
            await conn.execute("update analisis_ia set estado_analisis = %s, error_mensaje = %s where id_analisis = %s",
                               ("ERROR" if error else "COMPLETADO", error, id_analisis))
            await _renovar_selfies(conn, id_analisis)   # el plazo corre desde que la persona ve sus resultados
    except Exception as e:   # noqa: BLE001
        log.exception("Falló la generación del análisis %s", id_analisis)
        try:
            async with db._pool.connection() as conn:   # type: ignore[union-attr]
                await conn.execute("update analisis_ia set estado_analisis = 'ERROR', error_mensaje = %s where id_analisis = %s",
                                   (str(e)[:300] or type(e).__name__, id_analisis))
        except Exception:   # noqa: BLE001
            log.exception("No se pudo marcar el error del análisis %s", id_analisis)


# 3. estado y consultas
async def _estado(conn: AsyncConnection, id_analisis: UUID) -> dict:
    cur = await conn.execute(
        "select id_analisis, estado_analisis::text as estado, error_mensaje, forma_rostro::text as forma_rostro, "
        "tipo_cabello::text as tipo_cabello, textura_cabello, "
        "(estado_analisis = 'PENDIENTE' and exists (select 1 from recomendacion_ia r where r.id_analisis = analisis_ia.id_analisis "
        "  and r.fecha_generacion < now() - make_interval(mins => %s))) as vencido "
        "from analisis_ia where id_analisis = %s", (MINUTOS_MAXIMOS, id_analisis))
    a = await cur.fetchone()
    if a["vencido"]:       # el servidor se reinició a mitad de la generación, o Replicate nunca contestó
        await conn.execute("update analisis_ia set estado_analisis = 'ERROR', error_mensaje = %s where id_analisis = %s",
                           ("La generación tardó demasiado. Inténtalo de nuevo.", id_analisis))
        a["estado"], a["error_mensaje"] = "ERROR", "La generación tardó demasiado. Inténtalo de nuevo."
    cur = await conn.execute(SQL_REC + "where r.id_analisis = %s order by r.numero_opcion", (id_analisis,))
    recs = await cur.fetchall()
    return {"id_analisis": a["id_analisis"], "estado": a["estado"], "forma_rostro": a["forma_rostro"],
            "tipo_cabello": a["tipo_cabello"], "textura_cabello": a["textura_cabello"], "error": a["error_mensaje"],
            "total": len(recs), "listas": sum(1 for r in recs if not r["pendiente"]), "recomendaciones": recs}


async def estado(conn: AsyncConnection, cliente: dict, id_analisis: UUID, id_empleado: UUID | None = None) -> dict:
    """El cliente ve sus análisis; el barbero, solo los que él hizo."""
    cur = await conn.execute("select id_empleado from analisis_ia where id_analisis = %s and id_cliente = %s",
                             (id_analisis, cliente["id_cliente"]))
    f = await cur.fetchone()
    if f is None or (id_empleado is not None and f["id_empleado"] != id_empleado):
        raise HTTPException(404, "No encontramos ese análisis.")
    return await _estado(conn, id_analisis)


async def imagen(conn: AsyncConnection, id_imagen: UUID) -> tuple[bytes, str]:
    """Imagen generada. Se sirve sin sesión (como las fotos de los estilos) para que cualquier pantalla la pinte con un
    <Image> normal; el id es un UUID aleatorio imposible de adivinar. La selfie original NUNCA se entrega."""
    cur = await conn.execute("select contenido, mime from imagen_ia where id_imagen = %s and tipo = 'GENERADA'", (id_imagen,))
    f = await cur.fetchone()
    if f is None:
        raise HTTPException(404, "No encontramos esa imagen.")
    return bytes(f["contenido"]), f["mime"]


async def listar(conn: AsyncConnection, cliente: dict) -> list[dict]:
    """Las propuestas del cliente: las más recientes primero y, además, TODAS sus favoritas (aunque sean viejas).
    Las que aún no tienen imagen (generándose o fallidas) no se listan."""
    cur = await conn.execute(
        SQL_REC + "where r.id_cliente = %s and not (r.corte_codigo is not null and rim.id_imagen is null) "
        "and (r.favorita or r.id_recomendacion in ("
        "  select r2.id_recomendacion from recomendacion_ia r2 "
        "  left join imagen_ia i2 on i2.id_recomendacion = r2.id_recomendacion and i2.tipo = 'GENERADA' "
        "  where r2.id_cliente = %s and not (r2.corte_codigo is not null and i2.id_imagen is null) "
        "  order by r2.fecha_generacion desc, r2.numero_opcion limit 12)) "
        "order by r.fecha_generacion desc, r.numero_opcion",
        (cliente["id_cliente"], cliente["id_cliente"]))
    return await cur.fetchall()


async def marcar_favorita(conn: AsyncConnection, cliente: dict, id_recomendacion: UUID, favorita: bool) -> dict:
    """Marca o quita la ★ de una propuesta. Solo el dueño puede."""
    cur = await conn.execute(
        "update recomendacion_ia set favorita = %s where id_recomendacion = %s and id_cliente = %s "
        "returning id_recomendacion", (favorita, id_recomendacion, cliente["id_cliente"]))
    if await cur.fetchone() is None:
        raise HTTPException(404, "No encontramos esa recomendación.")
    cur = await conn.execute(SQL_REC + "where r.id_recomendacion = %s", (id_recomendacion,))
    return await cur.fetchone()
