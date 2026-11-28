-- 012: la selfie del cliente ya no se guarda para siempre.
-- Se corre una sola vez sobre bases que ya tenían 011. En una base nueva NO hace falta (01_schema.sql ya lo incluye).
--
-- imagen_ia.vence_en: hasta cuándo vive la selfie (tipo ORIGINAL). El backend la renueva al generar y al terminar de
-- generar, y la borra (a) cuando la persona toca la «X», (b) cuando sube otra foto y (c) sola, cuando vence
-- (30 minutos sin actividad). Las imágenes GENERADAS no vencen: son la galería de la persona (vence_en es nulo).
--
-- Las selfies que ya estaban guardadas quedan vencidas desde ahora: la próxima limpieza del servidor las borra.
begin;

alter table imagen_ia add column vence_en timestamptz;
update imagen_ia set vence_en = now() where tipo = 'ORIGINAL';
alter table imagen_ia add constraint imagen_vence_ck check ((tipo = 'ORIGINAL') = (vence_en is not null));
create index imagen_ia_vence_ix on imagen_ia (vence_en) where tipo = 'ORIGINAL';

commit;
