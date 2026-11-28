"""Reglas de negocio de las citas del cliente. La BD ya impide solapes (`cita_sin_solape`) y mezclas entre barberías (FKs
compuestas); aquí se validan las reglas que dan buenos mensajes y se deja rastro (historial, auditoría y avisos).
"""
import re
import unicodedata
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from psycopg import AsyncConnection, errors

from ..config import get_settings
from ..esquemas import CitaCrear, CitaReprogramar
from ..fechas import etiqueta_corta, fecha_local, hhmm
from ..telefonos import normalizar_telefono
from . import eventos

MSG_HORARIO = "Ese horario ya no está disponible. Elige otro."
# Cita doble: una misma persona (en una misma cuenta) no puede tener dos citas que se crucen.
MSG_YO = "Ya reservaste para ti a esta hora. Si quieres otra, resérvala para otra persona."
MSG_TOPE = "Máximo 3 citas a la misma hora."
MAX_SIMULTANEAS = 3


def _msg_otra(alias: str) -> str:
    return f"Ya reservaste para {alias} a esta hora. Elige otro horario."


def clave_persona(alias: str | None) -> str:
    """Identifica a la persona de una cita: '' = el mismo cliente ("Para ti"); si no, el nombre sin
    mayúsculas, tildes ni espacios de más (así «Sofía», «sofia» y « SOFÍA » son la misma)."""
    if not alias or not alias.strip():
        return ""
    s = unicodedata.normalize("NFKD", alias.strip().casefold())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s)


def _tramos_con_tope(intervalos: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime, int]]:
    """Barrido: devuelve (inicio, fin, cuántas citas a la vez) por cada tramo en que hay al menos una."""
    eventos_ = sorted([(a, 1) for a, _ in intervalos] + [(b, -1) for _, b in intervalos],
                      key=lambda e: (e[0], e[1]))      # a la misma hora, primero se cierran las que terminan
    tramos, activos, previo = [], 0, None
    for momento, delta in eventos_:
        if previo is not None and activos > 0 and momento > previo:
            tramos.append((previo, momento, activos))
        activos += delta
        previo = momento
    return tramos


async def _solapadas_del_cliente(conn: AsyncConnection, id_cliente: UUID, inicio, fin,
                                 excluir: UUID | None = None) -> list[dict]:
    cur = await conn.execute(
        "select id_cita, alias_cliente, fecha_hora_inicio as ini, fecha_hora_fin as fin from cita "
        "where id_cliente = %s and estado <> 'CANCELADA' and (%s::uuid is null or id_cita <> %s) "
        "and tstzrange(fecha_hora_inicio, fecha_hora_fin) && tstzrange(%s, %s)",
        (id_cliente, excluir, excluir, inicio, fin))
    return await cur.fetchall()


async def validar_sin_cruce(conn: AsyncConnection, id_cliente: UUID, alias: str | None, inicio, fin,
                            excluir_cita: UUID | None = None) -> None:
    """Regla de la cuenta: la misma persona no puede tener dos citas cruzadas (con cualquier barbero)
    y la cuenta no puede tener más de MAX_SIMULTANEAS citas a la vez. Se serializa por cliente para que
    dos pedidos a la vez (doble toque, dos celulares) no se salten la regla."""
    await conn.execute("select pg_advisory_xact_lock(hashtext(%s))", (f"cita-doble:{id_cliente}",))
    filas = await _solapadas_del_cliente(conn, id_cliente, inicio, fin, excluir_cita)
    clave = clave_persona(alias)
    if any(clave_persona(f["alias_cliente"]) == clave for f in filas):
        raise HTTPException(409, MSG_YO if not clave else _msg_otra(alias.strip()))
    tramos = _tramos_con_tope([(f["ini"], f["fin"]) for f in filas] + [(inicio, fin)])
    if any(n > MAX_SIMULTANEAS for _, _, n in tramos):
        raise HTTPException(409, MSG_TOPE)


async def horas_bloqueadas(conn: AsyncConnection, cliente: dict, fecha: date, para: str | None,
                           excluir_cita: UUID | None = None) -> list[dict]:
    """Tramos del día (hora local de la barbería) en que el cliente NO puede reservar: porque esa persona
    ya tiene cita ('persona') o porque la cuenta ya llegó al tope de citas a la vez ('tope')."""
    bar = await barberia_activa(conn)
    zona = ZoneInfo(bar["zona_horaria"])
    desde = datetime.combine(fecha, time.min, tzinfo=zona)
    hasta = desde + timedelta(days=1)
    alias = para
    if excluir_cita:   # al reprogramar, la persona es la de esa cita y ella no se bloquea a sí misma
        cur = await conn.execute("select alias_cliente from cita where id_cita = %s and id_cliente = %s",
                                 (excluir_cita, cliente["id_cliente"]))
        f = await cur.fetchone()
        if f is None:
            raise HTTPException(404, "No encontramos esa cita.")
        alias = f["alias_cliente"]
    filas = await _solapadas_del_cliente(conn, cliente["id_cliente"], desde, hasta, excluir_cita)
    clave = clave_persona(alias)
    salida = [{"inicio": f["ini"], "fin": f["fin"], "motivo": "persona"}
              for f in filas if clave_persona(f["alias_cliente"]) == clave]
    salida += [{"inicio": a, "fin": b, "motivo": "tope"}
               for a, b, n in _tramos_con_tope([(f["ini"], f["fin"]) for f in filas]) if n >= MAX_SIMULTANEAS]
    return sorted(salida, key=lambda x: x["inicio"])


# Consultas base
async def barberia_activa(conn: AsyncConnection) -> dict:
    s = get_settings()
    if s.barberia_id:
        cur = await conn.execute(
            "select id_barberia, nombre, zona_horaria from barberia "
            "where id_barberia = %s and activa", (s.barberia_id,))
        fila = await cur.fetchone()
    else:
        cur = await conn.execute(
            "select id_barberia, nombre, zona_horaria from barberia "
            "where activa order by fecha_creacion limit 2")
        filas = await cur.fetchall()
        if len(filas) > 1:
            raise HTTPException(500, "Hay varias barberías activas: define BARBERIA_ID.")
        fila = filas[0] if filas else None
    if fila is None:
        raise HTTPException(503, "La barbería no está disponible por ahora.")
    return fila


MAX_SERVICIOS = 6

SQL_LINEAS = ("coalesce((select jsonb_agg(jsonb_build_object('id_servicio', cs.id_servicio, 'nombre', cs.nombre, "
              "'duracion_minutos', cs.duracion_minutos, 'precio', cs.precio, 'precio_min', cs.precio_min, "
              "'precio_max', cs.precio_max, 'es_extra', cs.es_extra, "
              "'incluye', coalesce((select jsonb_agg(p.nombre order by p.nombre) from servicio_combo_item i "
              "join servicio p on p.id_servicio = i.id_servicio where i.id_combo = cs.id_servicio), '[]'::jsonb), "
              "'agregado', to_char(cs.agregado_en at time zone b.zona_horaria, 'HH24:MI')) order by cs.orden) "
              "from cita_servicio cs where cs.id_cita = c.id_cita), '[]'::jsonb)")
# Rango de precio de la cita: suma de los rangos de sus líneas (el precio al público es referencial).
SQL_PMIN = "coalesce((select sum(cs.precio_min) from cita_servicio cs where cs.id_cita = c.id_cita), c.precio_final)"
SQL_PMAX = "coalesce((select sum(cs.precio_max) from cita_servicio cs where cs.id_cita = c.id_cita), c.precio_final)"
SQL_NOMBRES = ("(select string_agg(cs.nombre, ' + ' order by cs.orden) from cita_servicio cs "
               "where cs.id_cita = c.id_cita)")


async def resolver_servicios(conn: AsyncConnection, id_barberia: UUID, ids: list[UUID]) -> list[dict]:
    """Valida la lista de servicios que pide el cliente y la devuelve en el mismo orden.

    Reglas: entre 1 y 6, sin repetir, todos activos; "Otro / personalizado" va solo; un combo no
    se pide junto a algo que ya incluye.
    """
    if not ids:
        raise HTTPException(422, "Elige al menos un servicio.")
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "No repitas servicios.")
    if len(ids) > MAX_SERVICIOS:
        raise HTTPException(422, f"Puedes elegir hasta {MAX_SERVICIOS} servicios.")
    cur = await conn.execute(
        "select id_servicio, nombre, duracion_minutos, precio_actual, precio_min, precio_max, es_personalizado, es_combo "
        "from servicio where id_servicio = any(%s) and id_barberia = %s and activo and not es_simulacion_ia",
        (ids, id_barberia))      # la simulación con IA solo la suma el barbero, no se reserva
    filas = {f["id_servicio"]: f for f in await cur.fetchall()}
    if len(filas) != len(ids):
        raise HTTPException(422, "Ese servicio ya no está disponible.")
    lista = [filas[i] for i in ids]
    if len(lista) > 1 and any(x["es_personalizado"] for x in lista):
        raise HTTPException(422, "«Otro / personalizado» no se combina con otros servicios.")
    combos = [x["id_servicio"] for x in lista if x["es_combo"]]
    if combos:
        cur = await conn.execute(
            "select i.id_combo, i.id_servicio, k.nombre as combo, c.nombre, c.activo "
            "from servicio_combo_item i join servicio k on k.id_servicio = i.id_combo "
            "join servicio c on c.id_servicio = i.id_servicio where i.id_combo = any(%s)", (combos,))
        elegidos, ocupados = set(ids), {}
        for it in await cur.fetchall():
            if not it["activo"]:
                raise HTTPException(422, "Ese servicio ya no está disponible.")
            if it["id_servicio"] in elegidos:
                raise HTTPException(422, f"«{it['combo']}» ya incluye «{it['nombre']}». Quita uno de los dos.")
            if ocupados.get(it["id_servicio"], it["id_combo"]) != it["id_combo"]:
                raise HTTPException(422, f"Dos de los combos elegidos incluyen «{it['nombre']}». Elige solo uno.")
            ocupados[it["id_servicio"]] = it["id_combo"]
    return lista


def totales(lista: list[dict]) -> tuple[int, "Decimal | int", bool]:
    """(duración total, precio total, precio por confirmar). El precio es el PROMEDIO de cada rango."""
    por_confirmar = any(x["es_personalizado"] for x in lista)
    return (sum(x["duracion_minutos"] for x in lista),
            0 if por_confirmar else sum(x["precio_actual"] for x in lista), por_confirmar)


async def guardar_lineas(conn: AsyncConnection, id_cita: UUID, lista: list[dict], precio_personalizado=None) -> None:
    await conn.execute("delete from cita_servicio where id_cita = %s", (id_cita,))
    for n, x in enumerate(lista, start=1):
        if x["es_personalizado"]:     # su precio no es un rango: lo confirma el barbero al atender
            precio = pmin = pmax = precio_personalizado or 0
        else:
            precio, pmin, pmax = x["precio_actual"], x["precio_min"], x["precio_max"]
        await conn.execute(
            "insert into cita_servicio (id_cita, id_servicio, orden, nombre, duracion_minutos, precio, "
            "precio_min, precio_max) values (%s,%s,%s,%s,%s,%s,%s,%s)",
            (id_cita, x["id_servicio"], n, x["nombre"], x["duracion_minutos"], precio, pmin, pmax))


def nombres(lista: list[dict]) -> str:
    return " + ".join(x["nombre"] for x in lista)


async def barbero_activo(conn: AsyncConnection, id_barberia: UUID, id_empleado: UUID) -> dict:
    cur = await conn.execute(
        "select id_empleado, nombres from empleado "
        "where id_empleado = %s and id_barberia = %s and activo and rol = 'BARBERO'",
        (id_empleado, id_barberia))
    fila = await cur.fetchone()
    if fila is None:
        raise HTTPException(422, "Ese barbero no está disponible.")
    return fila


async def validar_horario(
    conn: AsyncConnection,
    barberia: dict,
    id_empleado: UUID,
    inicio,
    duracion: int,
    excluir_cita: UUID | None = None,
) -> None:
    """El horario debe estar en la grilla libre del barbero (jornada, cierres,
    citas existentes y futuro) y dentro de la ventana de reserva."""
    s = get_settings()
    zona = barberia["zona_horaria"]
    dia = fecha_local(inicio, zona)
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (zona,))
    hoy = (await cur.fetchone())["hoy"]
    if dia > hoy + timedelta(days=s.dias_reserva_max):
        raise HTTPException(422, f"Solo puedes reservar hasta {s.dias_reserva_max} días adelante.")
    cur = await conn.execute(
        "select 1 from slots_disponibles(%s::uuid, %s::date, %s::int, %s::int, %s::uuid, false) "
        "where inicio = %s::timestamptz limit 1",
        (id_empleado, dia, duracion, s.paso_grilla_minutos, excluir_cita, inicio),
    )
    if await cur.fetchone() is None:
        raise HTTPException(409, MSG_HORARIO)


SQL_CITA = f"""
select c.id_cita, c.estado::text as estado, c.alias_cliente as para,
       c.descripcion_personalizada as nota,
       c.id_servicio, coalesce({SQL_NOMBRES}, s.nombre) as servicio,
       {SQL_LINEAS} as servicios,
       c.id_empleado, e.nombres as barbero,
       est.nombre as estilo, r.descripcion as ia_descripcion, coalesce(rest.nombre, r.nombre_corte) as ia_estilo,
       case when est.imagen is not null then
            '/estilos/' || est.id_estilo || '/imagen?v=' || floor(extract(epoch from est.imagen_fecha))::bigint
            when rim.id_imagen is not null then '/ia/imagenes/' || rim.id_imagen
            when rest.imagen is not null then
            '/estilos/' || rest.id_estilo || '/imagen?v=' || floor(extract(epoch from rest.imagen_fecha))::bigint
            end as estilo_imagen_url,
       c.precio_final as precio, {SQL_PMIN} as precio_min, {SQL_PMAX} as precio_max,
       c.duracion_aplicada_minutos as duracion_minutos,
       c.fecha_hora_inicio as inicio, c.fecha_hora_fin as fin,
       (c.fecha_hora_inicio at time zone b.zona_horaria)::date as fecha_local,
       to_char(c.fecha_hora_inicio at time zone b.zona_horaria, 'HH24:MI') as hora_inicio,
       to_char(c.fecha_hora_fin    at time zone b.zona_horaria, 'HH24:MI') as hora_fin,
       c.motivo_cancelacion,
       (c.estado = 'POR_ATENDER' and c.fecha_hora_inicio > now()) as puede_modificar,
       s.es_personalizado as personalizado, c.precio_por_confirmar,
       c.cancelada_por::text as cancelada_por
from cita c
join barberia b on b.id_barberia = c.id_barberia
join servicio s on s.id_servicio = c.id_servicio
join empleado e on e.id_empleado = c.id_empleado
left join estilo_corte est on est.id_estilo = c.id_estilo
left join recomendacion_ia r on r.id_recomendacion = c.id_recomendacion_ia
left join estilo_corte rest on rest.id_estilo = r.id_estilo
left join imagen_ia rim on rim.id_recomendacion = r.id_recomendacion and rim.tipo = 'GENERADA'
"""


async def obtener_cita(conn: AsyncConnection, id_cita: UUID, id_cliente: UUID) -> dict:
    cur = await conn.execute(
        SQL_CITA + " where c.id_cita = %s and c.id_cliente = %s", (id_cita, id_cliente))
    fila = await cur.fetchone()
    if fila is None:
        raise HTTPException(404, "No encontramos esa cita.")
    return fila


async def listar_citas(conn: AsyncConnection, id_cliente: UUID, proximas: bool) -> list[dict]:
    if proximas:   # de ahora en adelante (incluye canceladas recientes, en gris)
        filtro, orden = "c.fecha_hora_inicio >= now()", "c.fecha_hora_inicio asc"
    else:
        filtro, orden = "c.fecha_hora_inicio < now()", "c.fecha_hora_inicio desc"
    cur = await conn.execute(
        SQL_CITA + f" where c.id_cliente = %s and {filtro} order by {orden} limit 100",
        (id_cliente,))
    return await cur.fetchall()


async def avisos_cliente(conn: AsyncConnection, id_cliente: UUID) -> list[dict]:
    cur = await conn.execute(
        f"""select c.id_cita, coalesce({SQL_NOMBRES}, s.nombre) as servicio, e.nombres as barbero,
                  c.id_servicio, c.id_empleado, e.activo as barbero_disponible,
                  coalesce((select array_agg(cs.id_servicio order by cs.orden) from cita_servicio cs
                            where cs.id_cita = c.id_cita), array[c.id_servicio]) as ids_servicio,
                  c.alias_cliente as para, c.descripcion_personalizada as nota, c.id_estilo,
                  (c.fecha_hora_inicio at time zone b.zona_horaria)::date as fecha_local,
                  to_char(c.fecha_hora_inicio at time zone b.zona_horaria, 'HH24:MI') as hora_inicio,
                  coalesce(c.motivo_cancelacion,
                           'Tu cita fue cancelada. Elige otro barbero u otro horario.') as mensaje
           from cita c
           join barberia b on b.id_barberia = c.id_barberia
           join servicio s on s.id_servicio = c.id_servicio
           join empleado e on e.id_empleado = c.id_empleado
           where c.id_cliente = %s and c.estado = 'CANCELADA' and c.cancelada_por in ('EMPLEADO', 'SISTEMA')
             and c.fecha_cancelacion > now() - interval '7 days'
             and c.fecha_hora_inicio > now()
           order by c.fecha_cancelacion desc limit 20""", (id_cliente,))
    return await cur.fetchall()


async def avisos_extra(conn: AsyncConnection, id_cliente: UUID) -> list[dict]:
    """Avisos sin leer de servicios extra que el barbero agregó o quitó en citas que siguen por atender."""
    cur = await conn.execute(
        f"""select a.id_aviso, a.id_cita, a.tipo, a.servicio, a.duracion_minutos, a.precio_min, a.precio_max,
                  e.nombres as barbero,
                  (c.fecha_hora_inicio at time zone b.zona_horaria)::date as fecha_local,
                  to_char(c.fecha_hora_inicio at time zone b.zona_horaria, 'HH24:MI') as hora_inicio,
                  to_char(c.fecha_hora_fin    at time zone b.zona_horaria, 'HH24:MI') as hora_fin,
                  {SQL_PMIN} as precio_cita_min, {SQL_PMAX} as precio_cita_max
           from aviso_cliente a
           join cita c on c.id_cita = a.id_cita
           join barberia b on b.id_barberia = c.id_barberia
           join empleado e on e.id_empleado = c.id_empleado
           where a.id_cliente = %s and a.leido_en is null and c.estado = 'POR_ATENDER'
           order by a.fecha_creacion desc limit 20""", (id_cliente,))
    return await cur.fetchall()


async def marcar_aviso_extra(conn: AsyncConnection, id_cliente: UUID, id_aviso: UUID) -> None:
    await conn.execute(
        "update aviso_cliente set leido_en = now() where id_aviso = %s and id_cliente = %s and leido_en is null",
        (id_aviso, id_cliente))


def _quien(cliente: dict, para: str | None) -> str:
    return para or cliente.get("nombres") or "Cliente"


# Crear
async def crear_cita(conn: AsyncConnection, cliente: dict, d: CitaCrear) -> dict:
    bar = await barberia_activa(conn)
    lista = await resolver_servicios(conn, bar["id_barberia"], d.servicios)
    srv = lista[0]                                  # el principal (el primero que eligió)
    duracion, precio, por_confirmar = totales(lista)
    emp = await barbero_activo(conn, bar["id_barberia"], d.id_empleado)

    if d.id_estilo and d.id_recomendacion_ia:
        raise HTTPException(422, "Elige un tipo de corte o una recomendación de IA, no ambos.")
    if d.id_estilo:
        cur = await conn.execute(
            "select 1 from estilo_corte where id_estilo = %s and id_barberia = %s and activo",
            (d.id_estilo, bar["id_barberia"]))
        if await cur.fetchone() is None:
            raise HTTPException(422, "Ese tipo de corte no está disponible.")
    if d.id_recomendacion_ia:
        cur = await conn.execute(
            "select 1 from recomendacion_ia where id_recomendacion = %s and id_cliente = %s",
            (d.id_recomendacion_ia, cliente["id_cliente"]))
        if await cur.fetchone() is None:
            raise HTTPException(422, "Esa recomendación no está disponible.")

    if srv["es_personalizado"] and not d.nota:
        raise HTTPException(422, "Cuéntanos qué quieres que te hagamos.")

    await validar_horario(conn, bar, emp["id_empleado"], d.inicio, duracion)
    fin = d.inicio + timedelta(minutes=duracion)
    await validar_sin_cruce(conn, cliente["id_cliente"], d.alias_cliente, d.inicio, fin)

    # El barbero necesita al menos un medio para contactar al cliente.
    contacto = normalizar_telefono(d.telefono_contacto) if d.telefono_contacto else cliente["telefono"]
    correo = cliente.get("correo")
    # Servicio personalizado: el precio lo define el barbero al atender (queda "por confirmar").
    try:
        cur = await conn.execute(
            """insert into cita
                 (id_barberia, id_cliente, alias_cliente, telefono_contacto, correo_contacto,
                  id_empleado, id_servicio, id_estilo, id_recomendacion_ia, fecha_hora_inicio,
                  fecha_hora_fin, duracion_aplicada_minutos, precio_final, precio_por_confirmar,
                  descripcion_personalizada)
               values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               returning id_cita""",
            (bar["id_barberia"], cliente["id_cliente"], d.alias_cliente, contacto, correo,
             emp["id_empleado"], srv["id_servicio"], d.id_estilo, d.id_recomendacion_ia,
             d.inicio, fin, duracion, precio, por_confirmar, d.nota))
    except errors.ExclusionViolation:
        # Otra reserva ganó la carrera por el mismo horario.
        raise HTTPException(409, MSG_HORARIO) from None
    id_cita = (await cur.fetchone())["id_cita"]
    await guardar_lineas(conn, id_cita, lista)

    nuevos = {
        "inicio": d.inicio.isoformat(), "id_empleado": str(emp["id_empleado"]),
        "id_servicio": str(srv["id_servicio"]), "ids_servicio": [str(x["id_servicio"]) for x in lista],
        "duracion_minutos": duracion, "precio": str(precio), "precio_por_confirmar": por_confirmar,
    }
    await eventos.historial(conn, id_cita=id_cita, tipo_evento="CREACION",
                            id_cliente=cliente["id_cliente"], nuevos=nuevos)
    await eventos.auditoria(conn, id_barberia=bar["id_barberia"], id_cliente=cliente["id_cliente"],
                            accion="CITA_CREADA", id_registro=id_cita, nuevos=nuevos)
    await eventos.avisar_empleado(
        conn, id_empleado=emp["id_empleado"], id_cita=id_cita, tipo="NUEVA_CITA",
        titulo="Nueva cita",
        detalle=f"{_quien(cliente, d.alias_cliente)} · {nombres(lista)} · "
                f"{etiqueta_corta(d.inicio, bar['zona_horaria'])}")
    return await obtener_cita(conn, id_cita, cliente["id_cliente"])


# Reprogramar / cancelar
async def _cita_modificable(conn: AsyncConnection, id_cita: UUID, id_cliente: UUID, accion: str) -> dict:
    cur = await conn.execute(
        "select c.*, (c.fecha_hora_inicio > now()) as futura from cita c "
        "where c.id_cita = %s and c.id_cliente = %s for update", (id_cita, id_cliente))
    cita = await cur.fetchone()
    if cita is None:
        raise HTTPException(404, "No encontramos esa cita.")
    if cita["estado"] != "POR_ATENDER":
        raise HTTPException(409, f"Solo puedes {accion} citas por atender.")
    if not cita["futura"]:
        raise HTTPException(409, f"Solo puedes {accion} citas futuras.")
    return cita


async def reprogramar_cita(conn: AsyncConnection, cliente: dict, id_cita: UUID,
                           d: CitaReprogramar) -> dict:
    bar = await barberia_activa(conn)
    zona = bar["zona_horaria"]
    antes = await _cita_modificable(conn, id_cita, cliente["id_cliente"], "reprogramar")

    id_emp = d.id_empleado or antes["id_empleado"]
    # Los servicios de la cita se mantienen (o se cambia por uno solo si el cliente lo pide).
    if d.id_servicio:
        ids = [d.id_servicio]
    else:
        cur = await conn.execute("select id_servicio from cita_servicio where id_cita = %s order by orden", (id_cita,))
        ids = [f["id_servicio"] for f in await cur.fetchall()] or [antes["id_servicio"]]
    # La duración y el precio se recalculan con los valores vigentes (regla 3.3).
    lista = await resolver_servicios(conn, bar["id_barberia"], ids)
    srv = lista[0]
    duracion, precio, por_confirmar = totales(lista)
    emp = await barbero_activo(conn, bar["id_barberia"], id_emp)

    cur = await conn.execute("select id_servicio from cita_servicio where id_cita = %s", (id_cita,))
    antes_ids = {f["id_servicio"] for f in await cur.fetchall()} or {antes["id_servicio"]}
    if (d.inicio == antes["fecha_hora_inicio"] and emp["id_empleado"] == antes["id_empleado"]
            and {x["id_servicio"] for x in lista} == antes_ids):
        raise HTTPException(422, "Elige un horario o un barbero distinto al actual.")

    # Precio: si sigue siendo el servicio personalizado se conserva el que ya tenía
    # (el barbero pudo haberlo confirmado). Los demás se recalculan con el precio vigente.
    if srv["es_personalizado"]:
        if srv["id_servicio"] in antes_ids:
            precio, por_confirmar = antes["precio_final"], antes["precio_por_confirmar"]
        else:
            if not (antes["descripcion_personalizada"] or "").strip():
                raise HTTPException(422, "Cuéntanos qué quieres que te hagamos.")
            precio, por_confirmar = 0, True

    # excluir_cita: la cita no se bloquea a sí misma (p. ej. mover un combo 30 min).
    await validar_horario(conn, bar, emp["id_empleado"], d.inicio, duracion, excluir_cita=id_cita)
    fin = d.inicio + timedelta(minutes=duracion)
    await validar_sin_cruce(conn, cliente["id_cliente"], antes["alias_cliente"], d.inicio, fin, excluir_cita=id_cita)

    anteriores = {
        "inicio": antes["fecha_hora_inicio"].isoformat(), "id_empleado": str(antes["id_empleado"]),
        "id_servicio": str(antes["id_servicio"]),
        "duracion_minutos": antes["duracion_aplicada_minutos"], "precio": str(antes["precio_final"]),
    }
    nuevos = {
        "inicio": d.inicio.isoformat(), "id_empleado": str(emp["id_empleado"]),
        "id_servicio": str(srv["id_servicio"]), "ids_servicio": [str(x["id_servicio"]) for x in lista],
        "duracion_minutos": duracion, "precio": str(precio),
    }
    try:
        await conn.execute(
            """update cita set id_empleado = %s, id_servicio = %s, fecha_hora_inicio = %s,
                      fecha_hora_fin = %s, duracion_aplicada_minutos = %s, precio_final = %s,
                      precio_por_confirmar = %s
               where id_cita = %s""",
            (emp["id_empleado"], srv["id_servicio"], d.inicio, fin, duracion, precio, por_confirmar, id_cita))
    except errors.ExclusionViolation:
        raise HTTPException(409, MSG_HORARIO) from None
    await guardar_lineas(conn, id_cita, lista, precio_personalizado=precio)

    await eventos.historial(conn, id_cita=id_cita, tipo_evento="REPROGRAMACION",
                            id_cliente=cliente["id_cliente"], anteriores=anteriores, nuevos=nuevos)
    await eventos.auditoria(conn, id_barberia=bar["id_barberia"], id_cliente=cliente["id_cliente"],
                            accion="CITA_REPROGRAMADA", id_registro=id_cita,
                            anteriores=anteriores, nuevos=nuevos)

    quien = _quien(cliente, antes["alias_cliente"])
    ini_ant = antes["fecha_hora_inicio"]
    if emp["id_empleado"] != antes["id_empleado"]:
        # Cambió de barbero: el anterior libera el horario y el nuevo recibe la cita.
        await eventos.avisar_empleado(
            conn, id_empleado=antes["id_empleado"], id_cita=id_cita, tipo="CITA_CANCELADA",
            titulo="Cita reasignada",
            detalle=f"{quien} · {etiqueta_corta(ini_ant, zona)} liberado")
        await eventos.avisar_empleado(
            conn, id_empleado=emp["id_empleado"], id_cita=id_cita, tipo="NUEVA_CITA",
            titulo="Nueva cita",
            detalle=f"{quien} · {nombres(lista)} · {etiqueta_corta(d.inicio, zona)}")
    else:
        if fecha_local(ini_ant, zona) == fecha_local(d.inicio, zona):
            cambio = f"de {hhmm(ini_ant, zona)} a {hhmm(d.inicio, zona)}"
        else:
            cambio = f"de {etiqueta_corta(ini_ant, zona)} a {etiqueta_corta(d.inicio, zona)}"
        await eventos.avisar_empleado(
            conn, id_empleado=emp["id_empleado"], id_cita=id_cita, tipo="CITA_REPROGRAMADA",
            titulo="Cita reprogramada", detalle=f"{quien} · {cambio}")
    return await obtener_cita(conn, id_cita, cliente["id_cliente"])


async def cancelar_cita(conn: AsyncConnection, cliente: dict, id_cita: UUID,
                        motivo: str | None) -> dict:
    bar = await barberia_activa(conn)
    zona = bar["zona_horaria"]
    antes = await _cita_modificable(conn, id_cita, cliente["id_cliente"], "cancelar")

    await conn.execute(
        "update cita set estado = 'CANCELADA', cancelada_por = 'CLIENTE', motivo_cancelacion = %s "
        "where id_cita = %s", (motivo, id_cita))     # el trigger fija fecha_cancelacion

    await eventos.historial(
        conn, id_cita=id_cita, tipo_evento="CANCELACION", id_cliente=cliente["id_cliente"],
        anteriores={"estado": "POR_ATENDER"}, nuevos={"estado": "CANCELADA"}, motivo=motivo)
    await eventos.auditoria(
        conn, id_barberia=bar["id_barberia"], id_cliente=cliente["id_cliente"],
        accion="CITA_CANCELADA", id_registro=id_cita,
        anteriores={"estado": "POR_ATENDER"}, nuevos={"estado": "CANCELADA"}, motivo=motivo)
    await eventos.avisar_empleado(
        conn, id_empleado=antes["id_empleado"], id_cita=id_cita, tipo="CITA_CANCELADA",
        titulo="Cita cancelada",
        detalle=f"{_quien(cliente, antes['alias_cliente'])} · "
                f"{etiqueta_corta(antes['fecha_hora_inicio'], zona)} liberado")
    return await obtener_cita(conn, id_cita, cliente["id_cliente"])
