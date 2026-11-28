-- 010: favoritos del Estilo IA (cambio 4/5 de la revisión del tutor).
-- Se corre una sola vez sobre bases que ya tenían 009. En una base nueva NO hace falta (01_schema.sql ya lo incluye).
--
-- recomendacion_ia.favorita: el cliente marca con ★ los cortes que le gustaron.
-- Los favoritos se conservan siempre (con su imagen); los demás pueden depurarse cuando se conecte la IA real.
begin;

alter table recomendacion_ia add column if not exists favorita boolean not null default false;
create index if not exists recomendacion_favoritas_ix on recomendacion_ia (id_cliente) where favorita;

commit;
