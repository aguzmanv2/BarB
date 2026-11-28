"""Push a barberos y clientes con Expo Push Service.

Cada aviso (`notificacion` / `notificacion_cliente`) hace de cola: `eventos.avisar_empleado` / `avisar_cliente` lo guardan
PENDIENTE dentro de la transacción de la cita y `ciclo_push` lo manda cuando ya está confirmado (así no sale un push de una
cita que se revirtió). La entrega es «al menos una vez»: si el servidor cae justo después de que Expo aceptó el mensaje,
el push puede repetirse.
"""
import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import timedelta

import httpx
from fastapi import HTTPException
from psycopg import AsyncConnection

from .. import db
from ..config import get_settings

log = logging.getLogger("barb.push")

URL_ENVIO = "https://exp.host/--/api/v2/push/send"
URL_RECIBOS = "https://exp.host/--/api/v2/push/getReceipts"
CANAL = "citas"                      # el mismo canal que crea la app en Android
CADA_ENVIO_SEG = 5
CADA_RECIBOS_SEG = 60
MAX_MENSAJES = 100                   # tope de Expo por petición
MAX_RECIBOS = 1000
MAX_INTENTOS = 5
MINUTOS_VIGENCIA = 120               # un aviso más viejo ya no se manda: llegaría tarde y confundiría
MINUTOS_RECIBO = 15                  # Expo tarda unos minutos en tener el recibo
HORAS_RECIBO_MAX = 24                # Expo borra los recibos a las 24 h

# Cambia en las pruebas para no salir a internet.
transporte: httpx.AsyncBaseTransport | None = None


@dataclass(frozen=True)
class Destino:
    """Las tablas de un tipo de destinatario. Los nombres son constantes del código, nunca vienen de fuera."""
    notificacion: str
    dispositivo: str
    ticket: str
    dueno: str          # columna que apunta al destinatario
    tabla_dueno: str


EMPLEADOS = Destino("notificacion", "dispositivo_empleado", "push_ticket", "id_empleado", "empleado")
CLIENTES = Destino("notificacion_cliente", "dispositivo_cliente", "push_ticket_cliente", "id_cliente", "cliente")
DESTINOS = (EMPLEADOS, CLIENTES)


def _cliente() -> httpx.AsyncClient:
    cabeceras = {"Accept": "application/json", "Content-Type": "application/json"}
    token = get_settings().expo_access_token
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    return httpx.AsyncClient(timeout=15, transport=transporte, headers=cabeceras)


async def _registrar(conn: AsyncConnection, d: Destino, id_dueno, token: str) -> None:
    """Deja el token a nombre de quien entró. Si el teléfono lo usaba otra persona, pasa a la nueva."""
    await conn.execute(
        f"""insert into {d.dispositivo} ({d.dueno}, token_push) values (%s, %s)
            on conflict (token_push) do update set {d.dueno} = excluded.{d.dueno}, activo = true""",
        (id_dueno, token))


async def _quitar(conn: AsyncConnection, d: Destino, id_dueno, token: str) -> None:
    await conn.execute(
        f"update {d.dispositivo} set activo = false where token_push = %s and {d.dueno} = %s", (token, id_dueno))


async def registrar_dispositivo(conn: AsyncConnection, empleado: dict, token: str) -> None:
    if empleado["rol"] != "BARBERO":
        raise HTTPException(403, "Las notificaciones son para los barberos.")
    await _registrar(conn, EMPLEADOS, empleado["id_empleado"], token)


async def quitar_dispositivo(conn: AsyncConnection, empleado: dict, token: str) -> None:
    await _quitar(conn, EMPLEADOS, empleado["id_empleado"], token)


async def registrar_dispositivo_cliente(conn: AsyncConnection, cliente: dict, token: str) -> None:
    await _registrar(conn, CLIENTES, cliente["id_cliente"], token)


async def quitar_dispositivo_cliente(conn: AsyncConnection, cliente: dict, token: str) -> None:
    await _quitar(conn, CLIENTES, cliente["id_cliente"], token)


def _mensaje(n: dict, token: str) -> dict:
    return {"to": token, "title": n["titulo"], "body": n["detalle"] or "", "sound": "default", "priority": "high",
            "channelId": CANAL, "ttl": MINUTOS_VIGENCIA * 60,
            "data": {"id_cita": str(n["id_cita"]) if n["id_cita"] else None, "tipo": n["tipo"]}}


def _espera_reintento(intentos: int) -> timedelta:
    return timedelta(seconds=10 * 3 ** (intentos - 1))     # 10 s, 30 s, 90 s, 4.5 min...


async def _post(url: str, cuerpo) -> list | dict:
    async with _cliente() as c:
        r = await c.post(url, json=cuerpo)
    r.raise_for_status()
    return r.json()["data"]


async def _dar_de_baja(conn: AsyncConnection, d: Destino, id_dispositivo) -> None:
    await conn.execute(f"update {d.dispositivo} set activo = false where id_dispositivo = %s", (id_dispositivo,))


def _en_lotes(avisos: list[tuple[dict, list[dict]]]) -> list[list[tuple[dict, list[dict]]]]:
    """Agrupa avisos sin partir los mensajes de uno solo entre dos peticiones."""
    lotes: list[list[tuple[dict, list[dict]]]] = [[]]
    usados = 0
    for aviso in avisos:
        if usados and usados + len(aviso[1]) > MAX_MENSAJES:
            lotes.append([])
            usados = 0
        lotes[-1].append(aviso)
        usados += len(aviso[1])
    return lotes


async def _enviar_pendientes(d: Destino) -> int:
    pool = db._pool
    assert pool is not None
    async with pool.connection() as conn:
        cur = await conn.execute(
            f"""select n.id_notificacion, n.{d.dueno} as id_dueno, n.id_cita, n.tipo::text as tipo, n.titulo, n.detalle,
                       n.push_intentos, (n.leida_en is not null) as leida,
                       (n.fecha_creacion < now() - make_interval(mins => %s)) as vencida
                from {d.notificacion} n
                where n.push_estado = 'PENDIENTE' and n.push_proximo <= now()
                order by n.fecha_creacion limit %s
                for update of n skip locked""", (MINUTOS_VIGENCIA, MAX_MENSAJES))
        pendientes = await cur.fetchall()
        if not pendientes:
            return 0
        cur = await conn.execute(
            f"""select d.id_dispositivo, d.{d.dueno} as id_dueno, d.token_push
                from {d.dispositivo} d join {d.tabla_dueno} p on p.{d.dueno} = d.{d.dueno}
                where d.activo and p.activo and d.{d.dueno} = any(%s)""",
            ([n["id_dueno"] for n in pendientes],))
        dispositivos: dict = {}
        for disp in await cur.fetchall():
            dispositivos.setdefault(disp["id_dueno"], []).append(disp)

        omitidos, por_enviar = [], []
        for n in pendientes:
            destinos = dispositivos.get(n["id_dueno"], [])
            if n["vencida"] or n["leida"] or not destinos:
                omitidos.append(n["id_notificacion"])
            else:
                por_enviar.append((n, destinos))
        if omitidos:
            await conn.execute(f"update {d.notificacion} set push_estado = 'OMITIDO' where id_notificacion = any(%s)",
                               (omitidos,))

        enviados = 0
        for lote in _en_lotes(por_enviar):
            if not lote:
                continue
            mensajes = [(n, disp, _mensaje(n, disp["token_push"])) for n, destinos in lote for disp in destinos]
            try:
                tickets = await _post(URL_ENVIO, [m for _, _, m in mensajes])
                if len(tickets) != len(mensajes):
                    raise ValueError("Expo devolvió una cantidad de tickets distinta a la enviada")
            except (httpx.HTTPError, ValueError, KeyError) as e:
                log.warning("No se pudo enviar el lote de push: %s", e)
                for n, _ in lote:
                    intentos = n["push_intentos"] + 1
                    await conn.execute(
                        f"""update {d.notificacion} set push_intentos = %s, push_estado = %s,
                              push_proximo = now() + %s where id_notificacion = %s""",
                        (intentos, "FALLIDO" if intentos >= MAX_INTENTOS else "PENDIENTE",
                         _espera_reintento(intentos), n["id_notificacion"]))
                continue
            for (n, disp, _), t in zip(mensajes, tickets, strict=True):
                if t.get("status") == "ok":
                    await conn.execute(f"insert into {d.ticket} (id_ticket, id_dispositivo) values (%s, %s) "
                                       "on conflict do nothing", (t["id"], disp["id_dispositivo"]))
                elif (t.get("details") or {}).get("error") == "DeviceNotRegistered":
                    await _dar_de_baja(conn, d, disp["id_dispositivo"])
                else:
                    log.warning("Expo rechazó un push: %s", t.get("message"))
            ids = [n["id_notificacion"] for n, _ in lote]
            await conn.execute(f"update {d.notificacion} set push_estado = 'ENVIADO', push_enviado_en = now() "
                               "where id_notificacion = any(%s)", (ids,))
            enviados += len(ids)
        return enviados


async def _revisar_recibos(d: Destino) -> int:
    pool = db._pool
    assert pool is not None
    async with pool.connection() as conn:
        await conn.execute(f"delete from {d.ticket} where fecha_envio < now() - make_interval(hours => %s)",
                           (HORAS_RECIBO_MAX,))
        cur = await conn.execute(
            f"""select id_ticket, id_dispositivo from {d.ticket}
                where fecha_envio < now() - make_interval(mins => %s)
                order by fecha_envio limit %s for update skip locked""", (MINUTOS_RECIBO, MAX_RECIBOS))
        tickets = await cur.fetchall()
        if not tickets:
            return 0
        try:
            recibos = await _post(URL_RECIBOS, {"ids": [t["id_ticket"] for t in tickets]})
        except (httpx.HTTPError, KeyError) as e:
            log.warning("No se pudieron consultar los recibos de push: %s", e)
            return 0
        leidos = []
        for t in tickets:
            r = recibos.get(t["id_ticket"])
            if r is None:
                continue
            if r.get("status") == "error":
                if (r.get("details") or {}).get("error") == "DeviceNotRegistered":
                    await _dar_de_baja(conn, d, t["id_dispositivo"])
                else:
                    log.warning("Expo no pudo entregar un push: %s", r.get("message"))
            leidos.append(t["id_ticket"])
        if leidos:
            await conn.execute(f"delete from {d.ticket} where id_ticket = any(%s)", (leidos,))
        return len(leidos)


async def enviar_pendientes() -> int:
    """Manda a Expo los avisos pendientes de barberos y clientes. Devuelve cuántos avisos quedaron enviados."""
    return sum([await _enviar_pendientes(d) for d in DESTINOS])


async def revisar_recibos() -> int:
    """Consulta los recibos de Expo y da de baja los dispositivos que ya no existen. Devuelve cuántos recibos leyó."""
    return sum([await _revisar_recibos(d) for d in DESTINOS])


async def ciclo_push() -> None:
    """Tarea de fondo del servidor: manda los avisos pendientes cada pocos segundos y revisa recibos cada minuto."""
    ultimo_recibos = 0.0
    while True:
        try:
            n = await enviar_pendientes()
            if n:
                log.info("Se enviaron %s avisos push", n)
            if time.monotonic() - ultimo_recibos >= CADA_RECIBOS_SEG:
                ultimo_recibos = time.monotonic()
                await revisar_recibos()
        except Exception:   # noqa: BLE001  (un fallo puntual no debe detener el envío)
            log.exception("Falló el ciclo de push")
        await asyncio.sleep(CADA_ENVIO_SEG)
