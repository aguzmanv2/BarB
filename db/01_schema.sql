-- =====================================================================
-- BarB · Esquema PostgreSQL / Supabase (v1)
-- Ejecutar en un proyecto Supabase vacío (SQL Editor).
--
-- Decisiones de diseño:
--  * Una cita = un servicio. "Corte + barba" es un servicio del catálogo.
--  * Un solo `estado` en la cita (incluye CANCELADA).
--  * Tipo de corte en ESTILO_CORTE; excluyente con la recomendación de IA.
--  * TODAS las escrituras pasan por FastAPI (service_role). Los clientes
--    autenticados de Supabase (empleados) solo pueden LEER, filtrado por RLS.
--    Los clientes finales (Google) nunca hablan con Supabase directo.
--  * id_barberia se conserva (multi-local futuro) y se refuerza con FKs
--    compuestas para que la BD impida mezclar barberías.
-- =====================================================================

create extension if not exists btree_gist;
create schema if not exists private;

-- ---------------------------------------------------------------------
-- ENUMS
-- ---------------------------------------------------------------------
create type rol_empleado      as enum ('JEFE', 'BARBERO');
create type estado_cita       as enum ('POR_ATENDER', 'ATENDIDO', 'NO_ASISTIO', 'CANCELADA');
create type metodo_pago       as enum ('EFECTIVO', 'TRANSFERENCIA');
create type tipo_actor        as enum ('EMPLEADO', 'CLIENTE', 'SISTEMA', 'API');
create type origen_analisis   as enum ('CLIENTE', 'BARBERO');
create type estado_analisis   as enum ('PENDIENTE', 'COMPLETADO', 'ERROR');
create type zona_estilo       as enum ('CABELLO', 'BARBA');
create type forma_rostro      as enum ('OVALADO', 'REDONDO', 'CUADRADO', 'CORAZON', 'ALARGADO');
create type tipo_cabello      as enum ('LISO', 'ONDULADO', 'RIZADO', 'CRESPO');
create type tipo_evento_cita  as enum ('CREACION', 'REPROGRAMACION', 'CANCELACION',
                                       'CAMBIO_ESTADO', 'CAMBIO_SERVICIO', 'CAMBIO_BARBERO', 'OTRO');
create type tipo_notificacion as enum ('NUEVA_CITA', 'CITA_REPROGRAMADA', 'CITA_CANCELADA');

-- ---------------------------------------------------------------------
-- 1. BARBERIA
-- ---------------------------------------------------------------------
create table barberia (
  id_barberia    uuid primary key default gen_random_uuid(),
  nombre         text not null,
  direccion      text,
  telefono       text,
  correo         text,
  zona_horaria   text not null default 'America/Guayaquil',
  activa         boolean not null default true,
  fecha_creacion timestamptz not null default now()
);

-- ---------------------------------------------------------------------
-- 2. EMPLEADO  (jefes y barberos)
-- ---------------------------------------------------------------------
create table empleado (
  id_empleado    uuid primary key default gen_random_uuid(),
  id_barberia    uuid not null references barberia (id_barberia),
  auth_user_id   uuid unique references auth.users (id) on delete set null,
  nombres        text not null,
  apellidos      text not null,
  telefono       text,
  correo         text,
  rol            rol_empleado not null,
  activo         boolean not null default true,
  retirado_en    timestamptz,          -- el jefe lo quitó del equipo: esa persona entra como cliente
  fecha_creacion timestamptz not null default now(),
  unique (id_barberia, id_empleado),
  constraint empleado_retirado_inactivo check (retirado_en is null or (not activo and rol = 'BARBERO'))
);
create unique index empleado_correo_uk on empleado (lower(correo)) where correo is not null;
create index empleado_barberia_rol_activo_ix on empleado (id_barberia, rol, activo);

-- ---------------------------------------------------------------------
-- 3. CLIENTE  (entra con Google; se identifica por su correo verificado)
--    google_sub es el identificador estable que entrega Google. El celular ya no
--    identifica a nadie: es solo un dato de contacto opcional (sin verificar, repetible).
-- ---------------------------------------------------------------------
create table cliente (
  id_cliente               uuid primary key default gen_random_uuid(),
  google_sub               text unique,
  telefono                 text
                           check (telefono ~ '^\+[1-9][0-9]{7,14}$'),      -- E.164, contacto opcional
  telefono_verificado_en   timestamptz,
  correo                   text unique
                           check (correo = lower(correo) and correo ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'),
  correo_verificado_en     timestamptz,
  nombres                  text,
  apellidos                text,
  foto_url                 text,
  consentimiento_fotos_en  timestamptz,   -- cuándo aceptó el uso de su foto/rostro
  activo                   boolean not null default true,
  fecha_creacion           timestamptz not null default now(),
  constraint cliente_tiene_contacto check (telefono is not null or correo is not null)
);

-- ---------------------------------------------------------------------
-- 4. CATEGORIA_SERVICIO
-- ---------------------------------------------------------------------
create table categoria_servicio (
  id_categoria uuid primary key default gen_random_uuid(),
  id_barberia  uuid not null references barberia (id_barberia),
  nombre       text not null,
  descripcion  text,
  activa       boolean not null default true,
  unique (id_barberia, id_categoria),
  unique (id_barberia, nombre)
);

-- ---------------------------------------------------------------------
-- 5. SERVICIO
--    incluye_cabello / incluye_barba: permiten a la app resolver qué
--    servicio usar cuando el cliente marca "uno o ambos" (combo).
-- ---------------------------------------------------------------------
create table servicio (
  id_servicio         uuid primary key default gen_random_uuid(),
  id_barberia         uuid not null references barberia (id_barberia),
  id_categoria        uuid,
  nombre              text not null,
  descripcion         text,
  duracion_minutos    integer not null,
  -- Precio referencial: el cliente ve un rango (de precio_min a precio_max) porque el valor final
  -- depende del volumen y la complejidad del corte. precio_actual es el PROMEDIO del rango, lo
  -- calcula la base sola y es lo que suman las citas y los reportes.
  precio_min          numeric(10,2) not null check (precio_min >= 0),
  precio_max          numeric(10,2) not null,
  precio_actual       numeric(10,2) generated always as (round((precio_min + precio_max) / 2, 2)) stored,
  incluye_cabello     boolean not null default false,
  incluye_barba       boolean not null default false,
  -- "Otro / personalizado": el cliente describe lo que quiere; el precio queda
  -- "por confirmar" hasta que el barbero lo defina al atender.
  es_personalizado    boolean not null default false,
  -- Combo: un servicio que agrupa otros (ver servicio_combo_item) con un precio propio.
  -- Su duración es la suma de sus componentes y la calcula el servidor al guardarlo.
  es_combo            boolean not null default false,
  -- Simulación con IA: el servicio que se suma a la cita cuando el BARBERO genera cortes con IA.
  -- Es el único que puede durar 0 minutos (no ocupa agenda). Solo hay uno por barbería.
  es_simulacion_ia    boolean not null default false,
  activo              boolean not null default true,
  fecha_creacion      timestamptz not null default now(),
  fecha_actualizacion timestamptz not null default now(),
  constraint servicio_personalizado_sin_flags check (
    not es_personalizado or (not incluye_cabello and not incluye_barba)),
  constraint servicio_combo_no_personalizado check (not (es_combo and es_personalizado)),
  constraint servicio_rango_valido check (precio_max >= precio_min),
  constraint servicio_duracion_ck check (
    duracion_minutos between 5 and 480 or (es_simulacion_ia and duracion_minutos between 0 and 480)),
  constraint servicio_simulacion_ia_ck check (
    not es_simulacion_ia or (not es_combo and not es_personalizado and not incluye_cabello and not incluye_barba)),
  unique (id_barberia, id_servicio),
  unique (id_barberia, nombre),
  foreign key (id_barberia, id_categoria)
    references categoria_servicio (id_barberia, id_categoria)
);
create index servicio_barberia_activo_ix on servicio (id_barberia, activo);
create unique index servicio_un_personalizado_ix on servicio (id_barberia) where es_personalizado;
create unique index servicio_una_simulacion_ia_ix on servicio (id_barberia) where es_simulacion_ia;

-- Qué servicios incluye cada combo
create table servicio_combo_item (
  id_combo    uuid not null references servicio (id_servicio),
  id_servicio uuid not null references servicio (id_servicio),
  primary key (id_combo, id_servicio),
  check (id_combo <> id_servicio)
);

-- ---------------------------------------------------------------------
-- 6. ESTILO_CORTE  (catálogo del selector "Tipo de corte")
-- ---------------------------------------------------------------------
create table estilo_corte (
  id_estilo    uuid primary key default gen_random_uuid(),
  id_barberia  uuid not null references barberia (id_barberia),
  nombre       text not null,
  zona         zona_estilo not null default 'CABELLO',
  -- Foto del estilo, guardada en la base (se reduce en la app a ~100 KB). La API la sirve en
  -- GET /estilos/{id}/imagen. Así no hace falta configurar Storage para el proyecto.
  imagen       bytea,
  imagen_tipo  text,
  imagen_fecha timestamptz,
  orden        smallint not null default 0,
  activo       boolean not null default true,
  unique (id_barberia, id_estilo),
  unique (id_barberia, zona, nombre),
  constraint estilo_imagen_coherente check (
    (imagen is null) = (imagen_tipo is null)
    and (imagen is null or (octet_length(imagen) <= 500000 and imagen_tipo in ('image/jpeg', 'image/png', 'image/webp'))))
);

-- ---------------------------------------------------------------------
-- 7. HORARIO_BARBERO  (dia_semana ISO: 1 = lunes ... 7 = domingo)
--    Un día sin filas activas = no trabaja ese día ("Domingo: CERRADO").
-- ---------------------------------------------------------------------
create table horario_barbero (
  id_horario  uuid primary key default gen_random_uuid(),
  id_empleado uuid not null references empleado (id_empleado),
  dia_semana  smallint not null check (dia_semana between 1 and 7),
  hora_inicio time not null,
  hora_fin    time not null,
  activo      boolean not null default true,
  check (hora_fin > hora_inicio),
  exclude using gist (
    id_empleado with =,
    dia_semana  with =,
    tsrange(timestamp '2000-01-01' + hora_inicio, timestamp '2000-01-01' + hora_fin) with &&
  ) where (activo)
);
create index horario_empleado_dia_ix on horario_barbero (id_empleado, dia_semana);

-- ---------------------------------------------------------------------
-- 8. DIA_NO_LABORABLE  (cierres de toda la barbería)
-- ---------------------------------------------------------------------
create table dia_no_laborable (
  id_dia_no_laborable uuid primary key default gen_random_uuid(),
  id_barberia         uuid not null references barberia (id_barberia),
  fecha               date not null,
  motivo              text,
  creado_por          uuid,
  fecha_creacion      timestamptz not null default now(),
  unique (id_barberia, fecha),
  foreign key (id_barberia, creado_por) references empleado (id_barberia, id_empleado)
);

-- ---------------------------------------------------------------------
-- 8b. DIA_LIBRE_BARBERO  (descanso o vacaciones de UN barbero; el resto atiende normal)
-- ---------------------------------------------------------------------
create table dia_libre_barbero (
  id_dia_libre   uuid primary key default gen_random_uuid(),
  id_empleado    uuid not null references empleado (id_empleado),
  fecha          date not null,
  motivo         text,
  creado_por     uuid references empleado (id_empleado),
  fecha_creacion timestamptz not null default now(),
  unique (id_empleado, fecha)
);

-- ---------------------------------------------------------------------
-- 8c. HORARIO_ESPECIAL  (una fecha con horas propias; id_empleado null = toda la barbería)
--     Reemplaza al horario semanal ese día. El cierre de la barbería y el día libre de un barbero ganan siempre.
-- ---------------------------------------------------------------------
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

-- ---------------------------------------------------------------------
-- 8d. HORAS_EXTRA_BARBERO  (horas adicionales de un barbero para UN día; amplía su turno sin tocar el semanal)
--     FINAL = al final del turno, INICIO = antes de la entrada. El turno no pasa de las 23:00 ni empieza antes de las 05:00.
-- ---------------------------------------------------------------------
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


-- ---------------------------------------------------------------------
-- 9. ANALISIS_IA
--    Las rutas son de Supabase Storage (bucket PRIVADO), no URLs públicas.
-- ---------------------------------------------------------------------
create table analisis_ia (
  id_analisis          uuid primary key default gen_random_uuid(),
  id_cliente           uuid not null references cliente (id_cliente),
  id_empleado          uuid references empleado (id_empleado),   -- null si lo inició el cliente
  tipo_origen          origen_analisis not null,
  imagen_original_path text not null,
  forma_rostro         forma_rostro,
  tipo_cabello         tipo_cabello,
  textura_cabello      text,                    -- escala 1A-4C elegida por la persona (coherente con tipo_cabello)
  forma_detectada      forma_rostro,            -- la que midió el modelo; forma_rostro es la que se usó (puede estar corregida)
  observaciones        text,
  estado_analisis      estado_analisis not null default 'PENDIENTE',
  error_mensaje        text,
  modelo_version       text,
  fecha_analisis       timestamptz not null default now(),
  unique (id_analisis, id_cliente),
  check (tipo_origen <> 'BARBERO' or id_empleado is not null),
  constraint analisis_textura_formato_ck check (textura_cabello is null or textura_cabello ~ '^[1-4][A-C]$'),
  constraint analisis_textura_tipo_ck check (textura_cabello is null or tipo_cabello is null
    or left(textura_cabello, 1) = case tipo_cabello when 'LISO' then '1' when 'ONDULADO' then '2'
                                                    when 'RIZADO' then '3' when 'CRESPO' then '4' end)
);
create index analisis_cliente_fecha_ix on analisis_ia (id_cliente, fecha_analisis desc);

-- ---------------------------------------------------------------------
-- 10. RECOMENDACION_IA
--     id_cliente se repite a propósito: permite que la BD garantice que
--     una cita solo use recomendaciones del mismo cliente (FK compuesta).
-- ---------------------------------------------------------------------
create table recomendacion_ia (
  id_recomendacion      uuid primary key default gen_random_uuid(),
  id_analisis           uuid not null,
  id_cliente            uuid not null,
  id_estilo             uuid references estilo_corte (id_estilo),
  corte_codigo          text,                       -- corte del modelo (no está en estilo_corte)
  nombre_corte          text,
  zona                  zona_estilo not null,
  numero_opcion         smallint not null check (numero_opcion between 1 and 3),
  imagen_generada_path  text,
  descripcion           text,
  seleccionada          boolean not null default false,
  favorita              boolean not null default false,   -- el cliente la marcó con ★ (conserva su imagen)
  fecha_generacion      timestamptz not null default now(),
  unique (id_recomendacion, id_cliente),
  unique (id_analisis, zona, numero_opcion),
  constraint recomendacion_estilo_o_corte_ck check (id_estilo is null or corte_codigo is null),
  foreign key (id_analisis, id_cliente) references analisis_ia (id_analisis, id_cliente)
);
create index recomendacion_analisis_ix on recomendacion_ia (id_analisis);
create index recomendacion_favoritas_ix on recomendacion_ia (id_cliente) where favorita;
create unique index recomendacion_una_seleccionada_uk
  on recomendacion_ia (id_analisis, zona) where seleccionada;

-- ---------------------------------------------------------------------
-- 10b. IMAGEN_IA  (la selfie y las imágenes generadas, en la base; sin Storage)
--      Sin políticas: solo el backend la toca y la API solo las entrega a su dueño.
-- ---------------------------------------------------------------------
create table imagen_ia (
  id_imagen        uuid primary key default gen_random_uuid(),
  id_analisis      uuid not null references analisis_ia (id_analisis) on delete cascade,
  id_recomendacion uuid references recomendacion_ia (id_recomendacion) on delete cascade,   -- solo las GENERADA
  tipo             text not null check (tipo in ('ORIGINAL', 'GENERADA')),
  contenido        bytea not null check (octet_length(contenido) between 1 and 2000000),    -- máx. 2 MB
  mime             text not null check (mime in ('image/jpeg', 'image/png', 'image/webp')),
  fecha_creacion   timestamptz not null default now(),
  vence_en         timestamptz,                    -- solo la selfie (ORIGINAL): se borra sola al vencer (30 min sin actividad)
  check ((tipo = 'ORIGINAL') = (id_recomendacion is null)),
  constraint imagen_vence_ck check ((tipo = 'ORIGINAL') = (vence_en is not null))
);
create unique index imagen_ia_original_uk on imagen_ia (id_analisis) where tipo = 'ORIGINAL';
create unique index imagen_ia_generada_uk on imagen_ia (id_recomendacion) where tipo = 'GENERADA';
create index imagen_ia_vence_ix on imagen_ia (vence_en) where tipo = 'ORIGINAL';

-- ---------------------------------------------------------------------
-- 11. CITA
-- ---------------------------------------------------------------------
create table cita (
  id_cita                   uuid primary key default gen_random_uuid(),
  id_barberia               uuid not null references barberia (id_barberia),
  id_cliente                uuid not null references cliente (id_cliente),
  alias_cliente             text,                     -- null = la cita es para el mismo cliente ("Para ti")
  telefono_contacto         text,
  correo_contacto           text,
  id_empleado               uuid not null,
  id_servicio               uuid not null,
  id_estilo                 uuid,                     -- "Tipo de corte" elegido del catálogo
  id_recomendacion_ia       uuid,                     -- o recomendación de IA (excluyente)
  fecha_hora_inicio         timestamptz not null,
  fecha_hora_fin            timestamptz not null,
  duracion_aplicada_minutos integer not null check (duracion_aplicada_minutos > 0),
  precio_final              numeric(10,2) not null check (precio_final >= 0),
  precio_por_confirmar      boolean not null default false,   -- servicio personalizado sin precio aún
  metodo_pago               metodo_pago,              -- lo marca el barbero al atender; no confirma cobro
  descripcion_personalizada text,                     -- nota del cliente; obligatoria si el servicio es personalizado
  estado                    estado_cita not null default 'POR_ATENDER',
  cancelada_por             tipo_actor,
  motivo_cancelacion        text,
  fecha_cancelacion         timestamptz,
  fecha_creacion            timestamptz not null default now(),
  fecha_actualizacion       timestamptz not null default now(),

  foreign key (id_barberia, id_empleado) references empleado (id_barberia, id_empleado),
  foreign key (id_barberia, id_servicio) references servicio (id_barberia, id_servicio),
  foreign key (id_barberia, id_estilo)   references estilo_corte (id_barberia, id_estilo),
  foreign key (id_recomendacion_ia, id_cliente)
    references recomendacion_ia (id_recomendacion, id_cliente),

  constraint cita_intervalo_valido check (fecha_hora_fin > fecha_hora_inicio),
  constraint cita_fin_coherente check (
    fecha_hora_fin = fecha_hora_inicio + duracion_aplicada_minutos * interval '1 minute'),
  constraint cita_contacto_valido check (telefono_contacto is not null or correo_contacto is not null),
  constraint cita_precio_pendiente_coherente check (not precio_por_confirmar or precio_final = 0),
  constraint cita_estilo_o_ia check (id_estilo is null or id_recomendacion_ia is null),
  constraint cita_cancelacion_coherente check (
    (estado = 'CANCELADA') = (fecha_cancelacion is not null)
    and (estado <> 'CANCELADA' or cancelada_por is not null)),

  -- Candado definitivo contra doble reserva: ningún intervalo del mismo
  -- barbero puede intersectar a otro, salvo citas canceladas.
  constraint cita_sin_solape exclude using gist (
    id_empleado with =,
    tstzrange(fecha_hora_inicio, fecha_hora_fin) with &&
  ) where (estado <> 'CANCELADA')
);
create index cita_empleado_inicio_ix on cita (id_empleado, fecha_hora_inicio);
create index cita_cliente_inicio_ix  on cita (id_cliente, fecha_hora_inicio desc);
create index cita_barberia_estado_ix on cita (id_barberia, estado, fecha_hora_inicio);

-- Servicios de cada cita (puede ser más de uno). Guarda nombre, duración y precio tal como
-- se reservaron. cita.id_servicio es el primero (el principal); cita.duracion y cita.precio_final
-- son la suma de estas líneas.
create table cita_servicio (
  id_cita          uuid not null references cita (id_cita),
  id_servicio      uuid not null references servicio (id_servicio),
  orden            smallint not null,
  nombre           text not null,
  duracion_minutos integer not null check (duracion_minutos >= 0),     -- 0 solo en la simulación con IA
  precio           numeric(10,2) not null check (precio >= 0),          -- promedio del rango (o lo que se cobró)
  precio_min       numeric(10,2) not null check (precio_min >= 0),      -- rango que se le mostró al cliente
  precio_max       numeric(10,2) not null,
  -- Extra: lo agregó el barbero durante la atención (no vino en la reserva del cliente).
  es_extra         boolean not null default false,
  agregado_en      timestamptz,
  agregado_por     uuid references empleado (id_empleado),
  primary key (id_cita, id_servicio),
  check (precio_max >= precio_min),
  constraint cita_servicio_extra_ck check (not es_extra or agregado_en is not null)
);
create index cita_servicio_servicio_ix on cita_servicio (id_servicio);

-- ---------------------------------------------------------------------
-- 12. HISTORIAL_CITA  (solo inserción)
-- ---------------------------------------------------------------------
create table historial_cita (
  id_historial       uuid primary key default gen_random_uuid(),
  id_cita            uuid not null references cita (id_cita),
  tipo_actor         tipo_actor not null,
  id_empleado_actor  uuid references empleado (id_empleado),
  id_cliente_actor   uuid references cliente (id_cliente),
  tipo_evento        tipo_evento_cita not null,
  valores_anteriores jsonb,
  valores_nuevos     jsonb,
  motivo             text,
  fecha_evento       timestamptz not null default now(),
  check (id_empleado_actor is null or id_cliente_actor is null),
  check (tipo_actor <> 'EMPLEADO' or id_empleado_actor is not null),
  check (tipo_actor <> 'CLIENTE'  or id_cliente_actor  is not null)
);
create index historial_cita_ix on historial_cita (id_cita, fecha_evento);

-- ---------------------------------------------------------------------
-- 13. AUDITORIA  (solo inserción; la escribe el backend)
-- ---------------------------------------------------------------------
create table auditoria (
  id_auditoria         uuid primary key default gen_random_uuid(),
  id_barberia          uuid references barberia (id_barberia),
  tipo_actor           tipo_actor not null,
  id_empleado          uuid references empleado (id_empleado),
  id_cliente           uuid references cliente (id_cliente),
  tipo_accion          text not null,
  entidad              text not null,
  id_registro_afectado uuid,            -- genérico, NO es FK
  valores_anteriores   jsonb,
  valores_nuevos       jsonb,
  motivo               text,
  fecha_evento         timestamptz not null default now(),
  correlacion_id       uuid,            -- agrupa eventos de una operación, NO es FK
  check (id_empleado is null or id_cliente is null),
  check (tipo_actor <> 'EMPLEADO' or id_empleado is not null),
  check (tipo_actor <> 'CLIENTE'  or id_cliente  is not null)
);
create index auditoria_barberia_fecha_ix on auditoria (id_barberia, fecha_evento desc);
create index auditoria_registro_ix       on auditoria (entidad, id_registro_afectado);
create index auditoria_correlacion_ix    on auditoria (correlacion_id) where correlacion_id is not null;

-- ---------------------------------------------------------------------
-- 14. DISPOSITIVO_EMPLEADO  (tokens push; sensibles, solo backend)
-- ---------------------------------------------------------------------
create table dispositivo_empleado (
  id_dispositivo      uuid primary key default gen_random_uuid(),
  id_empleado         uuid not null references empleado (id_empleado),
  token_push          text not null unique,
  activo              boolean not null default true,
  fecha_actualizacion timestamptz not null default now()
);
create index dispositivo_empleado_ix on dispositivo_empleado (id_empleado, activo);

-- ---------------------------------------------------------------------
-- 15. NOTIFICACION  (historial de la pantalla "Avisos")
-- ---------------------------------------------------------------------
create table notificacion (
  id_notificacion uuid primary key default gen_random_uuid(),
  id_empleado     uuid not null references empleado (id_empleado),
  id_cita         uuid references cita (id_cita),
  tipo            tipo_notificacion not null,
  titulo          text not null,
  detalle         text,
  leida_en        timestamptz,
  fecha_creacion  timestamptz not null default now(),
  -- Cola del push (Expo): el servidor envía lo PENDIENTE y lo marca; nada de esto lo ve la app.
  push_estado     text not null default 'PENDIENTE'
                  check (push_estado in ('PENDIENTE', 'ENVIADO', 'OMITIDO', 'FALLIDO')),
  push_intentos   smallint not null default 0,
  push_proximo    timestamptz not null default now(),
  push_enviado_en timestamptz
);
create index notificacion_empleado_ix on notificacion (id_empleado, fecha_creacion desc);
create index notificacion_push_ix on notificacion (push_proximo) where push_estado = 'PENDIENTE';

-- Un ticket por mensaje aceptado por Expo; unos 15 min después se consulta su recibo para dar de baja tokens muertos.
create table push_ticket (
  id_ticket       text primary key,
  id_dispositivo  uuid not null references dispositivo_empleado (id_dispositivo) on delete cascade,
  fecha_envio     timestamptz not null default now()
);
create index push_ticket_envio_ix on push_ticket (fecha_envio);

-- Avisos para el CLIENTE: el barbero agregó o quitó un servicio extra de su cita.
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

-- Avisos al CLIENTE cuando la barbería le cancela una cita (decisión del personal, cierre del día o día libre
-- del barbero sin programación previa). Mismo esquema que los del barbero: historial + cola del push (Expo).
create table dispositivo_cliente (
  id_dispositivo      uuid primary key default gen_random_uuid(),
  id_cliente          uuid not null references cliente (id_cliente),
  token_push          text not null unique,
  activo              boolean not null default true,
  fecha_actualizacion timestamptz not null default now()
);
create index dispositivo_cliente_ix on dispositivo_cliente (id_cliente, activo);

create table notificacion_cliente (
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
create index notificacion_cliente_ix on notificacion_cliente (id_cliente, fecha_creacion desc);
create index notificacion_cliente_push_ix on notificacion_cliente (push_proximo) where push_estado = 'PENDIENTE';

create table push_ticket_cliente (
  id_ticket       text primary key,
  id_dispositivo  uuid not null references dispositivo_cliente (id_dispositivo) on delete cascade,
  fecha_envio     timestamptz not null default now()
);
create index push_ticket_cliente_envio_ix on push_ticket_cliente (fecha_envio);

-- =====================================================================
-- TRIGGERS
-- =====================================================================
create function private.tocar_fecha_actualizacion() returns trigger
language plpgsql as $$
begin
  new.fecha_actualizacion := now();
  return new;
end $$;

create trigger servicio_touch before update on servicio
  for each row execute function private.tocar_fecha_actualizacion();
create trigger cita_touch before update on cita
  for each row execute function private.tocar_fecha_actualizacion();
create trigger dispositivo_touch before update on dispositivo_empleado
  for each row execute function private.tocar_fecha_actualizacion();
create trigger dispositivo_cliente_touch before update on dispositivo_cliente
  for each row execute function private.tocar_fecha_actualizacion();

-- Transiciones de estado (red de seguridad; la lógica principal vive en FastAPI)
create function private.cita_validar_estado() returns trigger
language plpgsql as $$
begin
  if old.estado = 'CANCELADA' and new.estado <> 'CANCELADA' then
    raise exception 'Una cita cancelada no puede cambiar de estado';
  end if;
  if old.estado = 'ATENDIDO' and new.estado = 'CANCELADA' then
    raise exception 'Una cita atendida no puede cancelarse';
  end if;
  if new.estado = 'CANCELADA' and old.estado <> 'CANCELADA' and new.fecha_cancelacion is null then
    new.fecha_cancelacion := now();
  end if;
  return new;
end $$;

create trigger cita_estado_guard before update of estado on cita
  for each row execute function private.cita_validar_estado();

-- Servicio personalizado: la descripción es obligatoria.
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

-- Historial y auditoría: solo inserción
create function private.bloquear_modificacion() returns trigger
language plpgsql as $$
begin
  raise exception 'La tabla % es de solo inserción', tg_table_name;
end $$;

create trigger historial_cita_append_only before update or delete on historial_cita
  for each row execute function private.bloquear_modificacion();
create trigger auditoria_append_only before update or delete on auditoria
  for each row execute function private.bloquear_modificacion();

-- =====================================================================
-- DISPONIBILIDAD
-- Devuelve la grilla de inicios posibles para un barbero en una fecha
-- local de la barbería, dado el servicio (duración) y el paso de la grilla.
-- Descarta: barbero inactivo, día cerrado, día libre del barbero, fuera de horario y horas ya
-- pasadas. Una cita no cancelada que se cruza deja el horario NO disponible.
--   p_excluir_cita     : ignora esa cita al calcular (para reprogramarla sin
--                        que su propio horario la bloquee).
--   p_incluir_ocupados : devuelve también los horarios ocupados con
--                        disponible = false (para pintarlos tachados en la app).
-- Solo la usa el backend (service_role).
-- (v2: si ya tenías la v1 instalada, aplica migrations/002_slots_v2.sql)
-- =====================================================================
-- Franjas que rigen ese día para un barbero: especial propio > especial de la barbería > horario semanal,
-- y sobre eso las horas adicionales del día (horas_extra_barbero) ampliando la última franja (FINAL) o la primera (INICIO).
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


create function public.slots_disponibles(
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

-- =====================================================================
-- RLS: solo lectura para empleados autenticados.
-- (service_role de FastAPI se salta RLS. Los clientes finales no tienen
--  políticas: acceden únicamente a través del backend.)
-- =====================================================================
create function private.mi_empleado() returns uuid
language sql stable security definer set search_path = '' as $$
  select id_empleado from public.empleado
  where auth_user_id = (select auth.uid()) and activo
$$;

create function private.mi_barberia() returns uuid
language sql stable security definer set search_path = '' as $$
  select id_barberia from public.empleado
  where auth_user_id = (select auth.uid()) and activo
$$;

create function private.soy_jefe() returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce(
    (select rol = 'JEFE' from public.empleado
     where auth_user_id = (select auth.uid()) and activo), false)
$$;

-- ¿Puede el empleado actual ver esta recomendación? (la creó él, o está
-- asociada a una cita que él puede ver). Security definer para evitar
-- recursión entre las políticas de analisis_ia y recomendacion_ia.
create function private.puede_ver_recomendacion(p_rec uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.recomendacion_ia r
    join public.analisis_ia a on a.id_analisis = r.id_analisis
    where r.id_recomendacion = p_rec and a.id_empleado = private.mi_empleado())
  or exists (
    select 1 from public.cita c
    where c.id_recomendacion_ia = p_rec
      and (c.id_empleado = private.mi_empleado()
           or (private.soy_jefe() and c.id_barberia = private.mi_barberia())))
$$;

create function private.puede_ver_analisis(p_analisis uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (
    select 1 from public.analisis_ia a
    where a.id_analisis = p_analisis and a.id_empleado = private.mi_empleado())
  or exists (
    select 1 from public.recomendacion_ia r
    join public.cita c on c.id_recomendacion_ia = r.id_recomendacion
    where r.id_analisis = p_analisis
      and (c.id_empleado = private.mi_empleado()
           or (private.soy_jefe() and c.id_barberia = private.mi_barberia())))
$$;

alter table barberia             enable row level security;
alter table empleado             enable row level security;
alter table cliente              enable row level security;
alter table categoria_servicio   enable row level security;
alter table servicio             enable row level security;
alter table estilo_corte         enable row level security;
alter table horario_barbero      enable row level security;
alter table dia_no_laborable     enable row level security;
alter table dia_libre_barbero    enable row level security;
alter table horario_especial     enable row level security;
alter table horas_extra_barbero  enable row level security;
alter table analisis_ia          enable row level security;
alter table recomendacion_ia     enable row level security;
alter table cita                 enable row level security;
alter table cita_servicio        enable row level security;
alter table servicio_combo_item  enable row level security;
alter table historial_cita       enable row level security;
alter table auditoria            enable row level security;
alter table dispositivo_empleado enable row level security;
alter table push_ticket          enable row level security;   -- sin políticas: solo el backend lo toca
alter table notificacion         enable row level security;
alter table aviso_cliente        enable row level security;   -- sin políticas: solo el backend lo toca
alter table dispositivo_cliente  enable row level security;   -- sin políticas: solo el backend lo toca
alter table notificacion_cliente enable row level security;   -- sin políticas: solo el backend lo toca
alter table push_ticket_cliente  enable row level security;   -- sin políticas: solo el backend lo toca
alter table imagen_ia            enable row level security;   -- sin políticas: solo el backend lo toca

create policy barberia_sel on barberia for select to authenticated
  using (id_barberia = (select private.mi_barberia()));

create policy empleado_sel on empleado for select to authenticated
  using (id_empleado = (select private.mi_empleado())
         or ((select private.soy_jefe()) and id_barberia = (select private.mi_barberia())));

create policy categoria_sel on categoria_servicio for select to authenticated
  using (id_barberia = (select private.mi_barberia()));

create policy servicio_sel on servicio for select to authenticated
  using (id_barberia = (select private.mi_barberia()));

create policy estilo_sel on estilo_corte for select to authenticated
  using (id_barberia = (select private.mi_barberia()));

create policy dia_no_laborable_sel on dia_no_laborable for select to authenticated
  using (id_barberia = (select private.mi_barberia()));

create policy dia_libre_sel on dia_libre_barbero for select to authenticated
  using (id_empleado = (select private.mi_empleado())
         or ((select private.soy_jefe())
             and exists (select 1 from empleado e
                         where e.id_empleado = dia_libre_barbero.id_empleado
                           and e.id_barberia = (select private.mi_barberia()))));

create policy horario_sel on horario_barbero for select to authenticated
  using (id_empleado = (select private.mi_empleado())
         or ((select private.soy_jefe())
             and exists (select 1 from empleado e
                         where e.id_empleado = horario_barbero.id_empleado
                           and e.id_barberia = (select private.mi_barberia()))));

create policy servicio_combo_item_sel on servicio_combo_item for select to authenticated
  using (exists (select 1 from servicio s where s.id_servicio = servicio_combo_item.id_combo
                   and s.id_barberia = (select private.mi_barberia())));

create policy cita_servicio_sel on cita_servicio for select to authenticated
  using (exists (select 1 from cita c where c.id_cita = cita_servicio.id_cita));

create policy cita_sel on cita for select to authenticated
  using (id_empleado = (select private.mi_empleado())
         or ((select private.soy_jefe()) and id_barberia = (select private.mi_barberia())));

-- Un empleado ve a los clientes que tienen alguna cita visible para él
create policy cliente_sel on cliente for select to authenticated
  using (exists (select 1 from cita c where c.id_cliente = cliente.id_cliente));

create policy historial_sel on historial_cita for select to authenticated
  using (exists (select 1 from cita c where c.id_cita = historial_cita.id_cita));

create policy analisis_sel on analisis_ia for select to authenticated
  using ((select private.puede_ver_analisis(id_analisis)));

create policy recomendacion_sel on recomendacion_ia for select to authenticated
  using ((select private.puede_ver_recomendacion(id_recomendacion)));

create policy auditoria_sel on auditoria for select to authenticated
  using ((select private.soy_jefe()) and id_barberia = (select private.mi_barberia()));

create policy notificacion_sel on notificacion for select to authenticated
  using (id_empleado = (select private.mi_empleado()));

-- dispositivo_empleado: sin políticas => solo el backend (tokens sensibles)

-- =====================================================================
-- PERMISOS
-- =====================================================================
revoke all on all tables    in schema public from anon;
revoke all on all functions in schema public from anon;
revoke insert, update, delete, truncate on all tables in schema public from authenticated;
revoke all on dispositivo_empleado from authenticated;
revoke all on push_ticket from authenticated;
revoke all on dispositivo_cliente from authenticated;
revoke all on notificacion_cliente from authenticated;
revoke all on push_ticket_cliente from authenticated;
revoke all on function public.slots_disponibles(uuid, date, integer, integer, uuid, boolean) from public, anon, authenticated;
grant execute on function public.slots_disponibles(uuid, date, integer, integer, uuid, boolean) to service_role;

grant usage on schema private to authenticated;
