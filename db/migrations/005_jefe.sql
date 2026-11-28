-- 005: Versión 3 (jefe). Se corre una sola vez sobre bases que ya tenían 004.
-- En una base nueva NO hace falta (01_schema.sql ya lo incluye).
begin;

-- Día libre de UN barbero (descanso, vacaciones): el resto de la barbería atiende normal.
create table dia_libre_barbero (
  id_dia_libre   uuid primary key default gen_random_uuid(),
  id_empleado    uuid not null references empleado (id_empleado),
  fecha          date not null,
  motivo         text,
  creado_por     uuid references empleado (id_empleado),
  fecha_creacion timestamptz not null default now(),
  unique (id_empleado, fecha)
);
alter table dia_libre_barbero enable row level security;
create policy dia_libre_sel on dia_libre_barbero for select to authenticated
  using (id_empleado = (select private.mi_empleado())
         or ((select private.soy_jefe())
             and exists (select 1 from empleado e
                         where e.id_empleado = dia_libre_barbero.id_empleado
                           and e.id_barberia = (select private.mi_barberia()))));

-- Foto del estilo guardada en la base (reemplaza a imagen_path, que nunca se usó).
alter table estilo_corte drop column imagen_path;
alter table estilo_corte add column imagen bytea, add column imagen_tipo text, add column imagen_fecha timestamptz;
alter table estilo_corte add constraint estilo_imagen_coherente check (
  (imagen is null) = (imagen_tipo is null)
  and (imagen is null or (octet_length(imagen) <= 500000 and imagen_tipo in ('image/jpeg', 'image/png', 'image/webp'))));

-- La disponibilidad ahora también respeta el día libre del barbero (misma firma: se reemplaza).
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
    join horario_barbero h
      on h.id_empleado = emp.id_empleado
     and h.activo
     and h.dia_semana = extract(isodow from p_fecha)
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
