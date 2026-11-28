"""Panel del jefe: reportes, servicios, estilos, equipo y horarios.

Regla de oro: nunca se pierde una cita en silencio. Todo cambio que deje citas por atender sin poder cumplirse primero muestra
cuáles son; solo con confirmación explícita se cancelan, con un mensaje estándar, y quedan en historial, auditoría y avisos.
"""
import base64
import binascii
import re
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException
from psycopg import AsyncConnection, errors

from ..esquemas import BloqueHorario
from ..fechas import etiqueta_corta
from ..telefonos import normalizar_telefono
from . import eventos
from .citas import barberia_activa

MSG_BARBERO_FUERA = "El barbero ya no está disponible. Elige otro barbero y otro horario."
MSG_BARBERO_DIA = "Tu barbero no estará disponible ese día. Elige otro barbero u otro horario."
MSG_HORARIO = "Tu barbero cambió su horario y tu cita quedó fuera. Elige otro horario."
MSG_DIA_CERRADO = "La barbería no atenderá ese día. Elige otro día."
MSG_HORARIO_ESPECIAL = "La barbería cambió su horario ese día y tu cita quedó fuera. Elige otro horario."
MSG_HORAS_EXTRA = "Tu barbero ya no atenderá en ese horario y tu cita quedó fuera. Elige otro horario."

CORREO_OK = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_IMAGEN = 500_000


# Reportes
def periodo_anterior(desde: date, hasta: date) -> tuple[date, date]:
    """Periodo contra el que se compara. Un mes (completo o «este mes» a la fecha) se compara con el mes
    anterior, los mismos días; cualquier otro rango, con el rango de igual largo justo antes."""
    if desde.day == 1 and (desde.year, desde.month) == (hasta.year, hasta.month):
        fin_prev = desde - timedelta(days=1)
        ini_prev = fin_prev.replace(day=1)
        return ini_prev, min(ini_prev + timedelta(days=hasta.day - 1), fin_prev)
    n = (hasta - desde).days + 1
    return desde - timedelta(days=n), desde - timedelta(days=1)


def variacion(actual: Decimal, previo: Decimal) -> int | None:
    """% de cambio contra el periodo anterior; None si antes no hubo movimiento (no hay contra qué comparar)."""
    if not previo:
        return None
    return int(((actual - previo) / previo * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _mas_meses(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


async def _rango(conn: AsyncConnection, desde: date | None, hasta: date | None) -> tuple[dict, str, date, date]:
    bar = await barberia_activa(conn)
    zona = bar["zona_horaria"]
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (zona,))
    hoy = (await cur.fetchone())["hoy"]
    hasta = hasta or hoy
    desde = desde or hoy.replace(day=1)
    if desde > hasta:
        raise HTTPException(422, "La fecha inicial no puede ser posterior a la final.")
    if (hasta - desde).days > 366:
        raise HTTPException(422, "Elige un rango de hasta un año.")
    return bar, zona, desde, hasta


async def _barbero_de_la_barberia(conn: AsyncConnection, id_barberia: UUID, id_empleado: UUID) -> dict:
    cur = await conn.execute(
        "select id_empleado, nombres from empleado where id_empleado = %s and id_barberia = %s and rol = 'BARBERO'",
        (id_empleado, id_barberia))
    fila = await cur.fetchone()
    if fila is None:
        raise HTTPException(404, "No encontramos a ese barbero.")
    return fila


async def reporte(conn: AsyncConnection, desde: date | None, hasta: date | None,
                  id_empleado: UUID | None = None) -> dict:
    """Reporte del periodo. Con `id_empleado` los totales, servicios, días y horas son solo de ese barbero;
    `por_barbero` siempre trae a todos (sirve para el ranking y para comparar)."""
    bar, zona, desde, hasta = await _rango(conn, desde, hasta)
    id_barberia = bar["id_barberia"]
    barbero = await _barbero_de_la_barberia(conn, id_barberia, id_empleado) if id_empleado else None

    en_rango = "(c.fecha_hora_inicio at time zone %s)::date between %s and %s"
    del_barbero = "(%s::uuid is null or c.id_empleado = %s)"
    args = (id_barberia, zona, desde, hasta, id_empleado, id_empleado)

    cur = await conn.execute(
        "select count(*) filter (where c.estado = 'POR_ATENDER') as por_atender, "
        "count(*) filter (where c.estado = 'ATENDIDO') as atendidas, "
        "count(*) filter (where c.estado = 'NO_ASISTIO') as no_asistio, "
        "count(*) filter (where c.estado = 'CANCELADA') as canceladas, "
        "coalesce(sum(c.precio_final) filter (where c.estado = 'ATENDIDO'), 0) as ingresos "
        f"from cita c where c.id_barberia = %s and {en_rango} and {del_barbero}", args)
    t = await cur.fetchone()

    # Todos los barberos activos (aunque no tengan citas) y los inactivos que sí tuvieron actividad.
    cur = await conn.execute(
        "select e.id_empleado, e.nombres as barbero, "
        "count(c.id_cita) filter (where c.estado = 'ATENDIDO') as atendidas, "
        "count(c.id_cita) filter (where c.estado = 'NO_ASISTIO') as no_asistio, "
        "count(c.id_cita) filter (where c.estado = 'CANCELADA') as canceladas, "
        "coalesce(sum(c.precio_final) filter (where c.estado = 'ATENDIDO'), 0) as ingresos "
        "from empleado e left join cita c on c.id_empleado = e.id_empleado "
        "and (c.fecha_hora_inicio at time zone %s)::date between %s and %s "
        "where e.id_barberia = %s and e.rol = 'BARBERO' "
        "group by e.id_empleado, e.nombres, e.activo "
        "having e.activo or count(c.id_cita) > 0 "
        "order by ingresos desc, atendidas desc, e.nombres", (zona, desde, hasta, id_barberia))
    p_desde, p_hasta = periodo_anterior(desde, hasta)
    cur2 = await conn.execute(
        "select c.id_empleado, coalesce(sum(c.precio_final), 0) as ingresos from cita c "
        "where c.id_barberia = %s and c.estado = 'ATENDIDO' "
        "and (c.fecha_hora_inicio at time zone %s)::date between %s and %s group by 1",
        (id_barberia, zona, p_desde, p_hasta))
    previos = {f["id_empleado"]: f["ingresos"] for f in await cur2.fetchall()}
    # Tendencia: 7 semanas que terminan en `hasta` (la de la derecha es la más reciente).
    cur2 = await conn.execute(
        "select c.id_empleado, (%s::date - (c.fecha_hora_inicio at time zone %s)::date) / 7 as semana, "
        "coalesce(sum(c.precio_final), 0) as ingresos from cita c "
        "where c.id_barberia = %s and c.estado = 'ATENDIDO' "
        "and (c.fecha_hora_inicio at time zone %s)::date between %s::date - 48 and %s group by 1, 2",
        (hasta, zona, id_barberia, zona, hasta, hasta))
    semanas: dict = {}
    for f in await cur2.fetchall():
        semanas.setdefault(f["id_empleado"], {})[f["semana"]] = f["ingresos"]
    por_barbero = []
    for f in await cur.fetchall():
        f["ticket_promedio"] = (f["ingresos"] / f["atendidas"]).quantize(Decimal("0.01")) if f["atendidas"] else Decimal("0")
        f["variacion_pct"] = variacion(f["ingresos"], previos.get(f["id_empleado"], Decimal("0")))
        sem = semanas.get(f["id_empleado"], {})
        f["tendencia"] = [sem.get(k, Decimal("0")) for k in range(6, -1, -1)]
        por_barbero.append(f)

    cur = await conn.execute(
        "select cs.nombre as servicio, count(*) as cantidad, coalesce(sum(cs.precio), 0) as ingresos "
        "from cita c join cita_servicio cs on cs.id_cita = c.id_cita "
        f"where c.id_barberia = %s and c.estado = 'ATENDIDO' and {en_rango} and {del_barbero} "
        "group by cs.nombre order by cantidad desc, ingresos desc", args)
    por_servicio = await cur.fetchall()

    cur = await conn.execute(
        "select (c.fecha_hora_inicio at time zone %s)::date as fecha, count(*) as atendidas, "
        "coalesce(sum(c.precio_final), 0) as ingresos "
        f"from cita c where c.id_barberia = %s and c.estado = 'ATENDIDO' and {en_rango} and {del_barbero} "
        "group by 1 order by 1",
        (zona, id_barberia, zona, desde, hasta, id_empleado, id_empleado))
    con_datos = {f["fecha"]: f for f in await cur.fetchall()}

    # Días en que se trabajaba (jornada vigente, sin cierres ni días libres): los demás van en gris en el gráfico.
    cur = await conn.execute(
        "select d::date as fecha, (not exists (select 1 from dia_no_laborable n where n.id_barberia = %s and n.fecha = d::date) "
        "and exists (select 1 from empleado e where e.id_barberia = %s and e.rol = 'BARBERO' and e.activo "
        "and (%s::uuid is null or e.id_empleado = %s) "
        "and not exists (select 1 from dia_libre_barbero l where l.id_empleado = e.id_empleado and l.fecha = d::date) "
        "and exists (select 1 from horario_del_dia(e.id_empleado, d::date)))) as laborable "
        "from generate_series(%s::date, %s::date, interval '1 day') d",
        (id_barberia, id_barberia, id_empleado, id_empleado, desde, hasta))
    laborables = {f["fecha"]: f["laborable"] for f in await cur.fetchall()}

    por_dia = []
    d = desde
    while d <= hasta:     # los días sin ventas también salen (con 0) para que el gráfico no tenga huecos
        f = con_datos.get(d)
        por_dia.append({"fecha": d, "atendidas": f["atendidas"] if f else 0,
                        "ingresos": f["ingresos"] if f else Decimal("0"),
                        "laborable": bool(f) or laborables.get(d, True)})
        d += timedelta(days=1)

    cur = await conn.execute(
        "select extract(hour from c.fecha_hora_inicio at time zone %s)::int as hora, "
        "count(*) filter (where c.estado <> 'CANCELADA') as citas, "
        "count(*) filter (where c.estado = 'ATENDIDO') as atendidas, "
        "count(*) filter (where c.estado = 'POR_ATENDER') as pendientes, "
        "coalesce(sum(c.precio_final) filter (where c.estado = 'ATENDIDO'), 0) as ingresos "
        f"from cita c where c.id_barberia = %s and {en_rango} and {del_barbero} "
        "group by 1 order by 1",
        (zona, id_barberia, zona, desde, hasta, id_empleado, id_empleado))
    por_hora = [f for f in await cur.fetchall() if f["citas"] > 0]

    # Mapa de calor (día de la semana × hora): promedio por día de atención, no cuenta bruta
    cur = await conn.execute(
        "select extract(isodow from c.fecha_hora_inicio at time zone %s)::int as dia, "
        "extract(hour from c.fecha_hora_inicio at time zone %s)::int as hora, count(*) as citas "
        f"from cita c where c.id_barberia = %s and c.estado <> 'CANCELADA' and {en_rango} and {del_barbero} "
        "group by 1, 2 order by 1, 2",
        (zona, zona, id_barberia, zona, desde, hasta, id_empleado, id_empleado))
    dias_atencion: dict[int, int] = {}
    for x in por_dia:
        if x["laborable"]:
            k = x["fecha"].isoweekday()
            dias_atencion[k] = dias_atencion.get(k, 0) + 1
    por_dia_hora = []
    for f in await cur.fetchall():
        n = max(dias_atencion.get(f["dia"], 0), 1)
        por_dia_hora.append({"dia": f["dia"], "hora": f["hora"], "citas": f["citas"], "dias": n,
                             "promedio": (Decimal(f["citas"]) / n).quantize(Decimal("0.01"))})

    # Por mes (solo si el periodo abarca más de un mes: es la vista "Todo el año")
    por_mes = []
    if (desde.year, desde.month) != (hasta.year, hasta.month):
        cur = await conn.execute("select (now() at time zone %s)::date as hoy", (zona,))
        hoy = (await cur.fetchone())["hoy"]
        primero = desde.replace(day=1)
        cur = await conn.execute(
            "select date_trunc('month', c.fecha_hora_inicio at time zone %s)::date as mes, count(*) as atendidas, "
            "coalesce(sum(c.precio_final), 0) as ingresos from cita c "
            f"where c.id_barberia = %s and c.estado = 'ATENDIDO' and {del_barbero} "
            "and (c.fecha_hora_inicio at time zone %s)::date between %s and %s group by 1 order by 1",
            (zona, id_barberia, id_empleado, id_empleado, zona, _mas_meses(primero, -1), hasta))
        meses = {f["mes"]: f for f in await cur.fetchall()}
        m = primero
        while m <= hasta:
            f = meses.get(m)
            ing = f["ingresos"] if f else Decimal("0")
            prev = meses.get(_mas_meses(m, -1))
            por_mes.append({"mes": m, "atendidas": f["atendidas"] if f else 0, "ingresos": ing,
                            "variacion_pct": variacion(ing, prev["ingresos"]) if prev else None,
                            "en_curso": m <= hoy < _mas_meses(m, 1)})
            m = _mas_meses(m, 1)

    # Contra qué se compara
    cur = await conn.execute(
        "select coalesce(sum(c.precio_final), 0) as ingresos from cita c "
        f"where c.id_barberia = %s and c.estado = 'ATENDIDO' and {en_rango} and {del_barbero}",
        (id_barberia, zona, p_desde, p_hasta, id_empleado, id_empleado))
    prev_ing = (await cur.fetchone())["ingresos"]
    cur = await conn.execute(
        "select (c.fecha_hora_inicio at time zone %s)::date as fecha, sum(c.precio_final) as ingresos from cita c "
        f"where c.id_barberia = %s and c.estado = 'ATENDIDO' and {en_rango} and {del_barbero} group by 1",
        (zona, id_barberia, zona, p_desde, p_hasta, id_empleado, id_empleado))
    prev_dias = {f["fecha"]: f["ingresos"] for f in await cur.fetchall()}
    prev_lista, d = [], p_desde
    while d <= p_hasta:
        prev_lista.append(prev_dias.get(d, Decimal("0")))
        d += timedelta(days=1)
    anterior = {"desde": p_desde, "hasta": p_hasta, "ingresos": prev_ing, "variacion_pct": variacion(t["ingresos"], prev_ing),
                "por_dia": prev_lista}

    ingresos = t["ingresos"]
    return {
        "por_mes": por_mes, "por_dia_hora": por_dia_hora, "anterior": anterior,
        "desde": desde, "hasta": hasta, "ingresos": ingresos,
        "ticket_promedio": (ingresos / t["atendidas"]).quantize(Decimal("0.01")) if t["atendidas"] else Decimal("0"),
        "citas": {k: t[k] for k in ("por_atender", "atendidas", "no_asistio", "canceladas")},
        "por_barbero": por_barbero, "por_servicio": por_servicio, "por_dia": por_dia, "por_hora": por_hora,
        "id_empleado": barbero["id_empleado"] if barbero else None,
        "barbero": barbero["nombres"] if barbero else None,
    }


async def reporte_citas(conn: AsyncConnection, desde: date | None, hasta: date | None,
                        id_empleado: UUID | None = None) -> list[dict]:
    """Lista de citas del periodo (de todos o de un barbero), las más recientes primero."""
    bar, zona, desde, hasta = await _rango(conn, desde, hasta)
    if id_empleado:
        await _barbero_de_la_barberia(conn, bar["id_barberia"], id_empleado)
    cur = await conn.execute(
        "select c.id_cita, (c.fecha_hora_inicio at time zone %s)::date as fecha, "
        "to_char(c.fecha_hora_inicio at time zone %s, 'HH24:MI') as hora_inicio, "
        "coalesce(c.alias_cliente, cl.nombres, 'Cliente') as cliente, "
        "coalesce((select string_agg(cs.nombre, ' + ' order by cs.orden) from cita_servicio cs "
        "where cs.id_cita = c.id_cita), s.nombre) as servicio, "
        "c.estado::text as estado, c.precio_final as precio, e.nombres as barbero "
        "from cita c join servicio s on s.id_servicio = c.id_servicio "
        "join empleado e on e.id_empleado = c.id_empleado join cliente cl on cl.id_cliente = c.id_cliente "
        "where c.id_barberia = %s and (c.fecha_hora_inicio at time zone %s)::date between %s and %s "
        "and (%s::uuid is null or c.id_empleado = %s) "
        "order by c.fecha_hora_inicio desc limit 300",
        (zona, zona, bar["id_barberia"], zona, desde, hasta, id_empleado, id_empleado))
    return await cur.fetchall()


# Servicios
MSG_SIMULACION_UNICA = "Ya hay otro servicio marcado como simulación con IA. Solo puede haber uno."
SQL_SERVICIO = ("select s.id_servicio, s.nombre, s.descripcion, s.duracion_minutos, s.precio_actual as precio, "
                "s.precio_min, s.precio_max, s.incluye_cabello, s.incluye_barba, s.es_personalizado as personalizado, s.es_combo as combo, "
                "s.es_simulacion_ia as simulacion_ia, "
                "s.activo, coalesce((select array_agg(i.id_servicio) from servicio_combo_item i "
                "where i.id_combo = s.id_servicio), '{}') as incluye from servicio s ")


async def listar_servicios(conn: AsyncConnection, id_barberia: UUID) -> list[dict]:
    cur = await conn.execute(
        SQL_SERVICIO + "where s.id_barberia = %s order by s.activo desc, s.es_personalizado, s.es_combo, "
        "(s.incluye_barba and not s.incluye_cabello), s.nombre", (id_barberia,))
    return await cur.fetchall()


async def _componentes(conn: AsyncConnection, id_barberia: UUID, ids: list[UUID]) -> list[dict]:
    """Los servicios que agrupa un combo: al menos 2, sueltos (sin combos ni personalizado) y de esta barbería."""
    if len(set(ids)) != len(ids):
        raise HTTPException(422, "No repitas servicios dentro del combo.")
    if len(ids) < 2:
        raise HTTPException(422, "Un combo necesita al menos dos servicios.")
    cur = await conn.execute(
        "select id_servicio, nombre, duracion_minutos, incluye_cabello, incluye_barba from servicio "
        "where id_servicio = any(%s) and id_barberia = %s and activo and not es_combo and not es_personalizado "
        "and not es_simulacion_ia", (ids, id_barberia))
    filas = {f["id_servicio"]: f for f in await cur.fetchall()}
    if len(filas) != len(ids):
        raise HTTPException(422, "El combo solo puede incluir servicios activos y sueltos (no otros combos).")
    return [filas[i] for i in ids]


async def _fijar_componentes(conn: AsyncConnection, id_combo: UUID, comps: list[dict]) -> None:
    await conn.execute("delete from servicio_combo_item where id_combo = %s", (id_combo,))
    for c in comps:
        await conn.execute("insert into servicio_combo_item (id_combo, id_servicio) values (%s, %s)",
                           (id_combo, c["id_servicio"]))
    await conn.execute(
        "update servicio set duracion_minutos = %s, incluye_cabello = %s, incluye_barba = %s, "
        "fecha_actualizacion = now() where id_servicio = %s",
        (sum(c["duracion_minutos"] for c in comps), any(c["incluye_cabello"] for c in comps),
         any(c["incluye_barba"] for c in comps), id_combo))


async def _recalcular_combos(conn: AsyncConnection, id_servicio: UUID) -> None:
    """Si cambia un servicio suelto, los combos que lo incluyen ajustan su duración."""
    cur = await conn.execute("select id_combo from servicio_combo_item where id_servicio = %s", (id_servicio,))
    for f in await cur.fetchall():
        cur2 = await conn.execute(
            "select s.id_servicio, s.duracion_minutos, s.incluye_cabello, s.incluye_barba from servicio_combo_item i "
            "join servicio s on s.id_servicio = i.id_servicio where i.id_combo = %s", (f["id_combo"],))
        comps = await cur2.fetchall()
        await conn.execute(
            "update servicio set duracion_minutos = least(480, %s), incluye_cabello = %s, incluye_barba = %s "
            "where id_servicio = %s",
            (sum(c["duracion_minutos"] for c in comps), any(c["incluye_cabello"] for c in comps),
             any(c["incluye_barba"] for c in comps), f["id_combo"]))


async def crear_servicio(conn: AsyncConnection, jefe: dict, d) -> dict:
    comps = None
    if d.combo_de is not None:
        comps = await _componentes(conn, jefe["id_barberia"], d.combo_de)
        duracion = min(480, sum(c["duracion_minutos"] for c in comps))
    else:
        if d.duracion_minutos is None:
            raise HTTPException(422, "Indica cuántos minutos dura el servicio.")
        duracion = d.duracion_minutos
    if d.simulacion_ia and (comps is not None or d.incluye_cabello or d.incluye_barba):
        raise HTTPException(422, "La simulación con IA no es un combo y no incluye corte ni barba.")
    if duracion < 5 and not d.simulacion_ia:
        raise HTTPException(422, "Un servicio dura al menos 5 minutos.")
    try:
        cur = await conn.execute(
            "insert into servicio (id_barberia, nombre, descripcion, duracion_minutos, precio_min, precio_max, "
            "incluye_cabello, incluye_barba, es_combo, es_simulacion_ia) values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "returning id_servicio",
            (jefe["id_barberia"], d.nombre, d.descripcion, duracion, d.precio_min, d.precio_max,
             d.incluye_cabello, d.incluye_barba, comps is not None, d.simulacion_ia))
    except errors.UniqueViolation as e:
        raise HTTPException(409, MSG_SIMULACION_UNICA if "simulacion_ia" in str(e)
                            else "Ya existe un servicio con ese nombre.") from None
    nuevo = (await cur.fetchone())["id_servicio"]
    if comps is not None:
        await _fijar_componentes(conn, nuevo, comps)
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="COMBO_CREADO" if comps else "SERVICIO_CREADO", id_registro=nuevo,
                            entidad="servicio", nuevos={"nombre": d.nombre, "precio_min": str(d.precio_min),
                                                              "precio_max": str(d.precio_max)})
    cur = await conn.execute(SQL_SERVICIO + "where s.id_servicio = %s", (nuevo,))
    return await cur.fetchone()


async def editar_servicio(conn: AsyncConnection, jefe: dict, id_servicio: UUID, d) -> dict:
    cur = await conn.execute(SQL_SERVICIO + "where s.id_servicio = %s and s.id_barberia = %s for update of s",
                             (id_servicio, jefe["id_barberia"]))
    actual = await cur.fetchone()
    if actual is None:
        raise HTTPException(404, "No encontramos ese servicio.")
    cambios = d.model_dump(exclude_unset=True)
    combo_de = cambios.pop("combo_de", None)
    simulacion = cambios.pop("simulacion_ia", None)
    if simulacion is not None:
        cambios["es_simulacion_ia"] = simulacion
    fijo = cambios.pop("precio", None)       # atajo: un precio sin rango (mín = máx)
    if fijo is not None and "precio_min" not in cambios and "precio_max" not in cambios:
        cambios["precio_min"] = cambios["precio_max"] = fijo
    if actual["personalizado"] and any(k in cambios for k in ("nombre", "precio_min", "precio_max",
                                                               "incluye_cabello", "incluye_barba")):
        raise HTTPException(422, "El servicio personalizado solo permite cambiar su duración, descripción y si está activo: "
                                 "su precio lo define el barbero en cada cita.")
    if actual["combo"] and "duracion_minutos" in cambios:
        raise HTTPException(422, "La duración de un combo es la suma de sus servicios; no se edita a mano.")
    if combo_de is not None and not actual["combo"]:
        raise HTTPException(422, "Solo los combos agrupan servicios.")
    if "nombre" in cambios and cambios["nombre"] is None:
        raise HTTPException(422, "El nombre no puede quedar vacío.")
    es_ia = cambios.get("es_simulacion_ia", actual["simulacion_ia"])
    if es_ia:
        if actual["combo"] or actual["personalizado"] or \
                cambios.get("incluye_cabello", actual["incluye_cabello"]) or \
                cambios.get("incluye_barba", actual["incluye_barba"]):
            raise HTTPException(422, "La simulación con IA no es un combo y no incluye corte ni barba.")
        cur = await conn.execute("select 1 from servicio_combo_item where id_servicio = %s limit 1", (id_servicio,))
        if await cur.fetchone():
            raise HTTPException(422, "Este servicio forma parte de un combo: quítalo del combo antes de marcarlo.")
    dur = cambios.get("duracion_minutos")
    if dur is not None and dur < 5 and not es_ia:
        raise HTTPException(422, "Un servicio dura al menos 5 minutos.")
    if es_ia is False and actual["simulacion_ia"] and actual["duracion_minutos"] < 5 and \
            (dur is None or dur < 5):
        raise HTTPException(422, "Para dejar de ser la simulación con IA, ponle una duración de al menos 5 minutos.")
    comps = None
    if combo_de is not None:
        if id_servicio in combo_de:
            raise HTTPException(422, "Un combo no puede incluirse a sí mismo.")
        comps = await _componentes(conn, jefe["id_barberia"], combo_de)
    if "precio_min" in cambios or "precio_max" in cambios:
        pmin = cambios.get("precio_min") if cambios.get("precio_min") is not None else actual["precio_min"]
        pmax = cambios.get("precio_max") if cambios.get("precio_max") is not None else actual["precio_max"]
        if pmax < pmin:
            raise HTTPException(422, "El precio máximo no puede ser menor que el mínimo.")
    sets, vals = [], []
    for k, v in cambios.items():
        if v is None and k not in ("descripcion",):
            continue
        sets.append(f"{k} = %s")
        vals.append(v)
    if not sets and comps is None:
        return actual
    try:
        if sets:
            await conn.execute(f"update servicio set {', '.join(sets)}, fecha_actualizacion = now() "
                               "where id_servicio = %s", (*vals, id_servicio))
    except errors.UniqueViolation as e:
        raise HTTPException(409, MSG_SIMULACION_UNICA if "simulacion_ia" in str(e)
                            else "Ya existe un servicio con ese nombre.") from None
    if comps is not None:
        await _fijar_componentes(conn, id_servicio, comps)
    if any(k in cambios for k in ("duracion_minutos", "incluye_cabello", "incluye_barba")):
        await _recalcular_combos(conn, id_servicio)
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="SERVICIO_EDITADO", id_registro=id_servicio, entidad="servicio",
                            anteriores={k: str(actual[k]) for k in cambios if k in actual},
                            nuevos={k: str(v) for k, v in cambios.items()})
    cur = await conn.execute(SQL_SERVICIO + "where s.id_servicio = %s", (id_servicio,))
    return await cur.fetchone()


# Estilos y fotos
def _estilo(f: dict) -> dict:
    return {**{k: f[k] for k in ("id_estilo", "nombre", "zona", "activo")}, "tiene_imagen": f["tiene_imagen"],
            "imagen_url": f"/estilos/{f['id_estilo']}/imagen?v={int(f['v'])}" if f["tiene_imagen"] else None}


SQL_ESTILO = ("select id_estilo, nombre, zona::text as zona, activo, (imagen is not null) as tiene_imagen, "
              "coalesce(extract(epoch from imagen_fecha), 0) as v from estilo_corte ")


async def listar_estilos(conn: AsyncConnection, id_barberia: UUID) -> list[dict]:
    cur = await conn.execute(SQL_ESTILO + "where id_barberia = %s order by activo desc, orden, nombre", (id_barberia,))
    return [_estilo(f) for f in await cur.fetchall()]


async def crear_estilo(conn: AsyncConnection, jefe: dict, d) -> dict:
    try:
        cur = await conn.execute(
            "insert into estilo_corte (id_barberia, nombre, zona, orden) values "
            "(%s, %s, %s, coalesce((select max(orden) + 1 from estilo_corte where id_barberia = %s), 0)) returning id_estilo",
            (jefe["id_barberia"], d.nombre, d.zona, jefe["id_barberia"]))
    except errors.UniqueViolation:
        raise HTTPException(409, "Ya existe un estilo con ese nombre en esa zona.") from None
    return await _un_estilo(conn, jefe, (await cur.fetchone())["id_estilo"])


async def _un_estilo(conn: AsyncConnection, jefe: dict, id_estilo: UUID) -> dict:
    cur = await conn.execute(SQL_ESTILO + "where id_estilo = %s and id_barberia = %s", (id_estilo, jefe["id_barberia"]))
    f = await cur.fetchone()
    if f is None:
        raise HTTPException(404, "No encontramos ese estilo.")
    return _estilo(f)


async def editar_estilo(conn: AsyncConnection, jefe: dict, id_estilo: UUID, d) -> dict:
    await _un_estilo(conn, jefe, id_estilo)
    cambios = {k: v for k, v in d.model_dump(exclude_unset=True).items() if v is not None}
    if cambios:
        try:
            await conn.execute(f"update estilo_corte set {', '.join(f'{k} = %s' for k in cambios)} where id_estilo = %s",
                               (*cambios.values(), id_estilo))
        except errors.UniqueViolation:
            raise HTTPException(409, "Ya existe un estilo con ese nombre en esa zona.") from None
    return await _un_estilo(conn, jefe, id_estilo)


def _firma_valida(tipo: str, b: bytes) -> bool:
    """No basta con confiar en el tipo que declara el cliente: se revisa la firma real del archivo."""
    if tipo == "image/jpeg":
        return b[:3] == b"\xff\xd8\xff"
    if tipo == "image/png":
        return b[:8] == b"\x89PNG\r\n\x1a\n"
    return b[:4] == b"RIFF" and b[8:12] == b"WEBP"


async def subir_imagen(conn: AsyncConnection, jefe: dict, id_estilo: UUID, tipo: str, datos_b64: str) -> dict:
    await _un_estilo(conn, jefe, id_estilo)
    try:
        crudo = base64.b64decode(datos_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, "La imagen no es válida.") from None
    if not crudo or not _firma_valida(tipo, crudo):
        raise HTTPException(422, "El archivo no es una imagen válida.")
    if len(crudo) > MAX_IMAGEN:
        raise HTTPException(413, "La imagen es demasiado grande (máximo 500 KB).")
    await conn.execute("update estilo_corte set imagen = %s, imagen_tipo = %s, imagen_fecha = now() where id_estilo = %s",
                       (crudo, tipo, id_estilo))
    return await _un_estilo(conn, jefe, id_estilo)


async def quitar_imagen(conn: AsyncConnection, jefe: dict, id_estilo: UUID) -> dict:
    await _un_estilo(conn, jefe, id_estilo)
    await conn.execute("update estilo_corte set imagen = null, imagen_tipo = null, imagen_fecha = null "
                       "where id_estilo = %s", (id_estilo,))
    return await _un_estilo(conn, jefe, id_estilo)


async def imagen_de_estilo(conn: AsyncConnection, id_barberia: UUID, id_estilo: UUID) -> tuple[bytes, str]:
    cur = await conn.execute("select imagen, imagen_tipo from estilo_corte where id_estilo = %s and id_barberia = %s "
                             "and imagen is not null", (id_estilo, id_barberia))
    f = await cur.fetchone()
    if f is None:
        raise HTTPException(404, "Ese estilo no tiene foto.")
    return bytes(f["imagen"]), f["imagen_tipo"]


# Citas afectadas
SQL_AFECTADAS = """
select c.id_cita, c.id_empleado, c.id_cliente, e.nombres as barbero,
       coalesce(c.alias_cliente,
                nullif(trim(coalesce(cl.nombres,'') || ' ' || coalesce(cl.apellidos,'')), ''),
                split_part(coalesce(cl.correo, 'Cliente'), '@', 1)) as cliente,
       coalesce((select string_agg(cs.nombre, ' + ' order by cs.orden) from cita_servicio cs where cs.id_cita = c.id_cita), s.nombre) as servicio,
       c.fecha_hora_inicio as inicio,
       (c.fecha_hora_inicio at time zone b.zona_horaria)::date as fecha_local,
       to_char(c.fecha_hora_inicio at time zone b.zona_horaria, 'HH24:MI') as hora_inicio,
       (c.fecha_hora_inicio at time zone b.zona_horaria)::time as t_ini,
       (c.fecha_hora_fin at time zone b.zona_horaria)::time as t_fin,
       extract(isodow from c.fecha_hora_inicio at time zone b.zona_horaria)::int as isodow
from cita c
join barberia b on b.id_barberia = c.id_barberia
join empleado e on e.id_empleado = c.id_empleado
join cliente cl on cl.id_cliente = c.id_cliente
join servicio s on s.id_servicio = c.id_servicio
where c.id_barberia = %s and c.estado = 'POR_ATENDER' and c.fecha_hora_inicio > now()
"""


# Citas que quedaron fuera de las franjas que hoy rigen para su barbero ese día (ver horario_del_dia).
SQL_FUERA_DE_HORARIO = """ and not exists (
  select 1 from horario_del_dia(c.id_empleado, (c.fecha_hora_inicio at time zone b.zona_horaria)::date) h
  where h.hora_inicio <= (c.fecha_hora_inicio at time zone b.zona_horaria)::time
    and (c.fecha_hora_fin at time zone b.zona_horaria)::time <= h.hora_fin)"""


async def _afectadas(conn: AsyncConnection, id_barberia: UUID, *, id_empleado: UUID | None = None,
                     fecha: date | None = None, bloquear: bool = False, fuera_de_horario: bool = False) -> list[dict]:
    sql, args = SQL_AFECTADAS, [id_barberia]
    if fuera_de_horario:
        sql += SQL_FUERA_DE_HORARIO
    if id_empleado is not None:
        sql += " and c.id_empleado = %s"
        args.append(id_empleado)
    if fecha is not None:
        sql += " and (c.fecha_hora_inicio at time zone b.zona_horaria)::date = %s"
        args.append(fecha)
    sql += " order by c.fecha_hora_inicio"
    if bloquear:
        sql += " for update of c"
    cur = await conn.execute(sql, args)
    return await cur.fetchall()


def _limpio(filas: list[dict]) -> list[dict]:
    return [{k: f[k] for k in ("id_cita", "id_empleado", "barbero", "cliente", "servicio", "fecha_local", "hora_inicio")}
            for f in filas]


# Cancelaciones que el cliente vive distinto: cierre de la barbería o día libre del barbero. El resto es «cita cancelada».
TIPO_AVISO_CLIENTE = {
    "CITA_CANCELADA_DIA_CERRADO": "BARBERIA_CERRADA",
    "CITA_CANCELADA_DIA_LIBRE": "BARBERO_AUSENTE",
}


async def _cancelar(conn: AsyncConnection, jefe: dict, bar: dict, filas: list[dict], motivo: str, accion: str) -> int:
    for f in filas:
        await conn.execute(
            "update cita set estado = 'CANCELADA', cancelada_por = 'EMPLEADO', motivo_cancelacion = %s "
            "where id_cita = %s and estado = 'POR_ATENDER'", (motivo, f["id_cita"]))
        ant, nue = {"estado": "POR_ATENDER"}, {"estado": "CANCELADA"}
        await eventos.historial(conn, id_cita=f["id_cita"], tipo_evento="CANCELACION",
                                id_empleado=jefe["id_empleado"], anteriores=ant, nuevos=nue, motivo=motivo)
        await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                                accion=accion, id_registro=f["id_cita"], anteriores=ant, nuevos=nue, motivo=motivo)
        await eventos.avisar_empleado(
            conn, id_empleado=f["id_empleado"], id_cita=f["id_cita"], tipo="CITA_CANCELADA",
            titulo="Cita cancelada por el jefe",
            detalle=f"{f['cliente']} · {etiqueta_corta(f['inicio'], bar['zona_horaria'])} liberado")
        await eventos.avisar_cliente(
            conn, id_cliente=f["id_cliente"], id_cita=f["id_cita"], tipo=TIPO_AVISO_CLIENTE.get(accion, "CITA_CANCELADA"),
            servicio=f["servicio"], barbero=f["barbero"], cuando=etiqueta_corta(f["inicio"], bar["zona_horaria"]))
    return len(filas)


def _exigir_confirmacion(filas: list[dict], confirmar: bool, que: str) -> None:
    if filas and not confirmar:
        raise HTTPException(409, f"{que} afecta a {len(filas)} cita(s) por atender. "
                                 "Confirma para cancelarlas y avisar a los clientes.")


# Equipo
async def _barbero(conn: AsyncConnection, jefe: dict, id_empleado: UUID, bloquear: bool = False) -> dict:
    cur = await conn.execute(
        "select id_empleado, nombres, apellidos, correo, telefono, activo, retirado_en from empleado "
        "where id_empleado = %s and id_barberia = %s and rol = 'BARBERO'" + (" for update" if bloquear else ""),
        (id_empleado, jefe["id_barberia"]))
    b = await cur.fetchone()
    if b is None:
        raise HTTPException(404, "No encontramos a ese barbero.")
    return b


async def listar_equipo(conn: AsyncConnection, jefe: dict) -> list[dict]:
    cur = await conn.execute(
        """select e.id_empleado, e.nombres, e.apellidos, e.correo, e.telefono, e.activo, (e.retirado_en is not null) as retirado,
                  (select count(*) from cita c where c.id_empleado = e.id_empleado
                     and c.estado = 'POR_ATENDER' and c.fecha_hora_inicio > now()) as citas_pendientes,
                  coalesce((select array_agg(distinct h.dia_semana::int order by h.dia_semana::int)
                            from horario_barbero h where h.id_empleado = e.id_empleado and h.activo), '{}') as dias_trabaja
           from empleado e where e.id_barberia = %s and e.rol = 'BARBERO'
           order by (e.retirado_en is not null), e.activo desc, e.nombres""", (jefe["id_barberia"],))
    return await cur.fetchall()


def _validar_correo(correo: str | None) -> str:
    if not correo or len(correo) > 254 or not CORREO_OK.match(correo):
        raise HTTPException(422, "Escribe un correo válido (el de Google con el que entrará).")
    return correo.lower()


async def crear_barbero(conn: AsyncConnection, jefe: dict, d) -> dict:
    correo = _validar_correo(d.correo)
    tel = normalizar_telefono(d.telefono) if d.telefono else None
    # Si ese correo es de un barbero que se había quitado del equipo, vuelve con su ficha, horario e historial.
    cur = await conn.execute(
        "select id_empleado from empleado where lower(correo) = %s and id_barberia = %s and rol = 'BARBERO' "
        "and retirado_en is not null for update", (correo, jefe["id_barberia"]))
    previo = await cur.fetchone()
    if previo is not None:
        await conn.execute(
            "update empleado set nombres = %s, apellidos = %s, telefono = coalesce(%s, telefono), activo = true, "
            "retirado_en = null where id_empleado = %s", (d.nombres, d.apellidos, tel, previo["id_empleado"]))
        await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                                accion="BARBERO_REACTIVADO", id_registro=previo["id_empleado"], entidad="empleado",
                                anteriores={"retirado": True}, nuevos={"correo": correo, "retirado": False})
        return await _ficha(conn, jefe, previo["id_empleado"])
    try:
        cur = await conn.execute(
            "insert into empleado (id_barberia, nombres, apellidos, telefono, correo, rol) "
            "values (%s,%s,%s,%s,%s,'BARBERO') returning id_empleado",
            (jefe["id_barberia"], d.nombres, d.apellidos, tel, correo))
    except errors.UniqueViolation:
        raise HTTPException(409, "Ese correo ya está registrado en el equipo.") from None
    nuevo = (await cur.fetchone())["id_empleado"]
    # Horario inicial de lunes a viernes: el jefe lo ajusta en "Horarios".
    for dia in range(1, 6):
        await conn.execute("insert into horario_barbero (id_empleado, dia_semana, hora_inicio, hora_fin) "
                           "values (%s, %s, '09:00', '18:00')", (nuevo, dia))
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="BARBERO_CREADO", id_registro=nuevo, entidad="empleado", nuevos={"correo": correo})
    return await _ficha(conn, jefe, nuevo)


async def _ficha(conn: AsyncConnection, jefe: dict, id_empleado: UUID) -> dict:
    return next(b for b in await listar_equipo(conn, jefe) if b["id_empleado"] == id_empleado)


async def editar_barbero(conn: AsyncConnection, jefe: dict, id_empleado: UUID, d) -> dict:
    await _barbero(conn, jefe, id_empleado)
    c = d.model_dump(exclude_unset=True)
    if "correo" in c:
        c["correo"] = _validar_correo(c["correo"])
    if "telefono" in c and c["telefono"]:
        c["telefono"] = normalizar_telefono(c["telefono"])
    c = {k: v for k, v in c.items() if v is not None or k == "telefono"}
    if c:
        try:
            await conn.execute(f"update empleado set {', '.join(f'{k} = %s' for k in c)} where id_empleado = %s",
                               (*c.values(), id_empleado))
        except errors.UniqueViolation:
            raise HTTPException(409, "Ese correo ya está registrado en el equipo.") from None
        await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                                accion="BARBERO_EDITADO", id_registro=id_empleado, entidad="empleado",
                                nuevos={k: str(v) for k, v in c.items()})
    return await _ficha(conn, jefe, id_empleado)


async def citas_pendientes_de(conn: AsyncConnection, jefe: dict, id_empleado: UUID) -> list[dict]:
    await _barbero(conn, jefe, id_empleado)
    return _limpio(await _afectadas(conn, jefe["id_barberia"], id_empleado=id_empleado))


async def desactivar_barbero(conn: AsyncConnection, jefe: dict, id_empleado: UUID, cancelar: bool) -> int:
    b = await _barbero(conn, jefe, id_empleado, bloquear=True)
    if not b["activo"]:
        raise HTTPException(409, "Ese barbero ya está desactivado.")
    bar = await barberia_activa(conn)
    filas = await _afectadas(conn, jefe["id_barberia"], id_empleado=id_empleado, bloquear=True)
    _exigir_confirmacion(filas, cancelar, f"Desactivar a {b['nombres']}")
    n = await _cancelar(conn, jefe, bar, filas, MSG_BARBERO_FUERA, "CITA_CANCELADA_BARBERO_DESACTIVADO")
    await conn.execute("update empleado set activo = false where id_empleado = %s", (id_empleado,))
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="BARBERO_DESACTIVADO", id_registro=id_empleado, entidad="empleado",
                            anteriores={"activo": True}, nuevos={"activo": False, "citas_canceladas": n})
    return n


async def quitar_barbero(conn: AsyncConnection, jefe: dict, id_empleado: UUID, cancelar: bool) -> int:
    """Lo saca del equipo para siempre (su historial queda): esa persona pasa a entrar como un cliente más."""
    b = await _barbero(conn, jefe, id_empleado, bloquear=True)
    if b["retirado_en"] is not None:
        raise HTTPException(409, "Ese barbero ya no está en el equipo.")
    bar = await barberia_activa(conn)
    filas = await _afectadas(conn, jefe["id_barberia"], id_empleado=id_empleado, bloquear=True)
    _exigir_confirmacion(filas, cancelar, f"Quitar a {b['nombres']} del equipo")
    n = await _cancelar(conn, jefe, bar, filas, MSG_BARBERO_FUERA, "CITA_CANCELADA_BARBERO_RETIRADO")
    await conn.execute("update empleado set activo = false, retirado_en = now() where id_empleado = %s", (id_empleado,))
    await conn.execute("update dispositivo_empleado set activo = false where id_empleado = %s", (id_empleado,))
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="BARBERO_RETIRADO", id_registro=id_empleado, entidad="empleado",
                            anteriores={"activo": b["activo"]}, nuevos={"activo": False, "retirado": True, "citas_canceladas": n})
    return n


async def reactivar_barbero(conn: AsyncConnection, jefe: dict, id_empleado: UUID) -> dict:
    b = await _barbero(conn, jefe, id_empleado, bloquear=True)
    if b["activo"]:
        raise HTTPException(409, "Ese barbero ya está activo.")
    await conn.execute("update empleado set activo = true, retirado_en = null where id_empleado = %s", (id_empleado,))
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="BARBERO_REACTIVADO", id_registro=id_empleado, entidad="empleado",
                            anteriores={"activo": False, "retirado": b["retirado_en"] is not None}, nuevos={"activo": True})
    return await _ficha(conn, jefe, id_empleado)


# Horarios
def _t(txt: str) -> time:
    try:
        h, m = txt.split(":")
        return time(int(h), int(m))
    except ValueError:
        raise HTTPException(422, "Hora inválida.") from None


LIMITE_INICIO = time(5, 0)    # con horas adicionales el turno no empieza antes de esto…
LIMITE_FIN = time(23, 0)      # …ni termina después de esto


def _ampliar(ini: time, fin: time, minutos: int, posicion: str) -> tuple[time, time]:
    """Turno resultante al sumar horas adicionales (misma regla que horario_del_dia en SQL)."""
    dia, d = datetime(2000, 1, 2), timedelta(minutes=minutos)
    if posicion == "INICIO":
        nuevo = max(datetime.combine(dia, ini) - d, datetime.combine(dia, LIMITE_INICIO))
        return min(ini, nuevo.time()), fin
    nuevo = min(datetime.combine(dia, fin) + d, datetime.combine(dia, LIMITE_FIN))
    return ini, max(fin, nuevo.time())


# Horas adicionales con el turno que resulta ese día (horario_del_dia ya las trae sumadas).
SQL_HORA_EXTRA = """select x.id_hora_extra, x.fecha, x.minutos, x.posicion,
       to_char((select min(h.hora_inicio) from horario_del_dia(x.id_empleado, x.fecha) h), 'HH24:MI') as hora_inicio,
       to_char((select max(h.hora_fin) from horario_del_dia(x.id_empleado, x.fecha) h), 'HH24:MI') as hora_fin
from horas_extra_barbero x"""


def _validar_bloques(bloques: list[BloqueHorario]) -> list[tuple[int, time, time]]:
    vistos, salida = set(), []
    for b in bloques:
        ini, fin = _t(b.hora_inicio), _t(b.hora_fin)
        if fin <= ini:
            raise HTTPException(422, "La hora de salida debe ser posterior a la de entrada.")
        if b.dia_semana in vistos:
            raise HTTPException(422, "Cada día solo puede tener un horario.")
        vistos.add(b.dia_semana)
        salida.append((b.dia_semana, ini, fin))
    return salida


async def ver_horario(conn: AsyncConnection, jefe: dict, id_empleado: UUID) -> dict:
    await _barbero(conn, jefe, id_empleado)
    cur = await conn.execute(
        "select dia_semana::int as dia_semana, to_char(hora_inicio, 'HH24:MI') as hora_inicio, "
        "to_char(hora_fin, 'HH24:MI') as hora_fin from horario_barbero where id_empleado = %s and activo "
        "order by dia_semana", (id_empleado,))
    dias = await cur.fetchall()
    bar = await barberia_activa(conn)
    cur = await conn.execute(
        "select fecha, motivo from dia_libre_barbero where id_empleado = %s "
        "and fecha >= (now() at time zone %s)::date order by fecha", (id_empleado, bar["zona_horaria"]))
    dias_libres = await cur.fetchall()
    cur = await conn.execute(
        SQL_HORA_EXTRA + " where x.id_empleado = %s and x.fecha >= (now() at time zone %s)::date "
        "and exists (select 1 from horario_del_dia(x.id_empleado, x.fecha)) order by x.fecha",
        (id_empleado, bar["zona_horaria"]))
    return {"dias": dias, "dias_libres": dias_libres, "horas_extra": await cur.fetchall()}


async def _fuera_del_horario(conn: AsyncConnection, jefe: dict, id_empleado: UUID,
                             bloques: list[tuple[int, time, time]], bloquear: bool = False) -> list[dict]:
    filas = await _afectadas(conn, jefe["id_barberia"], id_empleado=id_empleado, bloquear=bloquear)
    cur = await conn.execute("select fecha, minutos, posicion from horas_extra_barbero where id_empleado = %s",
                             (id_empleado,))
    extras = {r["fecha"]: r for r in await cur.fetchall()}

    def dentro(f: dict) -> bool:
        ex = extras.get(f["fecha_local"])
        for d, i, fin in bloques:
            if d != f["isodow"]:
                continue
            if ex:
                i, fin = _ampliar(i, fin, ex["minutos"], ex["posicion"])
            if i <= f["t_ini"] and f["t_fin"] <= fin:
                return True
        return False
    return [f for f in filas if not dentro(f)]


async def _limpiar_horas_huerfanas(conn: AsyncConnection, id_barberia: UUID) -> None:
    """Borra las horas adicionales que quedaron sin turno que ampliar (el barbero ya no trabaja ese día)."""
    await conn.execute(
        "delete from horas_extra_barbero x using empleado e where e.id_empleado = x.id_empleado "
        "and e.id_barberia = %s and not exists (select 1 from horario_del_dia(x.id_empleado, x.fecha))",
        (id_barberia,))


async def horario_afectadas(conn: AsyncConnection, jefe: dict, id_empleado: UUID, dias: list[BloqueHorario]) -> list[dict]:
    await _barbero(conn, jefe, id_empleado)
    return _limpio(await _fuera_del_horario(conn, jefe, id_empleado, _validar_bloques(dias)))


async def guardar_horario(conn: AsyncConnection, jefe: dict, id_empleado: UUID,
                          dias: list[BloqueHorario], cancelar: bool) -> int:
    b = await _barbero(conn, jefe, id_empleado, bloquear=True)
    bloques = _validar_bloques(dias)
    bar = await barberia_activa(conn)
    afectadas = await _fuera_del_horario(conn, jefe, id_empleado, bloques, bloquear=True)
    _exigir_confirmacion(afectadas, cancelar, f"El nuevo horario de {b['nombres']}")
    n = await _cancelar(conn, jefe, bar, afectadas, MSG_HORARIO, "CITA_CANCELADA_CAMBIO_HORARIO")
    await conn.execute("delete from horario_barbero where id_empleado = %s", (id_empleado,))
    for dia, ini, fin in bloques:
        await conn.execute("insert into horario_barbero (id_empleado, dia_semana, hora_inicio, hora_fin) "
                           "values (%s, %s, %s, %s)", (id_empleado, dia, ini, fin))
    await _limpiar_horas_huerfanas(conn, jefe["id_barberia"])
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="HORARIO_BARBERO_CAMBIADO", id_registro=id_empleado, entidad="horario_barbero",
                            nuevos={"dias": [f"{d}:{i:%H:%M}-{f:%H:%M}" for d, i, f in bloques], "citas_canceladas": n})
    return n


async def hoy_local(conn: AsyncConnection) -> date:
    return await _hoy(conn, (await barberia_activa(conn))["zona_horaria"])


async def _hoy(conn: AsyncConnection, zona: str) -> date:
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (zona,))
    return (await cur.fetchone())["hoy"]


async def dia_libre_afectadas(conn: AsyncConnection, jefe: dict, id_empleado: UUID, fecha: date) -> list[dict]:
    await _barbero(conn, jefe, id_empleado)
    return _limpio(await _afectadas(conn, jefe["id_barberia"], id_empleado=id_empleado, fecha=fecha))


async def agregar_dia_libre(conn: AsyncConnection, jefe: dict, id_empleado: UUID, fecha: date,
                            motivo: str | None, cancelar: bool) -> int:
    b = await _barbero(conn, jefe, id_empleado, bloquear=True)
    bar = await barberia_activa(conn)
    if fecha < await _hoy(conn, bar["zona_horaria"]):
        raise HTTPException(422, "Elige una fecha de hoy en adelante.")
    cur = await conn.execute("select 1 from dia_libre_barbero where id_empleado = %s and fecha = %s", (id_empleado, fecha))
    if await cur.fetchone():
        raise HTTPException(409, "Ese día ya está marcado como libre para este barbero.")
    filas = await _afectadas(conn, jefe["id_barberia"], id_empleado=id_empleado, fecha=fecha, bloquear=True)
    _exigir_confirmacion(filas, cancelar, f"El día libre de {b['nombres']}")
    n = await _cancelar(conn, jefe, bar, filas, MSG_BARBERO_DIA, "CITA_CANCELADA_DIA_LIBRE")
    await conn.execute("delete from horario_especial where id_empleado = %s and fecha = %s", (id_empleado, fecha))
    await conn.execute("delete from horas_extra_barbero where id_empleado = %s and fecha = %s", (id_empleado, fecha))
    await conn.execute("insert into dia_libre_barbero (id_empleado, fecha, motivo, creado_por) values (%s,%s,%s,%s)",
                       (id_empleado, fecha, motivo, jefe["id_empleado"]))
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="DIA_LIBRE_BARBERO", id_registro=id_empleado, entidad="dia_libre_barbero",
                            nuevos={"fecha": fecha.isoformat(), "citas_canceladas": n}, motivo=motivo)
    return n


async def listar_dias_libres(conn: AsyncConnection, jefe: dict) -> list[dict]:
    """Descansos de todos los barberos activos desde hoy (para la pantalla Calendario)."""
    bar = await barberia_activa(conn)
    cur = await conn.execute(
        "select l.fecha, l.motivo, l.id_empleado, e.nombres as barbero from dia_libre_barbero l "
        "join empleado e on e.id_empleado = l.id_empleado "
        "where e.id_barberia = %s and e.activo and l.fecha >= (now() at time zone %s)::date "
        "order by l.fecha, e.nombres", (jefe["id_barberia"], bar["zona_horaria"]))
    return await cur.fetchall()


async def quitar_dia_libre(conn: AsyncConnection, jefe: dict, id_empleado: UUID, fecha: date) -> None:
    await _barbero(conn, jefe, id_empleado)
    cur = await conn.execute("delete from dia_libre_barbero where id_empleado = %s and fecha = %s returning 1",
                             (id_empleado, fecha))
    if await cur.fetchone() is None:
        raise HTTPException(404, "Ese día no estaba marcado como libre.")


# Días cerrados (toda la barbería)
async def listar_cerrados(conn: AsyncConnection, jefe: dict) -> list[dict]:
    bar = await barberia_activa(conn)
    cur = await conn.execute("select fecha, motivo from dia_no_laborable where id_barberia = %s "
                             "and fecha >= (now() at time zone %s)::date order by fecha",
                             (jefe["id_barberia"], bar["zona_horaria"]))
    return await cur.fetchall()


async def cerrado_afectadas(conn: AsyncConnection, jefe: dict, fecha: date) -> list[dict]:
    return _limpio(await _afectadas(conn, jefe["id_barberia"], fecha=fecha))


async def cerrar_dia(conn: AsyncConnection, jefe: dict, fecha: date, motivo: str | None, cancelar: bool) -> int:
    bar = await barberia_activa(conn)
    if fecha < await _hoy(conn, bar["zona_horaria"]):
        raise HTTPException(422, "Elige una fecha de hoy en adelante.")
    cur = await conn.execute("select 1 from dia_no_laborable where id_barberia = %s and fecha = %s",
                             (jefe["id_barberia"], fecha))
    if await cur.fetchone():
        raise HTTPException(409, "Ese día ya está cerrado.")
    filas = await _afectadas(conn, jefe["id_barberia"], fecha=fecha, bloquear=True)
    _exigir_confirmacion(filas, cancelar, "Cerrar ese día")
    n = await _cancelar(conn, jefe, bar, filas, MSG_DIA_CERRADO, "CITA_CANCELADA_DIA_CERRADO")
    await conn.execute("delete from horario_especial where id_barberia = %s and fecha = %s",
                       (jefe["id_barberia"], fecha))   # el cierre gana: el horario especial de ese día ya no aplica
    await conn.execute("delete from horas_extra_barbero x using empleado e where e.id_empleado = x.id_empleado "
                       "and e.id_barberia = %s and x.fecha = %s", (jefe["id_barberia"], fecha))
    await conn.execute("insert into dia_no_laborable (id_barberia, fecha, motivo, creado_por) values (%s,%s,%s,%s)",
                       (jefe["id_barberia"], fecha, motivo, jefe["id_empleado"]))
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="DIA_CERRADO", id_registro=jefe["id_barberia"], entidad="dia_no_laborable",
                            nuevos={"fecha": fecha.isoformat(), "citas_canceladas": n}, motivo=motivo)
    return n


async def abrir_dia(conn: AsyncConnection, jefe: dict, fecha: date) -> None:
    cur = await conn.execute("delete from dia_no_laborable where id_barberia = %s and fecha = %s returning 1",
                             (jefe["id_barberia"], fecha))
    if await cur.fetchone() is None:
        raise HTTPException(404, "Ese día no estaba cerrado.")


# Horarios especiales (por fecha)
SQL_ESPECIAL = """
select h.id_horario_especial, h.fecha, to_char(h.hora_inicio, 'HH24:MI') as hora_inicio,
       to_char(h.hora_fin, 'HH24:MI') as hora_fin, h.motivo, h.id_empleado,
       e.nombres as barbero
from horario_especial h left join empleado e on e.id_empleado = h.id_empleado
where h.id_barberia = %s"""


async def listar_horarios_especiales(conn: AsyncConnection, jefe: dict) -> list[dict]:
    bar = await barberia_activa(conn)
    cur = await conn.execute(
        SQL_ESPECIAL + " and h.fecha >= (now() at time zone %s)::date order by h.fecha, e.nombres nulls first",
        (jefe["id_barberia"], bar["zona_horaria"]))
    return await cur.fetchall()


async def _validar_especial(conn: AsyncConnection, jefe: dict, d) -> tuple[time, time, dict | None]:
    ini, fin = _t(d.hora_inicio), _t(d.hora_fin)
    if fin <= ini:
        raise HTTPException(422, "La hora de salida debe ser posterior a la de entrada.")
    bar = await barberia_activa(conn)
    if d.fecha < await _hoy(conn, bar["zona_horaria"]):
        raise HTTPException(422, "Elige una fecha de hoy en adelante.")
    barbero = None
    if d.id_empleado is not None:
        barbero = await _barbero(conn, jefe, d.id_empleado, bloquear=True)
        if not barbero["activo"]:
            raise HTTPException(409, "Ese barbero está desactivado.")
        cur = await conn.execute("select 1 from dia_libre_barbero where id_empleado = %s and fecha = %s",
                                 (d.id_empleado, d.fecha))
        if await cur.fetchone():
            raise HTTPException(409, f"{barbero['nombres']} tiene ese día libre. Quita el día libre primero.")
    cur = await conn.execute("select 1 from dia_no_laborable where id_barberia = %s and fecha = %s",
                             (jefe["id_barberia"], d.fecha))
    if await cur.fetchone():
        raise HTTPException(409, "Ese día la barbería está cerrada. Reábrela primero.")
    cur = await conn.execute(
        "select 1 from horario_especial where id_barberia = %s and fecha = %s and id_empleado is not distinct from %s",
        (jefe["id_barberia"], d.fecha, d.id_empleado))
    if await cur.fetchone():
        raise HTTPException(409, "Ese día ya tiene un horario especial para "
                                 + ("este barbero." if d.id_empleado else "toda la barbería.")
                                 + " Quítalo y crea el nuevo.")
    return ini, fin, barbero


async def _insertar_especial(conn: AsyncConnection, jefe: dict, d, ini: time, fin: time) -> UUID:
    cur = await conn.execute(
        "insert into horario_especial (id_barberia, id_empleado, fecha, hora_inicio, hora_fin, motivo, creado_por) "
        "values (%s,%s,%s,%s,%s,%s,%s) returning id_horario_especial",
        (jefe["id_barberia"], d.id_empleado, d.fecha, ini, fin, d.motivo, jefe["id_empleado"]))
    return (await cur.fetchone())["id_horario_especial"]


async def especial_afectadas(conn: AsyncConnection, jefe: dict, d) -> list[dict]:
    """Vista previa: qué citas quedarían fuera si se crea ese horario (no deja nada guardado)."""
    ini, fin, _ = await _validar_especial(conn, jefe, d)
    async with conn.transaction(force_rollback=True):
        await _insertar_especial(conn, jefe, d, ini, fin)
        return _limpio(await _afectadas(conn, jefe["id_barberia"], fecha=d.fecha, fuera_de_horario=True))


async def crear_horario_especial(conn: AsyncConnection, jefe: dict, d) -> int:
    ini, fin, barbero = await _validar_especial(conn, jefe, d)
    bar = await barberia_activa(conn)
    id_nuevo = await _insertar_especial(conn, jefe, d, ini, fin)
    filas = await _afectadas(conn, jefe["id_barberia"], fecha=d.fecha, bloquear=True, fuera_de_horario=True)
    _exigir_confirmacion(filas, d.cancelar_afectadas, "Ese horario especial")
    n = await _cancelar(conn, jefe, bar, filas, MSG_HORARIO_ESPECIAL, "CITA_CANCELADA_HORARIO_ESPECIAL")
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="HORARIO_ESPECIAL_CREADO", id_registro=id_nuevo, entidad="horario_especial",
                            nuevos={"fecha": d.fecha.isoformat(), "horario": f"{ini:%H:%M}-{fin:%H:%M}",
                                    "barbero": barbero["nombres"] if barbero else "TODOS", "citas_canceladas": n},
                            motivo=d.motivo)
    return n


async def _especial(conn: AsyncConnection, jefe: dict, id_horario: UUID) -> dict:
    cur = await conn.execute(SQL_ESPECIAL + " and h.id_horario_especial = %s for update of h",
                             (jefe["id_barberia"], id_horario))
    f = await cur.fetchone()
    if f is None:
        raise HTTPException(404, "No encontramos ese horario especial.")
    return f


async def quitar_afectadas(conn: AsyncConnection, jefe: dict, id_horario: UUID) -> list[dict]:
    esp = await _especial(conn, jefe, id_horario)
    async with conn.transaction(force_rollback=True):
        await conn.execute("delete from horario_especial where id_horario_especial = %s", (id_horario,))
        return _limpio(await _afectadas(conn, jefe["id_barberia"], fecha=esp["fecha"], fuera_de_horario=True))


async def quitar_horario_especial(conn: AsyncConnection, jefe: dict, id_horario: UUID, cancelar: bool) -> int:
    esp = await _especial(conn, jefe, id_horario)
    bar = await barberia_activa(conn)
    await conn.execute("delete from horario_especial where id_horario_especial = %s", (id_horario,))
    filas = await _afectadas(conn, jefe["id_barberia"], fecha=esp["fecha"], bloquear=True, fuera_de_horario=True)
    _exigir_confirmacion(filas, cancelar, "Quitar ese horario especial")
    n = await _cancelar(conn, jefe, bar, filas, MSG_HORARIO_ESPECIAL, "CITA_CANCELADA_HORARIO_ESPECIAL")
    await _limpiar_horas_huerfanas(conn, jefe["id_barberia"])
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="HORARIO_ESPECIAL_QUITADO", id_registro=id_horario, entidad="horario_especial",
                            anteriores={"fecha": esp["fecha"].isoformat(),
                                        "horario": f"{esp['hora_inicio']}-{esp['hora_fin']}"},
                            nuevos={"citas_canceladas": n})
    return n


# Horas adicionales de un barbero (un solo día)
def _duracion(minutos: int) -> str:
    h, m = divmod(minutos, 60)
    return f"{h} h {m} min" if h and m else f"{h} h" if h else f"{m} min"


async def _validar_hora_extra(conn: AsyncConnection, jefe: dict, b: dict, fecha: date, minutos: int,
                              posicion: str) -> None:
    if minutos % 30:
        raise HTTPException(422, "Elige las horas adicionales de 30 en 30 minutos.")
    if not b["activo"]:
        raise HTTPException(409, f"{b['nombres']} está desactivado.")
    bar = await barberia_activa(conn)
    if fecha < await _hoy(conn, bar["zona_horaria"]):
        raise HTTPException(422, "Elige una fecha de hoy en adelante.")
    cur = await conn.execute("select 1 from dia_no_laborable where id_barberia = %s and fecha = %s",
                             (jefe["id_barberia"], fecha))
    if await cur.fetchone():
        raise HTTPException(409, "Ese día la barbería está cerrada. Elige otro día.")
    cur = await conn.execute("select 1 from dia_libre_barbero where id_empleado = %s and fecha = %s",
                             (b["id_empleado"], fecha))
    if await cur.fetchone():
        raise HTTPException(409, f"{b['nombres']} tiene ese día libre. Elige otro día.")
    cur = await conn.execute("select 1 from horas_extra_barbero where id_empleado = %s and fecha = %s",
                             (b["id_empleado"], fecha))
    if await cur.fetchone():
        raise HTTPException(409, "Ese día ya tiene horas adicionales. Quítalas y agrega las nuevas.")
    cur = await conn.execute("select min(hora_inicio) as ini, max(hora_fin) as fin "
                             "from horario_del_dia(%s, %s)", (b["id_empleado"], fecha))
    turno = await cur.fetchone()
    if turno["ini"] is None:
        raise HTTPException(409, f"{b['nombres']} no trabaja ese día, así que no hay turno que ampliar. Elige otro día.")
    dia, d = datetime(2000, 1, 2), timedelta(minutes=minutos)
    if posicion == "FINAL" and datetime.combine(dia, turno["fin"]) + d > datetime.combine(dia, LIMITE_FIN):
        raise HTTPException(422, f"Con {_duracion(minutos)} más el turno terminaría después de las "
                                 f"{LIMITE_FIN:%H:%M}. Elige menos tiempo.")
    if posicion == "INICIO" and datetime.combine(dia, turno["ini"]) - d < datetime.combine(dia, LIMITE_INICIO):
        raise HTTPException(422, f"Con {_duracion(minutos)} más el turno empezaría antes de las "
                                 f"{LIMITE_INICIO:%H:%M}. Elige menos tiempo.")


async def agregar_hora_extra(conn: AsyncConnection, jefe: dict, id_empleado: UUID, fecha: date,
                             minutos: int, posicion: str) -> dict:
    b = await _barbero(conn, jefe, id_empleado, bloquear=True)
    await _validar_hora_extra(conn, jefe, b, fecha, minutos, posicion)
    try:
        cur = await conn.execute(
            "insert into horas_extra_barbero (id_empleado, fecha, minutos, posicion, creado_por) "
            "values (%s,%s,%s,%s,%s) returning id_hora_extra",
            (id_empleado, fecha, minutos, posicion, jefe["id_empleado"]))
    except errors.UniqueViolation:
        raise HTTPException(409, "Ese día ya tiene horas adicionales. Quítalas y agrega las nuevas.") from None
    id_nuevo = (await cur.fetchone())["id_hora_extra"]
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="HORAS_EXTRA_AGREGADAS", id_registro=id_nuevo, entidad="horas_extra_barbero",
                            nuevos={"fecha": fecha.isoformat(), "minutos": minutos, "posicion": posicion,
                                    "barbero": b["nombres"]})
    cur = await conn.execute(SQL_HORA_EXTRA + " where x.id_hora_extra = %s", (id_nuevo,))
    return await cur.fetchone()


async def _hora_extra(conn: AsyncConnection, jefe: dict, id_empleado: UUID, id_hora_extra: UUID) -> dict:
    await _barbero(conn, jefe, id_empleado)
    cur = await conn.execute(
        "select id_hora_extra, fecha, minutos, posicion from horas_extra_barbero "
        "where id_hora_extra = %s and id_empleado = %s for update", (id_hora_extra, id_empleado))
    f = await cur.fetchone()
    if f is None:
        raise HTTPException(404, "No encontramos esas horas adicionales.")
    return f


async def hora_extra_quitar_afectadas(conn: AsyncConnection, jefe: dict, id_empleado: UUID,
                                      id_hora_extra: UUID) -> list[dict]:
    """Vista previa: citas que quedarían fuera del turno si se quitan esas horas (no deja nada guardado)."""
    ex = await _hora_extra(conn, jefe, id_empleado, id_hora_extra)
    async with conn.transaction(force_rollback=True):
        await conn.execute("delete from horas_extra_barbero where id_hora_extra = %s", (id_hora_extra,))
        return _limpio(await _afectadas(conn, jefe["id_barberia"], id_empleado=id_empleado, fecha=ex["fecha"],
                                        fuera_de_horario=True))


async def quitar_hora_extra(conn: AsyncConnection, jefe: dict, id_empleado: UUID, id_hora_extra: UUID,
                            cancelar: bool) -> int:
    ex = await _hora_extra(conn, jefe, id_empleado, id_hora_extra)
    bar = await barberia_activa(conn)
    await conn.execute("delete from horas_extra_barbero where id_hora_extra = %s", (id_hora_extra,))
    filas = await _afectadas(conn, jefe["id_barberia"], id_empleado=id_empleado, fecha=ex["fecha"],
                             bloquear=True, fuera_de_horario=True)
    _exigir_confirmacion(filas, cancelar, "Quitar esas horas adicionales")
    n = await _cancelar(conn, jefe, bar, filas, MSG_HORAS_EXTRA, "CITA_CANCELADA_HORAS_EXTRA")
    await eventos.auditoria(conn, id_barberia=jefe["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="HORAS_EXTRA_QUITADAS", id_registro=id_hora_extra, entidad="horas_extra_barbero",
                            anteriores={"fecha": ex["fecha"].isoformat(), "minutos": ex["minutos"],
                                        "posicion": ex["posicion"]},
                            nuevos={"citas_canceladas": n})
    return n
