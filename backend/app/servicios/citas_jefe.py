"""El jefe agenda una cita para un cliente de mostrador. Reglas acordadas con la ingeniera: solo servicios normales del catálogo
(sin IA ni «personalizado») y tipo de corte opcional.

La cita se guarda como cualquier otra, a nombre de la cuenta interna «Mostrador» (un `cliente` sin acceso a la app); el nombre y
el celular del cliente van en la cita. El barbero recibe su aviso y queda historial y auditoría con el jefe como autor.
"""
from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from psycopg import AsyncConnection, errors

from ..config import get_settings
from ..esquemas import JefeCitaCrear
from ..fechas import etiqueta_corta
from ..telefonos import normalizar_telefono
from . import citas as svc
from . import eventos
from . import personal

CORREO_MOSTRADOR = "mostrador@barb.local"


async def cliente_mostrador(conn: AsyncConnection) -> UUID:
    """La cuenta interna de mostrador. Se crea sola la primera vez; no puede iniciar sesión (inactiva)."""
    cur = await conn.execute("select id_cliente from cliente where correo = %s", (CORREO_MOSTRADOR,))
    fila = await cur.fetchone()
    if fila:
        return fila["id_cliente"]
    cur = await conn.execute(
        "insert into cliente (correo, nombres, activo) values (%s, 'Mostrador', false) "
        "on conflict (correo) do update set nombres = cliente.nombres returning id_cliente", (CORREO_MOSTRADOR,))
    return (await cur.fetchone())["id_cliente"]


async def catalogo(conn: AsyncConnection) -> dict:
    s = get_settings()
    bar = await svc.barberia_activa(conn)
    idb = bar["id_barberia"]
    cur = await conn.execute(
        """select s.id_servicio, s.nombre, s.descripcion, s.duracion_minutos, s.precio_actual as precio,
                  s.precio_min, s.precio_max, s.incluye_cabello, s.incluye_barba, s.es_personalizado as personalizado,
                  s.es_combo as combo, k.nombre as categoria,
                  coalesce((select array_agg(c.nombre order by c.nombre)
                            from servicio_combo_item i join servicio c on c.id_servicio = i.id_servicio
                            where i.id_combo = s.id_servicio), '{}') as incluye,
                  coalesce((select array_agg(i.id_servicio) from servicio_combo_item i
                            where i.id_combo = s.id_servicio), '{}') as incluye_ids,
                  case when s.es_combo then
                    greatest((select sum(c.precio_actual) from servicio_combo_item i
                              join servicio c on c.id_servicio = i.id_servicio
                              where i.id_combo = s.id_servicio) - s.precio_actual, 0) end as ahorro
           from servicio s left join categoria_servicio k on k.id_categoria = s.id_categoria
           where s.id_barberia = %s and s.activo and not s.es_simulacion_ia and not s.es_personalizado
             and not exists (select 1 from servicio_combo_item i join servicio c on c.id_servicio = i.id_servicio
                             where i.id_combo = s.id_servicio and not c.activo)
           order by s.es_combo, (s.incluye_barba and not s.incluye_cabello), s.nombre""", (idb,))
    servicios = await cur.fetchall()
    cur = await conn.execute(
        "select nombre from categoria_servicio where id_barberia = %s and activa order by nombre", (idb,))
    categorias = [f["nombre"] for f in await cur.fetchall()]
    cur = await conn.execute(
        "select e.id_empleado, e.nombres, e.apellidos, "
        "coalesce((select array_agg(l.fecha order by l.fecha) from dia_libre_barbero l "
        "where l.id_empleado = e.id_empleado and l.fecha >= (now() at time zone %s)::date), '{}') as dias_libres "
        "from empleado e where e.id_barberia = %s and e.activo and e.rol = 'BARBERO' order by e.nombres",
        (bar["zona_horaria"], idb))
    barberos = [{**b, "iniciales": (b["nombres"][:1] + b["apellidos"][:1]).upper()} for b in await cur.fetchall()]
    cur = await conn.execute(
        "select fecha from dia_no_laborable where id_barberia = %s and fecha >= (now() at time zone %s)::date "
        "order by fecha", (idb, bar["zona_horaria"]))
    dias = [f["fecha"] for f in await cur.fetchall()]
    cur = await conn.execute(
        "select id_estilo, nombre, zona::text as zona, "
        "case when imagen is not null then '/estilos/' || id_estilo || '/imagen?v=' || "
        "floor(extract(epoch from imagen_fecha))::bigint end as imagen_url "
        "from estilo_corte where id_barberia = %s and activo order by orden, nombre", (idb,))
    estilos = await cur.fetchall()
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (bar["zona_horaria"],))
    hoy = (await cur.fetchone())["hoy"]
    return {
        "barberia": {"nombre": bar["nombre"], "zona_horaria": bar["zona_horaria"], "hoy": hoy,
                     "paso_grilla_minutos": s.paso_grilla_minutos, "dias_reserva_max": s.dias_reserva_max},
        "categorias": categorias, "servicios": servicios, "barberos": barberos, "dias_no_laborables": dias,
        "estilos": estilos,
    }


async def crear(conn: AsyncConnection, jefe: dict, d: JefeCitaCrear) -> dict:
    bar = await svc.barberia_activa(conn)
    lista = await svc.resolver_servicios(conn, bar["id_barberia"], d.ids_servicio)
    if any(x["es_personalizado"] for x in lista):
        raise HTTPException(422, "El jefe agenda solo servicios del catálogo (sin «personalizado»).")
    srv = lista[0]
    duracion, precio, por_confirmar = svc.totales(lista)
    emp = await svc.barbero_activo(conn, bar["id_barberia"], d.id_empleado)
    if d.id_estilo:
        cur = await conn.execute(
            "select 1 from estilo_corte where id_estilo = %s and id_barberia = %s and activo",
            (d.id_estilo, bar["id_barberia"]))
        if await cur.fetchone() is None:
            raise HTTPException(422, "Ese tipo de corte no está disponible.")
    contacto = normalizar_telefono(d.telefono)
    await svc.validar_horario(conn, bar, emp["id_empleado"], d.inicio, duracion)
    fin = d.inicio + timedelta(minutes=duracion)
    id_cliente = await cliente_mostrador(conn)

    try:
        cur = await conn.execute(
            """insert into cita
                 (id_barberia, id_cliente, alias_cliente, telefono_contacto, id_empleado, id_servicio, id_estilo,
                  fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final, precio_por_confirmar)
               values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) returning id_cita""",
            (bar["id_barberia"], id_cliente, d.cliente, contacto, emp["id_empleado"], srv["id_servicio"],
             d.id_estilo, d.inicio, fin, duracion, precio, por_confirmar))
    except errors.ExclusionViolation:
        raise HTTPException(409, svc.MSG_HORARIO) from None
    id_cita = (await cur.fetchone())["id_cita"]
    await svc.guardar_lineas(conn, id_cita, lista)

    nuevos = {"inicio": d.inicio.isoformat(), "id_empleado": str(emp["id_empleado"]),
              "id_servicio": str(srv["id_servicio"]), "ids_servicio": [str(x["id_servicio"]) for x in lista],
              "duracion_minutos": duracion, "precio": str(precio), "agendada_por": "JEFE", "cliente": d.cliente,
              "id_estilo": str(d.id_estilo) if d.id_estilo else None}
    await eventos.historial(conn, id_cita=id_cita, tipo_evento="CREACION", id_empleado=jefe["id_empleado"],
                            nuevos=nuevos)
    await eventos.auditoria(conn, id_barberia=bar["id_barberia"], id_empleado=jefe["id_empleado"],
                            accion="CITA_CREADA_POR_JEFE", id_registro=id_cita, nuevos=nuevos)
    await eventos.avisar_empleado(
        conn, id_empleado=emp["id_empleado"], id_cita=id_cita, tipo="NUEVA_CITA", titulo="Nueva cita",
        detalle=f"{d.cliente} · {svc.nombres(lista)} · {etiqueta_corta(d.inicio, bar['zona_horaria'])} · "
                "Agendada por el jefe")
    return await personal.detalle(conn, jefe, id_cita)


async def agenda_dia(conn: AsyncConnection, fecha) -> dict:
    """Todas las citas de un día (de todos los barberos), en orden de hora, para la Agenda del jefe."""
    from decimal import Decimal
    bar = await svc.barberia_activa(conn)
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (bar["zona_horaria"],))
    hoy = (await cur.fetchone())["hoy"]
    dia = fecha or hoy
    cur = await conn.execute(
        personal.SQL_PERSONAL + " where c.id_barberia = %s and (c.fecha_hora_inicio at time zone b.zona_horaria)::date = %s "
        "order by c.fecha_hora_inicio, c.estado = 'CANCELADA'", (bar["id_barberia"], dia))
    citas = await cur.fetchall()
    cur = await conn.execute(
        "select e.id_empleado, e.nombres from empleado e where e.id_barberia = %s and e.rol = 'BARBERO' "
        "and (e.activo or exists (select 1 from cita c where c.id_empleado = e.id_empleado "
        "and (c.fecha_hora_inicio at time zone %s)::date = %s)) order by e.nombres",
        (bar["id_barberia"], bar["zona_horaria"], dia))
    barberos = [{**b, "citas": sum(1 for c in citas if c["id_empleado"] == b["id_empleado"] and c["estado"] != "CANCELADA")}
                for b in await cur.fetchall()]
    cerrado = None
    cur = await conn.execute("select 1 from dia_no_laborable where id_barberia = %s and fecha = %s", (bar["id_barberia"], dia))
    if await cur.fetchone():
        cerrado = "Hoy la barbería no atiende." if dia == hoy else "La barbería no atiende ese día."

    def cuenta(est: str) -> int:
        return sum(1 for c in citas if c["estado"] == est)
    return {
        "fecha": dia, "es_hoy": dia == hoy, "cerrado": cerrado, "barberos": barberos, "citas": citas,
        "resumen": {"total": len(citas) - cuenta("CANCELADA"), "por_atender": cuenta("POR_ATENDER"),
                    "atendidas": cuenta("ATENDIDO"), "no_asistio": cuenta("NO_ASISTIO"),
                    "canceladas": cuenta("CANCELADA"),
                    "ingresos": sum((c["precio"] for c in citas if c["estado"] == "ATENDIDO"), Decimal("0"))},
    }
