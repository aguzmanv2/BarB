-- 004: login con Google para todos (cliente, barbero y jefe).
-- Se corre una sola vez sobre bases que ya tenían 003. En una base nueva NO hace falta.
begin;

-- El cliente se identifica por su cuenta de Google (y su correo verificado).
alter table cliente add column google_sub text unique;
alter table cliente add column foto_url text;

-- El celular deja de identificar: es solo contacto opcional, sin verificar y repetible.
alter table cliente drop constraint cliente_telefono_key;

-- Ya no hay códigos por correo ni por SMS.
drop table if exists codigo_verificacion;

commit;
