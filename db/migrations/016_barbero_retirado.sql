-- 016: barbero retirado (el jefe lo quita del equipo y esa persona pasa a entrar como un cliente más).
-- Se corre una sola vez sobre bases que ya tenían 015. El historial, los reportes y las citas del barbero no se tocan.
alter table empleado add column retirado_en timestamptz;
alter table empleado add constraint empleado_retirado_inactivo
  check (retirado_en is null or (not activo and rol = 'BARBERO'));
