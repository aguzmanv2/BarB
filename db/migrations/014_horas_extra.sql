-- 014: Horas adicionales de un barbero para UN día (el jefe las agrega desde Equipo > barbero > Horas adicionales).
-- Se corre una sola vez sobre bases que ya tenían 013. En una base nueva NO hace falta (01_schema.sql ya lo incluye).
--
-- horas_extra_barbero: una fila por barbero y fecha. Amplía el turno de ese día sin tocar el horario semanal.
--   * posicion FINAL  = se suman al final del turno (09:00-18:00 + 2 h = 09:00-20:00).
--   * posicion INICIO = se suman antes de la entrada.
--   * El turno nunca termina después de las 23:00 ni empieza antes de las 05:00 (lo valida el API; la función lo respeta).
--   * Si el barbero no trabaja ese día (sin franjas) no hay nada que ampliar: la fila no tiene efecto.
-- horario_del_dia(): ahora aplica la ampliación sobre la franja de cierre (FINAL) o la de apertura (INICIO).
begin;

create table horas_extra_barbero (
  id_hora_extra  uuid primary key default gen_random_uuid(),
  id_empleado    uuid not null references empleado (id_empleado),
  fecha          date not null,
  minutos        integer not null check (minutos between 30 and 360 and minutos % 30 = 0),
  posicion       text not null default 'FINAL' check (posicion in ('FINAL', 'INICIO')),
  creado_por     uuid references empleado (id_empleado),
  fecha_creacion timestamptz not null default now(),
  unique (id_empleado, fecha)
);
create index horas_extra_fecha_ix on horas_extra_barbero (fecha);
alter table horas_extra_barbero enable row level security;   -- sin políticas: solo el backend lo toca

create or replace function public.horario_del_dia(p_id_empleado uuid, p_fecha date)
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
  ),
  base as (
    select hi, hf from propio
    union all
    select hi, hf from general where not exists (select 1 from propio)
    union all
    select h.hora_inicio, h.hora_fin from horario_barbero h
    where h.id_empleado = p_id_empleado and h.activo
      and h.dia_semana = extract(isodow from p_fecha)
      and not exists (select 1 from propio) and not exists (select 1 from general)
  ),
  extra as (
    select x.minutos, x.posicion from horas_extra_barbero x
    where x.id_empleado = p_id_empleado and x.fecha = p_fecha
  )
  select
    case when ex.posicion = 'INICIO' and b.hi = (select min(b2.hi) from base b2)
         then least(b.hi, greatest(timestamp '2000-01-02' + b.hi - make_interval(mins => ex.minutos),
                                   timestamp '2000-01-02 05:00')::time)
         else b.hi end as hora_inicio,
    case when ex.posicion = 'FINAL' and b.hf = (select max(b2.hf) from base b2)
         then greatest(b.hf, least(timestamp '2000-01-02' + b.hf + make_interval(mins => ex.minutos),
                                   timestamp '2000-01-02 23:00')::time)
         else b.hf end as hora_fin
  from base b left join extra ex on true;
$$;

commit;
