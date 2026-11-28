-- 009: Versión 3.6 (el jefe abre un día con horario especial desde "Calendario").
-- Se corre una sola vez sobre bases que ya tenían 008. En una base nueva NO hace falta (01_schema.sql ya lo incluye).
--
-- horario_especial: una fecha concreta con horas propias.
--   * id_empleado null  = toda la barbería (todos los barberos activos atienden ese día en esas horas).
--   * id_empleado = X   = solo ese barbero; tiene prioridad sobre el de toda la barbería.
--   Reemplaza al horario semanal ESE día: sirve para abrir un día que normalmente está cerrado
--   (p. ej. un domingo de 09:00 a 13:00) o para acortar/alargar un día abierto.
--   Un cierre de toda la barbería o el día libre de un barbero sigue ganando sobre cualquier horario especial.
-- horario_del_dia(): devuelve las franjas que de verdad rigen ese día para un barbero
--   (especial propio > especial de la barbería > horario semanal). La usan la disponibilidad y el tiempo libre.
begin;

create table horario_especial (
  id_horario_especial uuid primary key default gen_random_uuid(),
  id_barberia         uuid not null references barberia (id_barberia),
  id_empleado         uuid references empleado (id_empleado),
  fecha               date not null,
  hora_inicio         time not null,
  hora_fin            time not null,
  motivo              text,
  creado_por          uuid references empleado (id_empleado),
  fecha_creacion      timestamptz not null default now(),
  check (hora_fin > hora_inicio)
);
create unique index horario_especial_barberia_ux on horario_especial (id_barberia, fecha) where id_empleado is null;
create unique index horario_especial_barbero_ux  on horario_especial (id_empleado, fecha) where id_empleado is not null;
create index horario_especial_fecha_ix on horario_especial (id_barberia, fecha);
alter table horario_especial enable row level security;   -- sin políticas: solo el backend lo toca

create function public.horario_del_dia(p_id_empleado uuid, p_fecha date)
returns table (hora_inicio time, hora_fin time)
language sql stable as $$
  with propio as (
    select e.hora_inicio as hi, e.hora_fin as hf from horario_especial e
    where e.id_empleado = p_id_empleado and e.fecha = p_fecha
  ),
  general as (
    select e.hora_inicio as hi, e.hora_fin as hf
    from horario_especial e
    join empleado em on em.id_barberia = e.id_barberia and em.id_empleado = p_id_empleado
    where e.id_empleado is null and e.fecha = p_fecha
  )
  select hi, hf from propio
  union all
  select hi, hf from general where not exists (select 1 from propio)
  union all
  select h.hora_inicio, h.hora_fin from horario_barbero h
  where h.id_empleado = p_id_empleado and h.activo
    and h.dia_semana = extract(isodow from p_fecha)
    and not exists (select 1 from propio) and not exists (select 1 from general);
$$;

create or replace function public.slots_disponibles(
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
    cross join lateral horario_del_dia(emp.id_empleado, p_fecha) h
    where not exists (
      select 1 from dia_no_laborable d
      where d.id_barberia = emp.id_barberia and d.fecha = p_fecha)
      and not exists (
      select 1 from dia_libre_barbero l
      where l.id_empleado = emp.id_empleado and l.fecha = p_fecha)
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

commit;
