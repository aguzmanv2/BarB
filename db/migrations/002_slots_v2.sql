-- =====================================================================
-- Migración 002 · slots_disponibles v2
-- Solo hace falta si ya habías ejecutado la v1 de 01_schema.sql.
-- Añade:
--   p_excluir_cita     -> reprogramar sin que la cita se bloquee a sí misma
--   p_incluir_ocupados -> devolver también los horarios ocupados (tachados)
--   columna `disponible` en el resultado
-- =====================================================================
drop function if exists public.slots_disponibles(uuid, date, integer, integer);

create function public.slots_disponibles(
  p_id_empleado       uuid,
  p_fecha             date,
  p_duracion_minutos  integer,
  p_paso_minutos      integer default 30,
  p_excluir_cita      uuid default null,
  p_incluir_ocupados  boolean default false
) returns table (inicio timestamptz, fin timestamptz, disponible boolean)
language sql stable as $$
  with emp as (
    select e.id_empleado, e.id_barberia, b.zona_horaria
    from empleado e
    join barberia b on b.id_barberia = e.id_barberia
    where e.id_empleado = p_id_empleado and e.activo and b.activa
  ),
  ventanas as (
    select (p_fecha + h.hora_inicio) at time zone emp.zona_horaria as v_ini,
           (p_fecha + h.hora_fin)    at time zone emp.zona_horaria as v_fin
    from emp
    join horario_barbero h
      on h.id_empleado = emp.id_empleado
     and h.activo
     and h.dia_semana = extract(isodow from p_fecha)
    where not exists (
      select 1 from dia_no_laborable d
      where d.id_barberia = emp.id_barberia and d.fecha = p_fecha)
  ),
  candidatos as (
    select g as ini, g + make_interval(mins => p_duracion_minutos) as fin_
    from ventanas v
    cross join lateral generate_series(
      v.v_ini,
      v.v_fin - make_interval(mins => p_duracion_minutos),
      make_interval(mins => p_paso_minutos)) as g
  )
  select x.ini, x.fin_, x.libre
  from (
    select c.ini, c.fin_,
           not exists (
             select 1 from cita ci
             where ci.id_empleado = p_id_empleado
               and ci.estado <> 'CANCELADA'
               and (p_excluir_cita is null or ci.id_cita <> p_excluir_cita)
               and tstzrange(ci.fecha_hora_inicio, ci.fecha_hora_fin) && tstzrange(c.ini, c.fin_)
           ) as libre
    from candidatos c
    where c.ini > now()
  ) x
  where x.libre or p_incluir_ocupados
  order by x.ini;
$$;

revoke all on function public.slots_disponibles(uuid, date, integer, integer, uuid, boolean) from public, anon, authenticated;
grant execute on function public.slots_disponibles(uuid, date, integer, integer, uuid, boolean) to service_role;
