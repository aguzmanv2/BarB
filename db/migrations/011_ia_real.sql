-- 011: Estilo IA real (se integra el modelo probado en Colab).
-- Se corre una sola vez sobre bases que ya tenían 010. En una base nueva NO hace falta (01_schema.sql ya lo incluye).
--
-- 1) analisis_ia.textura_cabello: textura que elige la persona dentro de su tipo de cabello, escala 1A-4C.
--    Debe ser coherente con tipo_cabello (LISO = 1, ONDULADO = 2, RIZADO = 3, CRESPO = 4; en la pantalla "Afro" es CRESPO).
-- 2) analisis_ia.forma_detectada: forma de rostro que midió el modelo en la selfie. forma_rostro sigue siendo la que se USÓ
--    (puede ser la corregida por la persona).
-- 3) recomendacion_ia.corte_codigo y nombre_corte: los cortes del modelo no están en estilo_corte (ese catálogo es de fotos de la
--    barbería), así que se guardan con su código y su nombre. Una propuesta es de un estilo del catálogo O de un corte del modelo.
-- 4) imagen_ia: la selfie y las imágenes generadas, guardadas en la base (como las fotos de estilo_corte, sin Storage).
--    Sin políticas: solo el backend la toca, y la API solo las entrega a su dueño.
begin;

alter table analisis_ia
  add column textura_cabello text,
  add column forma_detectada forma_rostro;
alter table analisis_ia add constraint analisis_textura_formato_ck
  check (textura_cabello is null or textura_cabello ~ '^[1-4][A-C]$');
alter table analisis_ia add constraint analisis_textura_tipo_ck
  check (textura_cabello is null or tipo_cabello is null
         or left(textura_cabello, 1) = case tipo_cabello when 'LISO' then '1' when 'ONDULADO' then '2'
                                                         when 'RIZADO' then '3' when 'CRESPO' then '4' end);

alter table recomendacion_ia
  add column corte_codigo text,
  add column nombre_corte text;
alter table recomendacion_ia add constraint recomendacion_estilo_o_corte_ck
  check (id_estilo is null or corte_codigo is null);

create table imagen_ia (
  id_imagen        uuid primary key default gen_random_uuid(),
  id_analisis      uuid not null references analisis_ia (id_analisis) on delete cascade,
  id_recomendacion uuid references recomendacion_ia (id_recomendacion) on delete cascade,   -- solo las GENERADA
  tipo             text not null check (tipo in ('ORIGINAL', 'GENERADA')),
  contenido        bytea not null check (octet_length(contenido) between 1 and 2000000),    -- máx. 2 MB
  mime             text not null check (mime in ('image/jpeg', 'image/png', 'image/webp')),
  fecha_creacion   timestamptz not null default now(),
  check ((tipo = 'ORIGINAL') = (id_recomendacion is null))
);
create unique index imagen_ia_original_uk on imagen_ia (id_analisis) where tipo = 'ORIGINAL';
create unique index imagen_ia_generada_uk on imagen_ia (id_recomendacion) where tipo = 'GENERADA';
alter table imagen_ia enable row level security;   -- sin políticas: solo el backend lo toca

commit;
