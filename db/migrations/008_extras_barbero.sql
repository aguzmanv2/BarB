-- 008: Versión 3.5 (el barbero agrega servicios extra, cobra dentro del rango y genera Estilo IA).
-- Se corre una sola vez sobre bases que ya tenían 007. En una base nueva NO hace falta (01_schema.sql ya lo incluye).
--
-- 1) servicio.es_simulacion_ia: marca el servicio que se suma a la cita cuando el BARBERO genera cortes con IA.
--    Es el único que puede durar 0 minutos (no ocupa agenda). Solo puede haber uno por barbería.
-- 2) cita_servicio: guarda qué líneas son extras que agregó el barbero, cuándo y quién.
-- 3) aviso_cliente: el cliente se entera cuando el barbero agrega o quita un extra.
-- 4) Catálogo básico de ejemplo (solo se crea lo que falte; el jefe lo edita luego desde Servicios).
begin;

alter table servicio add column es_simulacion_ia boolean not null default false;
alter table servicio drop constraint if exists servicio_duracion_minutos_check;
alter table servicio add constraint servicio_duracion_ck
  check (duracion_minutos between 5 and 480 or (es_simulacion_ia and duracion_minutos between 0 and 480));
alter table servicio add constraint servicio_simulacion_ia_ck
  check (not es_simulacion_ia or (not es_combo and not es_personalizado and not incluye_cabello and not incluye_barba));
create unique index servicio_una_simulacion_ia_ix on servicio (id_barberia) where es_simulacion_ia;

alter table cita_servicio drop constraint if exists cita_servicio_duracion_minutos_check;
alter table cita_servicio add constraint cita_servicio_duracion_ck check (duracion_minutos >= 0);
alter table cita_servicio
  add column es_extra      boolean not null default false,
  add column agregado_en   timestamptz,
  add column agregado_por  uuid references empleado (id_empleado);
alter table cita_servicio add constraint cita_servicio_extra_ck check (not es_extra or agregado_en is not null);

create table aviso_cliente (
  id_aviso         uuid primary key default gen_random_uuid(),
  id_cliente       uuid not null references cliente (id_cliente),
  id_cita          uuid not null references cita (id_cita),
  id_servicio      uuid references servicio (id_servicio),
  tipo             text not null check (tipo in ('EXTRA_AGREGADO', 'EXTRA_QUITADO')),
  servicio         text not null,                       -- nombre del extra, tal como se agregó
  duracion_minutos integer not null check (duracion_minutos >= 0),
  precio_min       numeric(10,2) not null,
  precio_max       numeric(10,2) not null,
  leido_en         timestamptz,
  fecha_creacion   timestamptz not null default now()
);
create index aviso_cliente_pendientes_ix on aviso_cliente (id_cliente, fecha_creacion desc) where leido_en is null;
alter table aviso_cliente enable row level security;   -- sin políticas: solo el backend lo toca

-- Catálogo básico (por barbería, solo si no existe ya un servicio con ese nombre).
insert into servicio (id_barberia, nombre, duracion_minutos, precio_min, precio_max, es_simulacion_ia)
select b.id_barberia, v.nombre, v.duracion, v.pmin, v.pmax, v.ia
from barberia b
cross join (values
  ('Diseño en el cabello',          20, 2.00, 4.00, false),
  ('Diseño de barba',               30, 3.00, 5.00, false),
  ('Mascarilla facial',             15, 2.00, 3.00, false),
  ('Simulación de corte con IA',     0, 1.00, 2.00, true)
) as v(nombre, duracion, pmin, pmax, ia)
on conflict (id_barberia, nombre) do nothing;

-- El perfilado de cejas del seed quedó apagado; se enciende para que salga entre los extras.
update servicio set activo = true where nombre = 'Perfilado de cejas' and not activo;

commit;
