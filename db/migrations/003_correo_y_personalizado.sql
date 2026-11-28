-- 003: login por correo + servicio personalizado.
-- Para bases que ya tenían 01_schema.sql v1/v2. En una base nueva NO hace falta:
-- 01_schema.sql ya incluye todo esto. Es seguro correrla una sola vez.
begin;

-- ---- cliente: celular O correo (al menos uno)
alter table cliente alter column telefono drop not null;
alter table cliente add column correo text unique
  check (correo = lower(correo) and correo ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$');
alter table cliente add column correo_verificado_en timestamptz;
alter table cliente add constraint cliente_tiene_contacto check (telefono is not null or correo is not null);

-- ---- servicio personalizado
alter table servicio add column es_personalizado boolean not null default false;
alter table servicio add constraint servicio_personalizado_sin_flags
  check (not es_personalizado or (not incluye_cabello and not incluye_barba));
create unique index servicio_un_personalizado_ix on servicio (id_barberia) where es_personalizado;

alter table cita alter column telefono_contacto drop not null;
alter table cita add column correo_contacto text;
alter table cita add column precio_por_confirmar boolean not null default false;
alter table cita add constraint cita_contacto_valido check (telefono_contacto is not null or correo_contacto is not null);
alter table cita add constraint cita_precio_pendiente_coherente check (not precio_por_confirmar or precio_final = 0);

create function private.cita_validar_personalizado() returns trigger
language plpgsql as $$
begin
  if exists (select 1 from servicio s
             where s.id_servicio = new.id_servicio and s.es_personalizado)
     and btrim(coalesce(new.descripcion_personalizada, '')) = '' then
    raise exception 'El servicio personalizado requiere una descripción';
  end if;
  return new;
end $$;

create trigger cita_personalizado_guard before insert or update of id_servicio, descripcion_personalizada on cita
  for each row execute function private.cita_validar_personalizado();

-- Crea el servicio "Otro / personalizado" en cada barbería que aún no lo tenga.
insert into servicio (id_barberia, nombre, descripcion, duracion_minutos, precio_actual, es_personalizado)
select b.id_barberia, 'Otro / personalizado',
       'Cuéntanos qué quieres. El barbero confirma el precio al atenderte.', 60, 0.00, true
from barberia b
where not exists (select 1 from servicio s where s.id_barberia = b.id_barberia and s.es_personalizado);

-- ---- códigos de verificación por correo (solo backend)
create table codigo_verificacion (
  id_codigo      uuid primary key default gen_random_uuid(),
  canal          text not null check (canal in ('CORREO', 'TELEFONO')),
  destino        text not null,
  codigo_hash    text not null,
  intentos       integer not null default 0,
  expira_en      timestamptz not null,
  usado_en       timestamptz,
  fecha_creacion timestamptz not null default now()
);
create index codigo_verificacion_destino_ix on codigo_verificacion (canal, destino, fecha_creacion desc);
alter table codigo_verificacion enable row level security;
revoke all on codigo_verificacion from anon, authenticated;

commit;
