-- =====================================================================
-- BarB · Datos de ejemplo (basados en las pantallas del diseño)
-- Ejecutar DESPUÉS de 01_schema.sql. Solo para desarrollo/pruebas.
-- Las fechas de las citas son relativas a "hoy" (hora de Guayaquil).
-- Los empleados quedan sin auth_user_id: vincúlalos después de crear sus
-- usuarios en Supabase Auth (update empleado set auth_user_id = ... ).
-- =====================================================================
do $$
declare
  tz    text := 'America/Guayaquil';
  hoy   date := (now() at time zone 'America/Guayaquil')::date;

  v_barb uuid; v_jefe uuid; v_mateo uuid; v_diego uuid; v_andres uuid;
  k_cabello uuid; k_barba uuid; k_combo uuid; k_estetica uuid;
  s_corte uuid; s_barba uuid; s_combo uuid; s_cejas uuid;
  e_medio uuid; e_bajo uuid; e_alto uuid;
  c_laura uuid; c_luis uuid; c_camila uuid;
  v_an uuid; r1 uuid; r2 uuid; r3 uuid;
begin
  insert into barberia (nombre, direccion, telefono, correo)
  values ('BarB', 'Guayaquil, Ecuador', '+593990000000', 'hola@barb.app')
  returning id_barberia into v_barb;

  -- Empleados (Andrés está INACTIVO, como en la pantalla Equipo)
  -- IMPORTANTE: el correo del personal es con el que entran con Google. Para probar como jefe,
  -- cambia 'jefe@barb.app' por TU Gmail:  update empleado set correo = 'tu@gmail.com' where rol = 'JEFE';
  insert into empleado (id_barberia, nombres, apellidos, telefono, correo, rol, activo)
  values (v_barb, 'Carlos', 'Mendoza', '+593991110000', 'jefe@barb.app', 'JEFE', true)
  returning id_empleado into v_jefe;
  insert into empleado (id_barberia, nombres, apellidos, telefono, correo, rol, activo)
  values (v_barb, 'Mateo', 'Ríos', '+593991110001', 'mateo@barb.app', 'BARBERO', true)
  returning id_empleado into v_mateo;
  insert into empleado (id_barberia, nombres, apellidos, telefono, correo, rol, activo)
  values (v_barb, 'Diego', 'Vera', '+593991110002', 'diego@barb.app', 'BARBERO', true)
  returning id_empleado into v_diego;
  insert into empleado (id_barberia, nombres, apellidos, telefono, correo, rol, activo)
  values (v_barb, 'Andrés', 'Cruz', '+593991110003', 'andres@barb.app', 'BARBERO', false)
  returning id_empleado into v_andres;

  -- Categorías
  insert into categoria_servicio (id_barberia, nombre) values (v_barb, 'Cabello')  returning id_categoria into k_cabello;
  insert into categoria_servicio (id_barberia, nombre) values (v_barb, 'Barba')    returning id_categoria into k_barba;
  insert into categoria_servicio (id_barberia, nombre) values (v_barb, 'Combos')   returning id_categoria into k_combo;
  insert into categoria_servicio (id_barberia, nombre) values (v_barb, 'Estética') returning id_categoria into k_estetica;

  -- Servicios
  insert into servicio (id_barberia, id_categoria, nombre, duracion_minutos, precio_min, precio_max, incluye_cabello, incluye_barba, activo)
  values (v_barb, k_cabello, 'Corte de cabello', 30, 5.00, 7.00, true, false, true) returning id_servicio into s_corte;
  insert into servicio (id_barberia, id_categoria, nombre, duracion_minutos, precio_min, precio_max, incluye_cabello, incluye_barba, activo)
  values (v_barb, k_barba, 'Barba', 20, 3.00, 5.00, false, true, true) returning id_servicio into s_barba;
  insert into servicio (id_barberia, id_categoria, nombre, duracion_minutos, precio_min, precio_max, incluye_cabello, incluye_barba, es_combo, activo)
  values (v_barb, k_combo, 'Corte + barba', 50, 8.00, 10.00, true, true, true, true) returning id_servicio into s_combo;
  insert into servicio_combo_item (id_combo, id_servicio) values (s_combo, s_corte), (s_combo, s_barba);
  insert into servicio (id_barberia, id_categoria, nombre, duracion_minutos, precio_min, precio_max, incluye_cabello, incluye_barba, activo)
  values (v_barb, k_estetica, 'Perfilado de cejas', 15, 1.50, 2.50, false, false, true) returning id_servicio into s_cejas;
  -- Extras de ejemplo (el barbero los suma a una cita; el jefe los edita desde Servicios).
  insert into servicio (id_barberia, id_categoria, nombre, duracion_minutos, precio_min, precio_max, incluye_cabello, incluye_barba, activo) values
    (v_barb, k_estetica, 'Diseño en el cabello', 20, 2.00, 4.00, false, false, true),
    (v_barb, k_estetica, 'Diseño de barba',      30, 3.00, 5.00, false, false, true),
    (v_barb, k_estetica, 'Mascarilla facial',    15, 2.00, 3.00, false, false, true);
  -- Simulación con IA: se suma a la cita cuando el barbero genera cortes con IA (no dura nada en la agenda).
  insert into servicio (id_barberia, id_categoria, nombre, duracion_minutos, precio_min, precio_max, es_simulacion_ia, activo)
  values (v_barb, k_estetica, 'Simulación de corte con IA', 0, 1.00, 2.00, true, true);
  insert into servicio (id_barberia, id_categoria, nombre, descripcion, duracion_minutos, precio_min, precio_max, incluye_cabello, incluye_barba, es_personalizado, activo)
  values (v_barb, null, 'Otro / personalizado', 'Cuéntanos qué quieres. El barbero confirma el precio al atenderte.', 60, 0.00, 0.00, false, false, true, true);

  -- Estilos del selector "Tipo de corte"
  insert into estilo_corte (id_barberia, nombre, zona, orden) values
    (v_barb, 'Degradado bajo',  'CABELLO', 1),
    (v_barb, 'Degradado medio', 'CABELLO', 2),
    (v_barb, 'Degradado alto',  'CABELLO', 3),
    (v_barb, 'Corte clásico',   'CABELLO', 4),
    (v_barb, 'Texturizado',     'CABELLO', 5),
    (v_barb, 'Tijera completo', 'CABELLO', 6),
    (v_barb, 'Barba perfilada', 'BARBA',   7);
  select id_estilo into e_bajo  from estilo_corte where nombre = 'Degradado bajo';
  select id_estilo into e_medio from estilo_corte where nombre = 'Degradado medio';
  select id_estilo into e_alto  from estilo_corte where nombre = 'Degradado alto';

  -- Horarios: lun-vie 09-18. Sábado: Mateo y Andrés 09-14, Diego 09-18. Domingo cerrado.
  insert into horario_barbero (id_empleado, dia_semana, hora_inicio, hora_fin)
  select e, d, time '09:00', time '18:00'
  from unnest(array[v_mateo, v_diego, v_andres]) e, generate_series(1, 5) d;
  insert into horario_barbero (id_empleado, dia_semana, hora_inicio, hora_fin) values
    (v_mateo,  6, '09:00', '14:00'),
    (v_diego,  6, '09:00', '18:00'),
    (v_andres, 6, '09:00', '14:00');

  -- Feriado: lunes 2 de noviembre
  insert into dia_no_laborable (id_barberia, fecha, motivo, creado_por)
  values (v_barb, date '2026-11-02', 'Feriado', v_jefe);

  -- Clientes de ejemplo (en la app real se crean solos al entrar con Google)
  insert into cliente (correo, correo_verificado_en, telefono, nombres, consentimiento_fotos_en)
  values ('laura@ejemplo.com', now(), '+593990004521', 'Laura', now()) returning id_cliente into c_laura;
  insert into cliente (correo, correo_verificado_en, telefono, nombres, consentimiento_fotos_en)
  values ('luis@ejemplo.com', now(), '+593981110001', 'Luis', now()) returning id_cliente into c_luis;
  insert into cliente (correo, correo_verificado_en, telefono, nombres)
  values ('camila@ejemplo.com', now(), '+593982220002', 'Camila') returning id_cliente into c_camila;

  -- IA: análisis de Luis con 3 opciones de cabello; elige la 2
  insert into analisis_ia (id_cliente, tipo_origen, imagen_original_path, forma_rostro, tipo_cabello, estado_analisis, modelo_version)
  values (c_luis, 'CLIENTE', 'analisis/seed/luis-original.jpg', 'OVALADO', 'ONDULADO', 'COMPLETADO', 'seed')
  returning id_analisis into v_an;
  insert into recomendacion_ia (id_analisis, id_cliente, id_estilo, zona, numero_opcion, imagen_generada_path, descripcion, seleccionada)
  values (v_an, c_luis, e_bajo,  'CABELLO', 1, 'analisis/seed/luis-op1.jpg', 'Degradado bajo clásico', false)
  returning id_recomendacion into r1;
  insert into recomendacion_ia (id_analisis, id_cliente, id_estilo, zona, numero_opcion, imagen_generada_path, descripcion, seleccionada)
  values (v_an, c_luis, e_medio, 'CABELLO', 2, 'analisis/seed/luis-op2.jpg', 'Degradado medio con textura arriba', true)
  returning id_recomendacion into r2;
  insert into recomendacion_ia (id_analisis, id_cliente, id_estilo, zona, numero_opcion, imagen_generada_path, descripcion, seleccionada)
  values (v_an, c_luis, e_alto,  'CABELLO', 3, 'analisis/seed/luis-op3.jpg', 'Degradado alto con volumen', false)
  returning id_recomendacion into r3;

  -- Citas de HOY con Mateo (pantalla "Agenda de hoy")
  insert into cita (id_barberia, id_cliente, alias_cliente, telefono_contacto, id_empleado, id_servicio, id_estilo,
                    fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final, metodo_pago, estado)
  values (v_barb, c_laura, 'Sofía', '+593990004521', v_mateo, s_corte, e_medio,
          (hoy + time '09:00') at time zone tz, (hoy + time '09:30') at time zone tz, 30, 6.00, 'EFECTIVO', 'ATENDIDO');

  insert into cita (id_barberia, id_cliente, telefono_contacto, id_empleado, id_servicio, id_recomendacion_ia,
                    fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final)
  values (v_barb, c_luis, '+593981110001', v_mateo, s_combo, r2,
          (hoy + time '10:00') at time zone tz, (hoy + time '10:50') at time zone tz, 50, 9.00);

  insert into cita (id_barberia, id_cliente, telefono_contacto, id_empleado, id_servicio,
                    fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final)
  values (v_barb, c_camila, '+593982220002', v_mateo, s_barba,
          (hoy + time '11:30') at time zone tz, (hoy + time '11:50') at time zone tz, 20, 4.00);

  -- Próximas citas de Laura (pantalla "Mis citas")
  insert into cita (id_barberia, id_cliente, alias_cliente, telefono_contacto, id_empleado, id_servicio, id_estilo,
                    fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final)
  values (v_barb, c_laura, 'Sofía', '+593990004521', v_mateo, s_corte, e_medio,
          ((hoy + 1) + time '10:00') at time zone tz, ((hoy + 1) + time '10:30') at time zone tz, 30, 6.00);

  insert into cita (id_barberia, id_cliente, telefono_contacto, id_empleado, id_servicio,
                    fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final)
  values (v_barb, c_laura, '+593990004521', v_diego, s_barba,
          ((hoy + 2) + time '16:00') at time zone tz, ((hoy + 2) + time '16:20') at time zone tz, 20, 4.00);

  -- Cita cancelada (no bloquea el horario)
  insert into cita (id_barberia, id_cliente, telefono_contacto, id_empleado, id_servicio,
                    fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final,
                    estado, cancelada_por, motivo_cancelacion, fecha_cancelacion)
  values (v_barb, c_laura, '+593990004521', v_mateo, s_combo,
          ((hoy - 3) + time '11:00') at time zone tz, ((hoy - 3) + time '11:50') at time zone tz, 50, 9.00,
          'CANCELADA', 'CLIENTE', 'cambio de horario', now() - interval '4 days');

  -- Servicios de cada cita (una línea por cita en los datos de ejemplo)
  insert into cita_servicio (id_cita, id_servicio, orden, nombre, duracion_minutos, precio, precio_min, precio_max)
  select c.id_cita, c.id_servicio, 1, s.nombre, c.duracion_aplicada_minutos, c.precio_final, s.precio_min, s.precio_max
  from cita c join servicio s on s.id_servicio = c.id_servicio;

  -- Historial: evento de creación para cada cita, y la cancelación
  insert into historial_cita (id_cita, tipo_actor, id_cliente_actor, tipo_evento, valores_nuevos)
  select id_cita, 'CLIENTE', id_cliente, 'CREACION',
         jsonb_build_object('inicio', fecha_hora_inicio, 'id_empleado', id_empleado, 'id_servicio', id_servicio)
  from cita;
  insert into historial_cita (id_cita, tipo_actor, id_cliente_actor, tipo_evento, valores_anteriores, valores_nuevos, motivo)
  select id_cita, 'CLIENTE', id_cliente, 'CANCELACION',
         jsonb_build_object('estado', 'POR_ATENDER'), jsonb_build_object('estado', 'CANCELADA'), motivo_cancelacion
  from cita where estado = 'CANCELADA';

  -- Avisos de Mateo (pantalla "Avisos")
  insert into notificacion (id_empleado, id_cita, tipo, titulo, detalle, fecha_creacion)
  select v_mateo, id_cita, 'NUEVA_CITA', 'Nueva cita', 'Luis · Corte + barba', now() - interval '3 hours'
  from cita where id_cliente = c_luis;
  insert into notificacion (id_empleado, tipo, titulo, detalle, fecha_creacion)
  values (v_mateo, 'CITA_REPROGRAMADA', 'Cita reprogramada', 'Camila · de 11:30 a 12:00', now() - interval '4 hours'),
         (v_mateo, 'CITA_CANCELADA',    'Cita cancelada',     'Sofía · 09:00 liberado',     now() - interval '1 day');

  -- Dispositivo push de Mateo (token de ejemplo)
  insert into dispositivo_empleado (id_empleado, token_push)
  values (v_mateo, 'ExponentPushToken[seed-mateo]');
end $$;
