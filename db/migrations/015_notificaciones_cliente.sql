-- 015: avisos para el cliente cuando la barbería le cancela una cita.
-- Mismo esquema que los del barbero: historial para la pantalla "Avisos" + cola del push (Expo).
-- Se cancela por decisión del personal, cierre del día o día libre del barbero sin programación previa.

create table if not exists dispositivo_cliente (
  id_dispositivo      uuid primary key default gen_random_uuid(),
  id_cliente          uuid not null references cliente (id_cliente),
  token_push          text not null unique,
  activo              boolean not null default true,
  fecha_actualizacion timestamptz not null default now()
);
create index if not exists dispositivo_cliente_ix on dispositivo_cliente (id_cliente, activo);

create table if not exists notificacion_cliente (
  id_notificacion uuid primary key default gen_random_uuid(),
  id_cliente      uuid not null references cliente (id_cliente),
  id_cita         uuid references cita (id_cita),
  tipo            text not null
                  check (tipo in ('CITA_CANCELADA', 'BARBERIA_CERRADA', 'BARBERO_AUSENTE')),
  titulo          text not null,
  detalle         text,
  leida_en        timestamptz,
  fecha_creacion  timestamptz not null default now(),
  push_estado     text not null default 'PENDIENTE'
                  check (push_estado in ('PENDIENTE', 'ENVIADO', 'OMITIDO', 'FALLIDO')),
  push_intentos   smallint not null default 0,
  push_proximo    timestamptz not null default now(),
  push_enviado_en timestamptz
);
create index if not exists notificacion_cliente_ix on notificacion_cliente (id_cliente, fecha_creacion desc);
create index if not exists notificacion_cliente_push_ix on notificacion_cliente (push_proximo) where push_estado = 'PENDIENTE';

create table if not exists push_ticket_cliente (
  id_ticket       text primary key,
  id_dispositivo  uuid not null references dispositivo_cliente (id_dispositivo) on delete cascade,
  fecha_envio     timestamptz not null default now()
);
create index if not exists push_ticket_cliente_envio_ix on push_ticket_cliente (fecha_envio);

drop trigger if exists dispositivo_cliente_touch on dispositivo_cliente;
create trigger dispositivo_cliente_touch before update on dispositivo_cliente
  for each row execute function private.tocar_fecha_actualizacion();

-- Sin políticas: solo el backend las toca.
alter table dispositivo_cliente   enable row level security;
alter table notificacion_cliente  enable row level security;
alter table push_ticket_cliente   enable row level security;
revoke all on dispositivo_cliente  from authenticated;
revoke all on notificacion_cliente from authenticated;
revoke all on push_ticket_cliente  from authenticated;
