-- 006: Versión 3.2 (varios servicios por cita y combos). Se corre una sola vez sobre bases que ya tenían 005.
-- En una base nueva NO hace falta (01_schema.sql ya lo incluye).
begin;

alter table servicio add column es_combo boolean not null default false;
alter table servicio add constraint servicio_combo_no_personalizado check (not (es_combo and es_personalizado));

create table servicio_combo_item (
  id_combo    uuid not null references servicio (id_servicio),
  id_servicio uuid not null references servicio (id_servicio),
  primary key (id_combo, id_servicio),
  check (id_combo <> id_servicio)
);

create table cita_servicio (
  id_cita          uuid not null references cita (id_cita),
  id_servicio      uuid not null references servicio (id_servicio),
  orden            smallint not null,
  nombre           text not null,
  duracion_minutos integer not null check (duracion_minutos > 0),
  precio           numeric(10,2) not null check (precio >= 0),
  primary key (id_cita, id_servicio)
);
create index cita_servicio_servicio_ix on cita_servicio (id_servicio);

alter table cita_servicio        enable row level security;
alter table servicio_combo_item  enable row level security;
create policy servicio_combo_item_sel on servicio_combo_item for select to authenticated
  using (exists (select 1 from servicio s where s.id_servicio = servicio_combo_item.id_combo
                   and s.id_barberia = (select private.mi_barberia())));
create policy cita_servicio_sel on cita_servicio for select to authenticated
  using (exists (select 1 from cita c where c.id_cita = cita_servicio.id_cita));
revoke all on cita_servicio, servicio_combo_item from anon;
revoke insert, update, delete, truncate on cita_servicio, servicio_combo_item from authenticated;

-- Las citas que ya existen quedan con una línea (su servicio de siempre).
insert into cita_servicio (id_cita, id_servicio, orden, nombre, duracion_minutos, precio)
select c.id_cita, c.id_servicio, 1, s.nombre, c.duracion_aplicada_minutos, c.precio_final
from cita c join servicio s on s.id_servicio = c.id_servicio;

-- Un servicio que tenía cabello y barba a la vez era un "combo": ahora lo es de verdad,
-- con el servicio de solo cabello y el de solo barba más antiguos como componentes.
update servicio set es_combo = true where incluye_cabello and incluye_barba and not es_personalizado;

insert into servicio_combo_item (id_combo, id_servicio)
select distinct on (k.id_servicio, comp.incluye_cabello) k.id_servicio, comp.id_servicio
from servicio k
join servicio comp
  on comp.id_barberia = k.id_barberia and not comp.es_combo and not comp.es_personalizado
 and (comp.incluye_cabello <> comp.incluye_barba)
where k.es_combo
order by k.id_servicio, comp.incluye_cabello, comp.fecha_creacion;

commit;
