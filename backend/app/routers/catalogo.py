from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from ..config import get_settings
from ..esquemas import (
    BarberiaOut,
    BarberoOut,
    CatalogoOut,
    DisponibilidadOut,
    EstiloOut,
    HorarioOut,
    ServicioOut,
)
from ..fechas import hhmm
from ..seguridad import ClienteActual, Conn
from ..servicios import citas as svc

router = APIRouter(tags=["catálogo"])


@router.get("/catalogo", response_model=CatalogoOut)
async def catalogo(conn: Conn, _cliente: ClienteActual):
    s = get_settings()
    bar = await svc.barberia_activa(conn)
    idb = bar["id_barberia"]

    cur = await conn.execute(
        """select s.id_servicio, s.nombre, s.descripcion, s.duracion_minutos, s.precio_actual as precio,
                  s.precio_min, s.precio_max, s.incluye_cabello, s.incluye_barba, s.es_personalizado as personalizado, s.es_combo as combo,
                  coalesce((select array_agg(c.nombre order by c.nombre)
                            from servicio_combo_item i join servicio c on c.id_servicio = i.id_servicio
                            where i.id_combo = s.id_servicio), '{}') as incluye,
                  coalesce((select array_agg(i.id_servicio) from servicio_combo_item i
                            where i.id_combo = s.id_servicio), '{}') as incluye_ids,
                  case when s.es_combo then
                    greatest((select sum(c.precio_actual) from servicio_combo_item i
                              join servicio c on c.id_servicio = i.id_servicio
                              where i.id_combo = s.id_servicio) - s.precio_actual, 0) end as ahorro
           from servicio s where s.id_barberia = %s and s.activo and not s.es_simulacion_ia
             and not exists (select 1 from servicio_combo_item i join servicio c on c.id_servicio = i.id_servicio
                             where i.id_combo = s.id_servicio and not c.activo)
           order by s.es_personalizado, s.es_combo, (s.incluye_barba and not s.incluye_cabello), s.nombre""", (idb,))
    servicios = await cur.fetchall()

    cur = await conn.execute(
        "select id_estilo, nombre, zona::text as zona, "
        "case when imagen is not null then '/estilos/' || id_estilo || '/imagen?v=' || "
        "floor(extract(epoch from imagen_fecha))::bigint end as imagen_url "
        "from estilo_corte where id_barberia = %s and activo order by orden, nombre", (idb,))
    estilos = await cur.fetchall()

    cur = await conn.execute(
        "select e.id_empleado, e.nombres, e.apellidos, "
        "coalesce((select array_agg(l.fecha order by l.fecha) from dia_libre_barbero l "
        "where l.id_empleado = e.id_empleado and l.fecha >= (now() at time zone %s)::date), '{}') as dias_libres "
        "from empleado e where e.id_barberia = %s and e.activo and e.rol = 'BARBERO' order by e.nombres",
        (bar["zona_horaria"], idb))
    barberos = [
        BarberoOut(**b, iniciales=(b["nombres"][:1] + b["apellidos"][:1]).upper())
        for b in await cur.fetchall()
    ]

    cur = await conn.execute(
        "select fecha from dia_no_laborable "
        "where id_barberia = %s and fecha >= (now() at time zone %s)::date order by fecha",
        (idb, bar["zona_horaria"]))
    dias = [f["fecha"] for f in await cur.fetchall()]
    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (bar["zona_horaria"],))
    hoy = (await cur.fetchone())["hoy"]

    return CatalogoOut(
        barberia=BarberiaOut(nombre=bar["nombre"], zona_horaria=bar["zona_horaria"], hoy=hoy,
                             paso_grilla_minutos=s.paso_grilla_minutos,
                             dias_reserva_max=s.dias_reserva_max),
        servicios=[ServicioOut(**x) for x in servicios],
        estilos=[EstiloOut(**x) for x in estilos],
        barberos=barberos,
        dias_no_laborables=dias,
    )


@router.get("/disponibilidad", response_model=DisponibilidadOut)
async def disponibilidad(
    conn: Conn,
    cliente: ClienteActual,
    id_empleado: UUID,
    fecha: date,
    id_servicio: UUID | None = None,
    ids_servicio: list[UUID] = Query(default=[], description="Uno o varios servicios (se suma la duración)."),
    excluir_cita: UUID | None = Query(default=None, description="Para reprogramar: ignora esta cita."),
):
    s = get_settings()
    bar = await svc.barberia_activa(conn)
    zona = bar["zona_horaria"]
    ids = ids_servicio or ([id_servicio] if id_servicio else [])
    duracion = sum(x["duracion_minutos"] for x in await svc.resolver_servicios(conn, bar["id_barberia"], ids))
    emp = await svc.barbero_activo(conn, bar["id_barberia"], id_empleado)

    cur = await conn.execute("select (now() at time zone %s)::date as hoy", (zona,))
    hoy = (await cur.fetchone())["hoy"]
    if fecha < hoy or fecha > hoy + timedelta(days=s.dias_reserva_max):
        raise HTTPException(422, "Esa fecha está fuera del rango de reservas.")

    # Solo se honra excluir_cita si la cita es del propio cliente.
    if excluir_cita is not None:
        cur = await conn.execute(
            "select 1 from cita where id_cita = %s and id_cliente = %s",
            (excluir_cita, cliente["id_cliente"]))
        if await cur.fetchone() is None:
            excluir_cita = None

    cur = await conn.execute(
        "select inicio, disponible from slots_disponibles(%s::uuid, %s::date, %s::int, %s::int, %s::uuid, true)",
        (emp["id_empleado"], fecha, duracion, s.paso_grilla_minutos, excluir_cita))
    return DisponibilidadOut(
        fecha=fecha,
        horarios=[HorarioOut(inicio=f["inicio"], hora=hhmm(f["inicio"], zona),
                             disponible=f["disponible"]) for f in await cur.fetchall()],
    )
