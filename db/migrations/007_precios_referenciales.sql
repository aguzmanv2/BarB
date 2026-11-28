-- 007: Versión 3.3 (precios referenciales). Se corre una sola vez sobre bases que ya tenían 006.
-- En una base nueva NO hace falta (01_schema.sql ya lo incluye).
--
-- Cada servicio pasa a tener un RANGO de precio (precio_min a precio_max). precio_actual se queda,
-- pero ahora es el promedio del rango y lo calcula la base sola. Los servicios que ya existían
-- quedan con mín = máx = su precio de siempre: el jefe luego les pone el rango real.
begin;

alter table servicio add column precio_min numeric(10,2), add column precio_max numeric(10,2);
update servicio set precio_min = precio_actual, precio_max = precio_actual;
alter table servicio drop column precio_actual;
alter table servicio
  alter column precio_min set not null,
  alter column precio_max set not null,
  add constraint servicio_precio_min_ck check (precio_min >= 0),
  add constraint servicio_rango_valido check (precio_max >= precio_min);
alter table servicio add column precio_actual numeric(10,2)
  generated always as (round((precio_min + precio_max) / 2, 2)) stored;

-- La línea de cada cita guarda el rango que se le mostró al cliente.
alter table cita_servicio add column precio_min numeric(10,2), add column precio_max numeric(10,2);
update cita_servicio set precio_min = precio, precio_max = precio;
alter table cita_servicio
  alter column precio_min set not null,
  alter column precio_max set not null,
  add constraint cita_servicio_precio_min_ck check (precio_min >= 0),
  add constraint cita_servicio_rango_valido check (precio_max >= precio_min);

commit;
