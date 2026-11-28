-- 013: notificaciones push al barbero (Expo).
-- Se corre una sola vez sobre bases que ya tenían 012. En una base nueva NO hace falta (01_schema.sql ya lo incluye).
--
-- Cada aviso (notificacion) hace de cola: el servidor lee lo PENDIENTE ya confirmado y lo manda a Expo, así un push
-- nunca sale de una cita que luego se revierte. push_ticket guarda lo que Expo aceptó hasta consultar su recibo.
--
-- Los avisos que ya existían quedan OMITIDOS: no se mandan push de cosas viejas.
begin;

alter table notificacion
  add column push_estado     text not null default 'PENDIENTE'
                             check (push_estado in ('PENDIENTE', 'ENVIADO', 'OMITIDO', 'FALLIDO')),
  add column push_intentos   smallint not null default 0,
  add column push_proximo    timestamptz not null default now(),
  add column push_enviado_en timestamptz;
update notificacion set push_estado = 'OMITIDO';
create index notificacion_push_ix on notificacion (push_proximo) where push_estado = 'PENDIENTE';

create table push_ticket (
  id_ticket       text primary key,
  id_dispositivo  uuid not null references dispositivo_empleado (id_dispositivo) on delete cascade,
  fecha_envio     timestamptz not null default now()
);
create index push_ticket_envio_ix on push_ticket (fecha_envio);

alter table push_ticket enable row level security;
revoke all on push_ticket from authenticated;

commit;
