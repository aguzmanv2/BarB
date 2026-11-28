"""Lo que hace el barbero con sus citas: ver la agenda, atender, agregar extras, marcar no asistió y cancelar.

El jefe puede ver y gestionar las de cualquier barbero; el barbero solo las suyas.
Todo deja historial y auditoría en la misma transacción que el cambio.
"""
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from psycopg import AsyncConnection, errors

from ..esquemas import AtenderIn
from ..fechas import etiqueta_corta, hhmm
from . import eventos
from . import ia as ia_svc
from .citas import MAX_SERVICIOS, SQL_LINEAS, SQL_NOMBRES, SQL_PMAX, SQL_PMIN, barberia_activa

# Mensaje fijo: el barbero no escribe motivos; el cliente siempre ve el mismo texto claro.
MSG_CANCELA_BARBERO = "Tu barbero no está disponible por el momento. Elige otro barbero u otro horario."
# Cuando cancela el jefe desde la agenda, el cliente ve que fue la barbería (no que el barbero no esté).
MSG_CANCELA_JEFE = "La barbería canceló tu cita. Elige otro barbero u otro horario."

SQL_PERSONAL = f"""
select c.id_cita, c.estado::text as estado,
       coalesce(c.alias_cliente,
                nullif(trim(coalesce(cl.nombres,'') || ' ' || coalesce(cl.apellidos,'')), ''),
                split_part(coalesce(cl.correo, 'Cliente'), '@', 1)) as cliente,
       (c.alias_cliente is not null and coalesce(cl.correo, '') <> 'mostrador@barb.local') as es_para_otro,
       coalesce(c.telefono_contacto, c.correo_contacto) as contacto,
       c.descripcion_personalizada as nota,
       c.id_servicio, coalesce({SQL_NOMBRES}, s.nombre) as servicio,
       {SQL_LINEAS} as servicios,
       c.id_empleado, e.nombres as barbero,
       est.nombre as estilo, r.descripcion as ia_descripcion, coalesce(rest.nombre, r.nombre_corte) as ia_estilo,
       case when rim.id_imagen is not null then '/ia/imagenes/' || rim.id_imagen
            when rest.imagen is not null then '/estilos/' || rest.id_estilo || '/imagen?v=' ||
            floor(extract(epoch from rest.imagen_fecha))::bigint end as ia_imagen_url,
       case when est.imagen is not null then '/estilos/' || est.id_estilo || '/imagen?v=' ||
            floor(extract(epoch from est.imagen_fecha))::bigint end as estilo_imagen_url,
       c.precio_final as precio, {SQL_PMIN} as precio_min, {SQL_PMAX} as precio_max, c.precio_por_confirmar,
       s.es_personalizado as personalizado, c.metodo_pago::text as metodo_pago,
       c.duracion_aplicada_minutos as duracion_minutos,
       c.fecha_hora_inicio as inicio, c.fecha_hora_fin as fin,
       (c.fecha_hora_inicio at time zone b.zona_horaria)::date as fecha_local,
       to_char(c.fecha_hora_inicio at time zone b.zona_horaria, 'HH24:MI') as hora_inicio,
       to_char(c.fecha_hora_fin    at time zone b.zona_horaria, 'HH24:MI') as hora_fin,
       c.motivo_cancelacion, c.cancelada_por::text as cancelada_por,
       (c.estado = 'POR_ATENDER' and c.fecha_hora_inicio > now()) as puede_cancelar,
       (c.estado = 'POR_ATENDER'
          and (c.fecha_hora_inicio at time zone b.zona_horaria)::date
              <= (now() at time zone b.zona_horaria)::date) as puede_atender,
       (c.estado = 'POR_ATENDER' and c.fecha_hora_inicio <= now()) as puede_no_asistio,
       (c.estado = 'POR_ATENDER' and not s.es_personalizado
          and (c.fecha_hora_inicio at time zone b.zona_horaria)::date
              <= (now() at time zone b.zona_horaria)::date) as puede_extra
from cita c
join barberia b on b.id_barberia = c.id_barberia
join cliente cl on cl.id_cliente = c.id_cliente
join servicio s on s.id_servicio = c.id_servicio
join empleado e on e.id_empleado = c.id_empleado
left join estilo_corte est on est.id_estilo = c.id_estilo
left join recomendacion_ia r on r.id_recomendacion = c.id_recomendacion_ia
left join estilo_corte rest on rest.id_estilo = r.id_estilo
left join imagen_ia rim on rim.id_recomendacion = r.id_recomendacion and rim.tipo = 'GENERADA'
"""


def _empleado_objetivo(empleado: dict, id_empleado: UUID | None) -> UUID:
    if empleado["rol"] == "BARBERO":
        if id_empleado and id_empleado != empleado["id_empleado"]:
            raise HTTPException(403, "Solo puedes ver tu propia agenda.")
        return empleado["id_empleado"]
    if id_empleado is None:
        raise HTTPException(422, "Elige de qué barbero quieres ver la agenda.")
    return id_empleado


async def agenda(conn: AsyncConnection, empleado: dict, fecha: date | None,
                 id_empleado: UUID | None) -> dict:
    bar = await barberia_activa(conn)
    objetivo = _empleado_objetivo(empleado, id_empleado)
    cur = await conn.execute(
        "select nombres from empleado where id_empleado = %s and id_barberia = %s and rol = 'BARBERO'",
        (objetivo, bar["id_barberia"]))
    barbero = await cur.fetchone()
    if barbero is None:
        raise HTTPException(404, "No encontramos a ese barbero.")

    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (bar["zona_horaria"],))
    hoy = (await cur.fetchone())["hoy"]
    dia = fecha or hoy

    cur = await conn.execute(
        SQL_PERSONAL + " where c.id_empleado = %s and c.id_barberia = %s "
        "and (c.fecha_hora_inicio at time zone b.zona_horaria)::date = %s "
        "order by c.fecha_hora_inicio, c.estado = 'CANCELADA'",
        (objetivo, bar["id_barberia"], dia))
    citas = await cur.fetchall()

    cerrado = None
    cur = await conn.execute(
        "select 1 from dia_no_laborable where id_barberia = %s and fecha = %s", (bar["id_barberia"], dia))
    if await cur.fetchone():
        cerrado = "Hoy la barbería no atiende." if dia == hoy else "La barbería no atiende ese día."
    else:
        cur = await conn.execute("select 1 from horario_del_dia(%s, %s::date) limit 1", (objetivo, dia))
        if await cur.fetchone() is None:
            cerrado = "No trabajas este día." if empleado["rol"] == "BARBERO" else "Ese barbero no trabaja ese día."

    def cuenta(est: str) -> int:
        return sum(1 for c in citas if c["estado"] == est)

    return {
        "fecha": dia, "es_hoy": dia == hoy, "id_empleado": objetivo, "barbero": barbero["nombres"],
        "cerrado": cerrado,
        "resumen": {
            "total": len(citas) - cuenta("CANCELADA"),
            "por_atender": cuenta("POR_ATENDER"), "atendidas": cuenta("ATENDIDO"),
            "no_asistio": cuenta("NO_ASISTIO"), "canceladas": cuenta("CANCELADA"),
            "ingresos": sum((c["precio"] for c in citas if c["estado"] == "ATENDIDO"), Decimal("0")),
        },
        "citas": citas,
    }


def _solo_barbero(empleado: dict, que: str) -> None:
    """El jefe ve las citas y puede cancelarlas, pero atender, cobrar y agregar extras lo hace el barbero."""
    if empleado["rol"] != "BARBERO":
        raise HTTPException(403, f"{que} lo hace el barbero de la cita.")


async def _bloquear(conn: AsyncConnection, empleado: dict, id_cita: UUID) -> dict:
    """Trae la cita con candado. Un barbero solo alcanza las suyas (para él no existen las demás)."""
    cur = await conn.execute(
        "select id_cita, id_barberia, id_empleado, id_cliente, estado::text as estado, "
        "precio_final, precio_por_confirmar from cita where id_cita = %s and id_barberia = %s for update",
        (id_cita, empleado["id_barberia"]))
    cita = await cur.fetchone()
    if cita is None or (empleado["rol"] == "BARBERO" and cita["id_empleado"] != empleado["id_empleado"]):
        raise HTTPException(404, "No encontramos esa cita.")
    return cita


# Hasta dónde puede crecer una cita: la siguiente cita del barbero o el fin de su horario ese día.
SQL_LIBRE = """
select c.fecha_hora_fin as fin, b.zona_horaria as zona,
       (select min(ci.fecha_hora_inicio) from cita ci
        where ci.id_empleado = c.id_empleado and ci.estado <> 'CANCELADA' and ci.id_cita <> c.id_cita
          and ci.fecha_hora_inicio >= c.fecha_hora_fin) as siguiente,
       (select ((c.fecha_hora_inicio at time zone b.zona_horaria)::date + h.hora_fin) at time zone b.zona_horaria
        from horario_del_dia(c.id_empleado, (c.fecha_hora_inicio at time zone b.zona_horaria)::date) h
        where (c.fecha_hora_inicio at time zone b.zona_horaria)::time >= h.hora_inicio
          and (c.fecha_hora_inicio at time zone b.zona_horaria)::time <  h.hora_fin) as jornada
from cita c join barberia b on b.id_barberia = c.id_barberia
where c.id_cita = %s
"""


async def _libre(conn: AsyncConnection, id_cita: UUID) -> tuple[int, str, str]:
    """(minutos libres, hora límite HH:MM, 'CITA' o 'JORNADA'). Fuera del horario no hay tiempo libre."""
    cur = await conn.execute(SQL_LIBRE, (id_cita,))
    f = await cur.fetchone()
    if f["jornada"] is None:
        hasta, tipo = f["fin"], "JORNADA"
    elif f["siguiente"] is not None and f["siguiente"] <= f["jornada"]:
        hasta, tipo = f["siguiente"], "CITA"
    else:
        hasta, tipo = f["jornada"], "JORNADA"
    minutos = max(0, int((hasta - f["fin"]).total_seconds() // 60))
    return minutos, hhmm(hasta, f["zona"]), tipo


async def _vigente(conn: AsyncConnection, id_cita: UUID) -> dict:
    cur = await conn.execute(SQL_PERSONAL + " where c.id_cita = %s", (id_cita,))
    fila = await cur.fetchone()
    if fila["puede_extra"]:
        fila["libre_minutos"], fila["libre_hasta"], fila["libre_tipo"] = await _libre(conn, id_cita)
    return fila


async def detalle(conn: AsyncConnection, empleado: dict, id_cita: UUID) -> dict:
    await _bloquear(conn, empleado, id_cita)
    return await _vigente(conn, id_cita)


async def atender(conn: AsyncConnection, empleado: dict, id_cita: UUID, datos: AtenderIn) -> dict:
    _solo_barbero(empleado, "Marcar la cita como atendida")
    cita = await _bloquear(conn, empleado, id_cita)
    actual = await _vigente(conn, id_cita)
    if cita["estado"] != "POR_ATENDER":
        raise HTTPException(409, "Esta cita ya no está por atender.")
    if not actual["puede_atender"]:
        raise HTTPException(409, "Todavía no puedes marcar esta cita como atendida: es de un día posterior.")

    if cita["precio_por_confirmar"]:
        if datos.precio is None or datos.precio <= 0:
            raise HTTPException(422, "Indica el precio final del servicio personalizado.")
        precio, por_confirmar = datos.precio, False
    else:
        # El barbero cobra lo que quiera DENTRO del rango sumado de la cita (servicios + extras); sin motivos.
        pmin, pmax = actual["precio_min"], actual["precio_max"]
        precio = datos.precio if datos.precio is not None else cita["precio_final"]
        if not pmin <= precio <= pmax:
            raise HTTPException(422, f"El monto debe estar entre ${pmin:.2f} y ${pmax:.2f}.")
        por_confirmar = False

    await conn.execute(
        "update cita set estado = 'ATENDIDO', metodo_pago = 'EFECTIVO', precio_final = %s, "
        "precio_por_confirmar = %s where id_cita = %s",
        (precio, por_confirmar, id_cita))
    if cita["precio_por_confirmar"]:      # el personalizado va solo: su línea toma el precio confirmado
        await conn.execute("update cita_servicio set precio = %s, precio_min = %s, precio_max = %s where id_cita = %s",
                           (precio, precio, precio, id_cita))
    else:
        await _repartir(conn, id_cita, precio)
    anteriores = {"estado": "POR_ATENDER", "precio": str(cita["precio_final"])}
    nuevos = {"estado": "ATENDIDO", "metodo_pago": "EFECTIVO", "precio": str(precio)}
    await eventos.historial(conn, id_cita=id_cita, tipo_evento="CAMBIO_ESTADO",
                            id_empleado=empleado["id_empleado"], anteriores=anteriores, nuevos=nuevos)
    await eventos.auditoria(conn, id_barberia=cita["id_barberia"], id_empleado=empleado["id_empleado"],
                            accion="CITA_ATENDIDA", id_registro=id_cita,
                            anteriores=anteriores, nuevos=nuevos)
    return await _vigente(conn, id_cita)


async def _repartir(conn: AsyncConnection, id_cita: UUID, total: Decimal) -> None:
    """Lo cobrado se reparte entre las líneas en proporción a su promedio, así los reportes por servicio
    suman lo mismo que los ingresos. La última línea absorbe el centavo que sobre o falte."""
    cur = await conn.execute("select id_servicio, precio from cita_servicio where id_cita = %s order by orden", (id_cita,))
    lineas = await cur.fetchall()
    base = sum((x["precio"] for x in lineas), Decimal("0"))
    if not lineas or base == 0 or base == total:
        return
    acumulado = Decimal("0")
    for n, x in enumerate(lineas):
        nuevo = total - acumulado if n == len(lineas) - 1 else (total * x["precio"] / base).quantize(Decimal("0.01"))
        acumulado += nuevo
        await conn.execute("update cita_servicio set precio = %s where id_cita = %s and id_servicio = %s",
                           (nuevo, id_cita, x["id_servicio"]))


# Servicios extra
def _exigir_extra(cita: dict, actual: dict) -> None:
    if cita["estado"] != "POR_ATENDER":
        raise HTTPException(409, "Esta cita ya no está por atender.")
    if actual["personalizado"]:
        raise HTTPException(422, "A «Otro / personalizado» no se le agregan extras: su precio lo defines al atender.")
    if not actual["puede_extra"]:
        raise HTTPException(409, "Todavía no puedes agregar extras: la cita es de un día posterior.")


async def _candidatos(conn: AsyncConnection, id_barberia: UUID, id_cita: UUID) -> list[dict]:
    """Servicios del catálogo del jefe que sirven como extra: activos, sueltos, que no estén ya en la cita
    (ni dentro de un combo de la cita) y que no sean la simulación con IA (esa la suma la propia IA)."""
    cur = await conn.execute(
        """select s.id_servicio, s.nombre, s.duracion_minutos, s.precio_actual, s.precio_min, s.precio_max
           from servicio s
           where s.id_barberia = %s and s.activo and not s.es_combo and not s.es_personalizado
             and not s.es_simulacion_ia
             and s.id_servicio not in (select id_servicio from cita_servicio where id_cita = %s)
             and s.id_servicio not in (select i.id_servicio from servicio_combo_item i
                                       join cita_servicio cs on cs.id_servicio = i.id_combo where cs.id_cita = %s)
           order by s.nombre""", (id_barberia, id_cita, id_cita))
    return await cur.fetchall()


async def extras_disponibles(conn: AsyncConnection, empleado: dict, id_cita: UUID) -> dict:
    _solo_barbero(empleado, "Agregar servicios extra")
    cita = await _bloquear(conn, empleado, id_cita)
    actual = await _vigente(conn, id_cita)
    _exigir_extra(cita, actual)
    libre = actual["libre_minutos"]
    return {
        "libre_minutos": libre, "libre_hasta": actual["libre_hasta"], "libre_tipo": actual["libre_tipo"],
        "opciones": [{**x, "cabe": x["duracion_minutos"] <= libre}
                     for x in await _candidatos(conn, cita["id_barberia"], id_cita)],
    }


async def _sumar_extra(conn: AsyncConnection, empleado: dict, cita: dict, srv: dict) -> None:
    """Agrega la línea, alarga la cita y suma el rango. Deja historial, auditoría y el aviso al cliente."""
    cur = await conn.execute("select coalesce(max(orden), 0) + 1 as n from cita_servicio where id_cita = %s",
                             (cita["id_cita"],))
    orden = (await cur.fetchone())["n"]
    dur = srv["duracion_minutos"]
    try:
        await conn.execute(
            "update cita set duracion_aplicada_minutos = duracion_aplicada_minutos + %s, "
            "fecha_hora_fin = fecha_hora_fin + make_interval(mins => %s), precio_final = precio_final + %s "
            "where id_cita = %s", (dur, dur, srv["precio_actual"], cita["id_cita"]))
    except errors.ExclusionViolation:        # otra cita ocupó ese tiempo justo ahora
        raise HTTPException(409, f"No alcanza el tiempo para «{srv['nombre']}».") from None
    await conn.execute(
        "insert into cita_servicio (id_cita, id_servicio, orden, nombre, duracion_minutos, precio, precio_min, "
        "precio_max, es_extra, agregado_en, agregado_por) values (%s,%s,%s,%s,%s,%s,%s,%s,true,clock_timestamp(),%s)",
        (cita["id_cita"], srv["id_servicio"], orden, srv["nombre"], dur, srv["precio_actual"],
         srv["precio_min"], srv["precio_max"], empleado["id_empleado"]))
    nuevos = {"extra": srv["nombre"], "id_servicio": str(srv["id_servicio"]), "duracion_minutos": dur,
              "precio_min": str(srv["precio_min"]), "precio_max": str(srv["precio_max"])}
    await eventos.historial(conn, id_cita=cita["id_cita"], tipo_evento="CAMBIO_SERVICIO",
                            id_empleado=empleado["id_empleado"], nuevos=nuevos)
    await eventos.auditoria(conn, id_barberia=cita["id_barberia"], id_empleado=empleado["id_empleado"],
                            accion="EXTRA_AGREGADO", id_registro=cita["id_cita"], nuevos=nuevos)
    await conn.execute(
        "insert into aviso_cliente (id_cliente, id_cita, id_servicio, tipo, servicio, duracion_minutos, precio_min, "
        "precio_max) values (%s,%s,%s,'EXTRA_AGREGADO',%s,%s,%s,%s)",
        (cita["id_cliente"], cita["id_cita"], srv["id_servicio"], srv["nombre"], dur,
         srv["precio_min"], srv["precio_max"]))


async def agregar_extra(conn: AsyncConnection, empleado: dict, id_cita: UUID, id_servicio: UUID) -> dict:
    _solo_barbero(empleado, "Agregar servicios extra")
    cita = await _bloquear(conn, empleado, id_cita)
    actual = await _vigente(conn, id_cita)
    _exigir_extra(cita, actual)
    if len(actual["servicios"]) >= MAX_SERVICIOS:
        raise HTTPException(422, f"Una cita lleva hasta {MAX_SERVICIOS} servicios.")
    srv = next((x for x in await _candidatos(conn, cita["id_barberia"], id_cita)
                if x["id_servicio"] == id_servicio), None)
    if srv is None:
        raise HTTPException(422, "Ese servicio ya está en la cita o no está disponible como extra.")
    if srv["duracion_minutos"] > actual["libre_minutos"]:
        raise HTTPException(409, f"No alcanza el tiempo: «{srv['nombre']}» dura {srv['duracion_minutos']} min "
                                 f"y te quedan {actual['libre_minutos']}.")
    await _sumar_extra(conn, empleado, cita, srv)
    return await _vigente(conn, id_cita)


async def quitar_extra(conn: AsyncConnection, empleado: dict, id_cita: UUID, id_servicio: UUID) -> dict:
    _solo_barbero(empleado, "Quitar servicios extra")
    cita = await _bloquear(conn, empleado, id_cita)
    if cita["estado"] != "POR_ATENDER":
        raise HTTPException(409, "Esta cita ya no está por atender.")
    cur = await conn.execute(
        "select * from cita_servicio where id_cita = %s and id_servicio = %s and es_extra", (id_cita, id_servicio))
    linea = await cur.fetchone()
    if linea is None:
        raise HTTPException(404, "Ese servicio no es un extra de esta cita.")
    await conn.execute("delete from cita_servicio where id_cita = %s and id_servicio = %s", (id_cita, id_servicio))
    await conn.execute(
        "update cita set duracion_aplicada_minutos = duracion_aplicada_minutos - %s, "
        "fecha_hora_fin = fecha_hora_fin - make_interval(mins => %s), precio_final = precio_final - %s "
        "where id_cita = %s", (linea["duracion_minutos"], linea["duracion_minutos"], linea["precio"], id_cita))
    anteriores = {"extra": linea["nombre"], "id_servicio": str(id_servicio), "duracion_minutos": linea["duracion_minutos"]}
    await eventos.historial(conn, id_cita=id_cita, tipo_evento="CAMBIO_SERVICIO",
                            id_empleado=empleado["id_empleado"], anteriores=anteriores)
    await eventos.auditoria(conn, id_barberia=cita["id_barberia"], id_empleado=empleado["id_empleado"],
                            accion="EXTRA_QUITADO", id_registro=id_cita, anteriores=anteriores)
    # Si el cliente aún no vio el aviso de que se agregó, ese aviso se borra (no le llega ir y volver).
    cur = await conn.execute(
        "delete from aviso_cliente where id_cita = %s and id_servicio = %s and tipo = 'EXTRA_AGREGADO' "
        "and leido_en is null", (id_cita, id_servicio))
    if cur.rowcount == 0:
        await conn.execute(
            "insert into aviso_cliente (id_cliente, id_cita, id_servicio, tipo, servicio, duracion_minutos, "
            "precio_min, precio_max) values (%s,%s,%s,'EXTRA_QUITADO',%s,%s,%s,%s)",
            (cita["id_cliente"], id_cita, id_servicio, linea["nombre"], linea["duracion_minutos"],
             linea["precio_min"], linea["precio_max"]))
    return await _vigente(conn, id_cita)


# Estilo IA del barbero
async def ia_info(conn: AsyncConnection, empleado: dict) -> dict:
    cur = await conn.execute(
        "select nombre, precio_min, precio_max from servicio "
        "where id_barberia = %s and es_simulacion_ia and activo", (empleado["id_barberia"],))
    fila = await cur.fetchone()
    return {"costo": fila if fila and fila["precio_max"] > 0 else None}


async def _cita_de_hoy(conn: AsyncConnection, empleado: dict, id_cita: UUID) -> tuple[dict, dict]:
    """Valida que el barbero pueda trabajar Estilo IA con esta cita: suya, por atender y de hoy."""
    if empleado["rol"] != "BARBERO":
        raise HTTPException(403, "Estilo IA es para los barberos.")
    cita = await _bloquear(conn, empleado, id_cita)
    actual = await _vigente(conn, id_cita)
    if cita["estado"] != "POR_ATENDER":
        raise HTTPException(409, "Esta cita ya no está por atender.")
    bar = await barberia_activa(conn)
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (bar["zona_horaria"],))
    if actual["fecha_local"] != (await cur.fetchone())["hoy"]:
        raise HTTPException(422, "Solo puedes generar para clientes con cita hoy.")
    return cita, actual


async def ia_analizar(conn: AsyncConnection, empleado: dict, d) -> dict:
    """Paso 1 del barbero: la foto del cliente de la cita de hoy. Aún no se cobra nada."""
    if not d.consentimiento:
        raise HTTPException(422, "Confirma que el cliente aceptó que se le tome la foto y el costo de la simulación.")
    cita, _ = await _cita_de_hoy(conn, empleado, d.id_cita)
    await conn.execute("update cliente set consentimiento_fotos_en = coalesce(consentimiento_fotos_en, now()) "
                       "where id_cliente = %s", (cita["id_cliente"],))
    return await ia_svc.analizar_foto(conn, {"id_cliente": cita["id_cliente"]}, d, id_empleado=empleado["id_empleado"])


async def ia_generar(conn: AsyncConnection, empleado: dict, d) -> dict:
    """Paso 2 del barbero: elige el cabello del cliente y se generan las 3 propuestas. Aquí se cobra la
    «Simulación de corte con IA» que el jefe creó (se suma sola a la cita; el barbero la puede quitar)."""
    cita, actual = await _cita_de_hoy(conn, empleado, d.id_cita)
    estado = await ia_svc.iniciar_generacion(conn, {"id_cliente": cita["id_cliente"]}, d, id_empleado=empleado["id_empleado"])

    # El cobro de la simulación: una sola vez por cita (si se vuelve a generar, no se duplica).
    cur = await conn.execute(
        "select id_servicio, nombre, duracion_minutos, precio_actual, precio_min, precio_max from servicio "
        "where id_barberia = %s and es_simulacion_ia and activo", (cita["id_barberia"],))
    srv = await cur.fetchone()
    nuevo = False
    if srv is not None and not actual["personalizado"]:
        cur = await conn.execute("select 1 from cita_servicio where id_cita = %s and id_servicio = %s",
                                 (d.id_cita, srv["id_servicio"]))
        if await cur.fetchone() is None and len(actual["servicios"]) < MAX_SERVICIOS:
            await _sumar_extra(conn, empleado, cita, srv)
            nuevo = True
    vigente = await _vigente(conn, d.id_cita)
    extra = next((x for x in vigente["servicios"] if srv and x["id_servicio"] == str(srv["id_servicio"])), None)
    return {"analisis": estado, "extra_ia": extra, "extra_ia_nuevo": nuevo, "cita": vigente}


async def ia_quitar_foto(conn: AsyncConnection, empleado: dict, id_cita: UUID) -> None:
    """El barbero quita la foto del cliente de esa cita (la suya: solo borra las fotos que él tomó)."""
    if empleado["rol"] != "BARBERO":
        raise HTTPException(403, "Estilo IA es para los barberos.")
    cita = await _bloquear(conn, empleado, id_cita)
    await ia_svc.borrar_selfies(conn, cita["id_cliente"], empleado["id_empleado"])


async def ia_estado(conn: AsyncConnection, empleado: dict, id_cita: UUID, id_analisis: UUID) -> dict:
    """El barbero consulta cómo va la generación de un análisis que él hizo para esa cita."""
    if empleado["rol"] != "BARBERO":
        raise HTTPException(403, "Estilo IA es para los barberos.")
    cita = await _bloquear(conn, empleado, id_cita)
    return await ia_svc.estado(conn, {"id_cliente": cita["id_cliente"]}, id_analisis, id_empleado=empleado["id_empleado"])


async def guardar_propuesta(conn: AsyncConnection, empleado: dict, id_cita: UUID, id_recomendacion: UUID) -> dict:
    cita = await _bloquear(conn, empleado, id_cita)
    if cita["estado"] != "POR_ATENDER":
        raise HTTPException(409, "Esta cita ya no está por atender.")
    cur = await conn.execute(
        "select id_recomendacion, id_analisis from recomendacion_ia where id_recomendacion = %s and id_cliente = %s",
        (id_recomendacion, cita["id_cliente"]))
    rec = await cur.fetchone()
    if rec is None:
        raise HTTPException(422, "Esa propuesta no es de este cliente.")
    await conn.execute("update cita set id_recomendacion_ia = %s, id_estilo = null where id_cita = %s",
                       (id_recomendacion, id_cita))
    await conn.execute("update recomendacion_ia set seleccionada = (id_recomendacion = %s) where id_analisis = %s",
                       (id_recomendacion, rec["id_analisis"]))
    nuevos = {"id_recomendacion_ia": str(id_recomendacion)}
    await eventos.historial(conn, id_cita=id_cita, tipo_evento="OTRO", id_empleado=empleado["id_empleado"],
                            nuevos=nuevos, motivo="Propuesta de Estilo IA guardada por el barbero")
    await eventos.auditoria(conn, id_barberia=cita["id_barberia"], id_empleado=empleado["id_empleado"],
                            accion="PROPUESTA_IA_GUARDADA", id_registro=id_cita, nuevos=nuevos)
    return await _vigente(conn, id_cita)


async def no_asistio(conn: AsyncConnection, empleado: dict, id_cita: UUID) -> dict:
    _solo_barbero(empleado, "Marcar «no asistió»")
    cita = await _bloquear(conn, empleado, id_cita)
    actual = await _vigente(conn, id_cita)
    if cita["estado"] != "POR_ATENDER":
        raise HTTPException(409, "Esta cita ya no está por atender.")
    if not actual["puede_no_asistio"]:
        raise HTTPException(409, "Todavía no puedes marcar que no asistió: la cita aún no empieza.")
    await conn.execute("update cita set estado = 'NO_ASISTIO' where id_cita = %s", (id_cita,))
    anteriores, nuevos = {"estado": "POR_ATENDER"}, {"estado": "NO_ASISTIO"}
    await eventos.historial(conn, id_cita=id_cita, tipo_evento="CAMBIO_ESTADO",
                            id_empleado=empleado["id_empleado"], anteriores=anteriores, nuevos=nuevos)
    await eventos.auditoria(conn, id_barberia=cita["id_barberia"], id_empleado=empleado["id_empleado"],
                            accion="CITA_NO_ASISTIO", id_registro=id_cita,
                            anteriores=anteriores, nuevos=nuevos)
    return await _vigente(conn, id_cita)


async def cancelar(conn: AsyncConnection, empleado: dict, id_cita: UUID) -> dict:
    cita = await _bloquear(conn, empleado, id_cita)
    actual = await _vigente(conn, id_cita)
    if cita["estado"] != "POR_ATENDER":
        raise HTTPException(409, "Solo se pueden cancelar citas por atender.")
    if not actual["puede_cancelar"]:
        raise HTTPException(409, "Esta cita ya empezó: márcala como atendida o como no asistió.")
    es_jefe = empleado["rol"] == "JEFE"
    motivo = MSG_CANCELA_JEFE if es_jefe else MSG_CANCELA_BARBERO
    await conn.execute(
        "update cita set estado = 'CANCELADA', cancelada_por = 'EMPLEADO', motivo_cancelacion = %s "
        "where id_cita = %s", (motivo, id_cita))
    anteriores, nuevos = {"estado": "POR_ATENDER"}, {"estado": "CANCELADA"}
    await eventos.historial(conn, id_cita=id_cita, tipo_evento="CANCELACION",
                            id_empleado=empleado["id_empleado"], anteriores=anteriores, nuevos=nuevos,
                            motivo=motivo)
    await eventos.auditoria(conn, id_barberia=cita["id_barberia"], id_empleado=empleado["id_empleado"],
                            accion="CITA_CANCELADA_POR_JEFE" if es_jefe else "CITA_CANCELADA_POR_BARBERO",
                            id_registro=id_cita, anteriores=anteriores, nuevos=nuevos, motivo=motivo)
    cur = await conn.execute(
        "select c.fecha_hora_inicio as inicio, b.zona_horaria as zona, e.nombres as barbero, "
        "coalesce((select string_agg(cs.nombre, ' + ' order by cs.orden) from cita_servicio cs "
        "where cs.id_cita = c.id_cita), s.nombre) as servicio, "
        "coalesce(c.alias_cliente, nullif(trim(coalesce(cl.nombres,'') || ' ' || coalesce(cl.apellidos,'')), ''), "
        "split_part(coalesce(cl.correo, 'Cliente'), '@', 1)) as cliente "
        "from cita c join barberia b on b.id_barberia = c.id_barberia "
        "join empleado e on e.id_empleado = c.id_empleado join servicio s on s.id_servicio = c.id_servicio "
        "left join cliente cl on cl.id_cliente = c.id_cliente where c.id_cita = %s", (id_cita,))
    f = await cur.fetchone()
    # El cliente se entera de que la barbería le canceló la cita.
    await eventos.avisar_cliente(
        conn, id_cliente=cita["id_cliente"], id_cita=id_cita, tipo="CITA_CANCELADA", servicio=f["servicio"],
        barbero=f["barbero"], cuando=etiqueta_corta(f["inicio"], f["zona"]))
    if es_jefe:
        # El barbero se entera de que su hueco quedó libre (igual que en las cancelaciones masivas del jefe).
        await eventos.avisar_empleado(
            conn, id_empleado=cita["id_empleado"], id_cita=id_cita, tipo="CITA_CANCELADA",
            titulo="Cita cancelada por el jefe",
            detalle=f"{f['cliente']} · {etiqueta_corta(f['inicio'], f['zona'])} liberado")
    return await _vigente(conn, id_cita)


# Avisos
async def listar_avisos(conn: AsyncConnection, empleado: dict) -> dict:
    cur = await conn.execute(
        "select id_notificacion, id_cita, tipo::text as tipo, titulo, detalle, "
        "(leida_en is not null) as leida, fecha_creacion from notificacion "
        "where id_empleado = %s order by fecha_creacion desc limit 50", (empleado["id_empleado"],))
    avisos = await cur.fetchall()
    cur = await conn.execute(
        "select count(*) as n from notificacion where id_empleado = %s and leida_en is null",
        (empleado["id_empleado"],))
    return {"no_leidos": (await cur.fetchone())["n"], "avisos": avisos}


async def marcar_leidos(conn: AsyncConnection, empleado: dict) -> None:
    await conn.execute(
        "update notificacion set leida_en = now() where id_empleado = %s and leida_en is null",
        (empleado["id_empleado"],))


async def _ventana_resumen(conn: AsyncConnection, empleado: dict, desde: date | None, hasta: date | None):
    """Rango del resumen del barbero. Ve el mes en curso y, solo la primera semana del mes (hasta el día 7),
    también el mes pasado: lo necesita para cuadrar el pago de fin de mes. Los datos no se borran: el jefe
    los sigue viendo en sus reportes."""
    if empleado["rol"] != "BARBERO":
        raise HTTPException(403, "Este resumen es para los barberos.")
    bar = await barberia_activa(conn)
    zona = bar["zona_horaria"]
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (zona,))
    hoy = (await cur.fetchone())["hoy"]
    hasta = hasta or hoy
    desde = desde or hoy.replace(day=1)
    if desde > hasta:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la final.")
    inicio_mes = hoy.replace(day=1)
    mes_pasado = (inicio_mes - timedelta(days=1)).replace(day=1)
    visible_hasta = inicio_mes + timedelta(days=6) if hoy.day <= 7 else None
    if desde < (mes_pasado if visible_hasta else inicio_mes):
        raise HTTPException(422, "Puedes ver este mes (y el mes pasado durante la primera semana del mes).")
    return zona, desde, hasta, visible_hasta


async def resumen_barbero(conn: AsyncConnection, empleado: dict, desde: date | None, hasta: date | None) -> dict:
    """Cifras y gráfico por día de lo que el barbero atendió (por defecto, este mes). Solo ve lo suyo."""
    zona, desde, hasta, visible_hasta = await _ventana_resumen(conn, empleado, desde, hasta)
    args = (empleado["id_empleado"], zona, desde, hasta)
    cur = await conn.execute(
        "select count(*) filter (where estado = 'ATENDIDO') as atendidas, "
        "count(*) filter (where estado = 'NO_ASISTIO') as no_asistio, "
        "count(*) filter (where estado = 'CANCELADA') as canceladas, "
        "coalesce(sum(precio_final) filter (where estado = 'ATENDIDO'), 0) as cobrado "
        "from cita where id_empleado = %s and (fecha_hora_inicio at time zone %s)::date between %s and %s", args)
    tot = await cur.fetchone()
    cur = await conn.execute(
        "select (fecha_hora_inicio at time zone %s)::date as fecha, count(*) as atendidas from cita "
        "where id_empleado = %s and estado = 'ATENDIDO' "
        "and (fecha_hora_inicio at time zone %s)::date between %s and %s group by 1",
        (zona, empleado["id_empleado"], zona, desde, hasta))
    por_fecha = {f["fecha"]: f["atendidas"] for f in await cur.fetchall()}
    por_dia, d = [], desde
    while d <= hasta:
        por_dia.append({"fecha": d, "atendidas": por_fecha.get(d, 0)})
        d += timedelta(days=1)
    return {"desde": desde, "hasta": hasta, **tot, "por_dia": por_dia, "mes_pasado_hasta": visible_hasta}


DIAS_POR_PAGINA = 5


async def resumen_citas(conn: AsyncConnection, empleado: dict, desde: date | None, hasta: date | None,
                        estado: str, saltar: int) -> dict:
    """Las citas del rango de UN estado, agrupadas por día (el más reciente primero), de a 5 días."""
    if estado not in ("ATENDIDO", "NO_ASISTIO", "CANCELADA"):
        raise HTTPException(422, "Estado no válido.")
    zona, desde, hasta, _ = await _ventana_resumen(conn, empleado, desde, hasta)
    cur = await conn.execute(
        "select (fecha_hora_inicio at time zone %s)::date as fecha from cita "
        "where id_empleado = %s and estado = %s and (fecha_hora_inicio at time zone %s)::date between %s and %s "
        "group by 1 order by 1 desc offset %s limit %s",
        (zona, empleado["id_empleado"], estado, zona, desde, hasta, max(saltar, 0), DIAS_POR_PAGINA + 1))
    fechas = [f["fecha"] for f in await cur.fetchall()]
    hay_mas = len(fechas) > DIAS_POR_PAGINA
    fechas = fechas[:DIAS_POR_PAGINA]
    dias = []
    if fechas:
        cur = await conn.execute(
            f"""select c.id_cita, (c.fecha_hora_inicio at time zone %s)::date as fecha_local,
                       to_char(c.fecha_hora_inicio at time zone %s, 'HH24:MI') as hora_inicio,
                       coalesce(c.alias_cliente,
                                nullif(trim(coalesce(cl.nombres,'') || ' ' || coalesce(cl.apellidos,'')), ''),
                                split_part(coalesce(cl.correo, 'Cliente'), '@', 1)) as cliente,
                       coalesce({SQL_NOMBRES}, s.nombre) as servicio, c.precio_final as precio, c.estado::text as estado
                from cita c
                join cliente cl on cl.id_cliente = c.id_cliente
                join servicio s on s.id_servicio = c.id_servicio
                where c.id_empleado = %s and c.estado = %s
                  and (c.fecha_hora_inicio at time zone %s)::date = any(%s)
                order by c.fecha_hora_inicio desc""",
            (zona, zona, empleado["id_empleado"], estado, zona, fechas))
        por_fecha: dict = {}
        for f in await cur.fetchall():
            por_fecha.setdefault(f["fecha_local"], []).append(f)
        for fecha in fechas:
            citas = por_fecha.get(fecha, [])
            monto = sum((c["precio"] for c in citas), Decimal("0")) if estado == "ATENDIDO" else Decimal("0")
            dias.append({"fecha": fecha, "total": len(citas), "monto": monto, "citas": citas})
    return {"dias": dias, "hay_mas": hay_mas}


