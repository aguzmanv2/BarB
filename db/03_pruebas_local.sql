-- Batería de pruebas BarB (se ejecuta como superusuario; cambia de rol para RLS)
drop schema if exists t cascade;
create schema t;
create table t.res (n serial, nombre text, ok boolean, detalle text);
grant usage on schema t to public;
grant all on t.res to public;
grant usage on sequence t.res_n_seq to public;

create function t.expect_fail(p_nombre text, p_pat text, p_stmts text[]) returns void
language plpgsql as $$
declare s text;
begin
  begin
    foreach s in array p_stmts loop execute s; end loop;
    raise exception 'rollback_sentinel';
  exception when others then
    if sqlerrm = 'rollback_sentinel' then
      insert into t.res values (default, p_nombre, false, 'NO falló (debía fallar)');
    elsif sqlerrm ~* p_pat then
      insert into t.res values (default, p_nombre, true, left(sqlerrm, 90));
    else
      insert into t.res values (default, p_nombre, false, 'error inesperado: ' || left(sqlerrm, 140));
    end if;
  end;
end $$;

create function t.expect_ok(p_nombre text, p_stmts text[]) returns void
language plpgsql as $$
declare s text;
begin
  begin
    foreach s in array p_stmts loop execute s; end loop;
    raise exception 'rollback_sentinel';
  exception when others then
    if sqlerrm = 'rollback_sentinel' then
      insert into t.res values (default, p_nombre, true, null);
    else
      insert into t.res values (default, p_nombre, false, 'falló: ' || left(sqlerrm, 140));
    end if;
  end;
end $$;

create function t.assert_eq(p_nombre text, p_actual text, p_esperado text) returns void
language sql as $$
  insert into t.res values (default, p_nombre, p_actual is not distinct from p_esperado,
    'actual=' || coalesce(p_actual, 'NULL') || ' esperado=' || p_esperado);
$$;

-- cita rápida de Laura con el barbero/servicio/hora indicados
create function t.nueva_cita(p_emp uuid, p_srv uuid, p_ini timestamptz, p_dur int) returns void
language sql as $$
  insert into cita (id_barberia, id_cliente, telefono_contacto, id_empleado, id_servicio,
                    fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final)
  select b.id_barberia, c.id_cliente, c.telefono, p_emp, p_srv, p_ini,
         p_ini + p_dur * interval '1 minute', p_dur, 1
  from barberia b, cliente c where c.nombres = 'Laura' and b.nombre = 'BarB';
$$;

-- ---- variables ----
select (now() at time zone 'America/Guayaquil')::date as hoy \gset
select id_empleado as mateo  from empleado where nombres = 'Mateo' \gset
select id_empleado as diego  from empleado where nombres = 'Diego' \gset
select id_empleado as andres from empleado where nombres = 'Andrés' \gset
select id_empleado as jefe   from empleado where rol = 'JEFE' \gset
select id_servicio as s_corte from servicio where nombre = 'Corte de cabello' \gset
select id_servicio as s_barba from servicio where nombre = 'Barba' \gset
select id_servicio as s_combo from servicio where nombre = 'Corte + barba' \gset
select id_cliente as laura from cliente where nombres = 'Laura' \gset
select id_cliente as luis  from cliente where nombres = 'Luis' \gset
select id_recomendacion as r1 from recomendacion_ia where numero_opcion = 1 \gset
select id_recomendacion as r2 from recomendacion_ia where seleccionada \gset
select id_estilo as e_medio from estilo_corte where nombre = 'Degradado medio' \gset
select (:'hoy'::date + 1)::text as manana \gset
-- próximo sábado y domingo, al menos 7 días adelante (para que no dependan de "ahora")
select (:'hoy'::date + ((6 - extract(isodow from :'hoy'::date)::int + 7) % 7) + 7)::text as sab \gset
select (:'hoy'::date + ((7 - extract(isodow from :'hoy'::date)::int + 7) % 7) + 7)::text as dom \gset

-- =====================================================================
-- A. Doble reserva / solapes
-- =====================================================================
select t.expect_fail('A1 solape parcial (10:20 vs 10:00-10:50)', 'cita_sin_solape',
  array[format('select t.nueva_cita(%L,%L,%L::timestamptz,30)', :'mateo', :'s_corte', :'hoy' || ' 10:20-05')]);
select t.expect_fail('A2 mismo inicio, distinta duración', 'cita_sin_solape',
  array[format('select t.nueva_cita(%L,%L,%L::timestamptz,20)', :'mateo', :'s_barba', :'hoy' || ' 10:00-05')]);
select t.expect_fail('A3 cita contenida dentro de otra (10:10-10:30)', 'cita_sin_solape',
  array[format('select t.nueva_cita(%L,%L,%L::timestamptz,20)', :'mateo', :'s_barba', :'hoy' || ' 10:10-05')]);
select t.expect_ok('A4 citas contiguas permitidas (10:50-11:20)',
  array[format('select t.nueva_cita(%L,%L,%L::timestamptz,30)', :'mateo', :'s_corte', :'hoy' || ' 10:50-05')]);
select t.expect_ok('A5 otro barbero, misma hora (Diego 10:00)',
  array[format('select t.nueva_cita(%L,%L,%L::timestamptz,30)', :'diego', :'s_corte', :'hoy' || ' 10:00-05')]);
select t.expect_ok('A6 sobre una cita cancelada sí se puede reservar',
  array[format('select t.nueva_cita(%L,%L,%L::timestamptz,30)', :'mateo', :'s_corte', ((:'hoy'::date - 3)::text || ' 11:10-05'))]);
select t.expect_ok('A7 cancelar libera el horario',
  array[
    format($q$update cita set estado='CANCELADA', cancelada_por='CLIENTE' where id_empleado=%L and fecha_hora_inicio=%L::timestamptz$q$, :'mateo', :'hoy' || ' 10:00-05'),
    format('select t.nueva_cita(%L,%L,%L::timestamptz,30)', :'mateo', :'s_corte', :'hoy' || ' 10:20-05')]);

-- =====================================================================
-- B. Integridad y reglas
-- =====================================================================
select t.expect_fail('B1 servicio de OTRA barbería (FK compuesta)', 'foreign key',
  array[
    $q$insert into barberia (nombre) values ('Otra')$q$,
    $q$insert into servicio (id_barberia, nombre, duracion_minutos, precio_min, precio_max) select id_barberia, 'X', 30, 1, 1 from barberia where nombre = 'Otra'$q$,
    format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final)
              select b.id_barberia,%L,'+593990004521',%L,s.id_servicio,%L::timestamptz,%L::timestamptz + interval '30 minutes',30,1
              from barberia b, servicio s where b.nombre='BarB' and s.nombre='X'$q$,
           :'laura', :'mateo', :'manana' || ' 14:00-05', :'manana' || ' 14:00-05')]);
select t.expect_fail('B2 recomendación de otro cliente (FK compuesta)', 'foreign key',
  array[format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,id_recomendacion_ia,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final)
                  select b.id_barberia,%L,'+593990004521',%L,%L,%L,%L::timestamptz,%L::timestamptz + interval '30 minutes',30,6 from barberia b$q$,
                :'laura', :'mateo', :'s_corte', :'r2', :'manana' || ' 14:00-05', :'manana' || ' 14:00-05')]);
select t.expect_ok('B3 recomendación propia sí permitida',
  array[format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,id_recomendacion_ia,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final)
                  select b.id_barberia,%L,'+593981110001',%L,%L,%L,%L::timestamptz,%L::timestamptz + interval '30 minutes',30,6 from barberia b$q$,
                :'luis', :'mateo', :'s_corte', :'r2', :'manana' || ' 14:00-05', :'manana' || ' 14:00-05')]);
select t.expect_fail('B4 estilo + IA a la vez (excluyentes)', 'cita_estilo_o_ia',
  array[format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,id_estilo,id_recomendacion_ia,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final)
                  select b.id_barberia,%L,'+593981110001',%L,%L,%L,%L,%L::timestamptz,%L::timestamptz + interval '30 minutes',30,6 from barberia b$q$,
                :'luis', :'mateo', :'s_corte', :'e_medio', :'r2', :'manana' || ' 14:00-05', :'manana' || ' 14:00-05')]);
select t.expect_fail('B5 fin ≠ inicio + duración', 'cita_fin_coherente',
  array[format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final)
                  select b.id_barberia,%L,'+593990004521',%L,%L,%L::timestamptz,%L::timestamptz + interval '45 minutes',30,6 from barberia b$q$,
                :'laura', :'mateo', :'s_corte', :'manana' || ' 15:00-05', :'manana' || ' 15:00-05')]);
select t.expect_fail('B6 cancelar sin indicar quién canceló', 'cita_cancelacion_coherente',
  array[$q$update cita set estado='CANCELADA' where estado='POR_ATENDER' and id_empleado = (select id_empleado from empleado where nombres='Mateo') and fecha_hora_inicio::date = current_date + 1$q$]);
select t.expect_ok('B7 cancelar fija fecha_cancelacion automáticamente',
  array[
    $q$update cita set estado='CANCELADA', cancelada_por='CLIENTE' where id_cita = (select id_cita from cita where estado='POR_ATENDER' limit 1)$q$,
    $q$do $d$ begin if not exists (select 1 from cita where estado='CANCELADA' and fecha_cancelacion is not null and cancelada_por is not null) then raise exception 'sin fecha'; end if; end $d$$q$]);
select t.expect_fail('B8 cancelada → atendida no permitido', 'cancelada no puede',
  array[$q$update cita set estado='ATENDIDO' where estado='CANCELADA'$q$]);
select t.expect_fail('B9 atendida → cancelada no permitido', 'atendida no puede',
  array[$q$update cita set estado='CANCELADA', cancelada_por='CLIENTE' where estado='ATENDIDO'$q$]);
select t.expect_ok('B10 por atender → atendido con método de pago',
  array[$q$update cita set estado='ATENDIDO', metodo_pago='EFECTIVO' where id_cita = (select id_cita from cita where estado='POR_ATENDER' limit 1)$q$]);
select t.expect_fail('B11 historial_cita: UPDATE bloqueado', 'solo inserción',
  array[$q$update historial_cita set motivo = 'x'$q$]);
select t.expect_fail('B12 historial_cita: DELETE bloqueado', 'solo inserción',
  array[$q$delete from historial_cita$q$]);
select t.expect_fail('B13 auditoria: UPDATE bloqueado', 'solo inserción',
  array[$q$insert into auditoria (tipo_actor, tipo_accion, entidad) values ('SISTEMA','x','cita')$q$,
        $q$update auditoria set motivo = 'x'$q$]);
select t.expect_fail('B14 solo una recomendación seleccionada por análisis/zona', 'recomendacion_una_seleccionada_uk',
  array[format($q$update recomendacion_ia set seleccionada = true where id_recomendacion = %L$q$, :'r1')]);
select t.expect_fail('B15 horarios solapados del mismo barbero', 'conflicting|exclusion',
  array[format($q$insert into horario_barbero (id_empleado, dia_semana, hora_inicio, hora_fin) values (%L, 1, '17:00', '19:00')$q$, :'mateo')]);
select t.expect_ok('B16 horario partido (mañana/tarde) sin solape',
  array[format($q$update horario_barbero set hora_fin = '13:00' where id_empleado = %L and dia_semana = 2$q$, :'mateo'),
        format($q$insert into horario_barbero (id_empleado, dia_semana, hora_inicio, hora_fin) values (%L, 2, '14:00', '18:00')$q$, :'mateo')]);
select t.expect_fail('B17 día no laborable duplicado', 'duplicate|unique',
  array[$q$insert into dia_no_laborable (id_barberia, fecha) select id_barberia, date '2026-11-02' from barberia$q$]);
select t.expect_fail('B18 teléfono con formato inválido', 'cliente_telefono_check',
  array[$q$insert into cliente (telefono) values ('0999999999')$q$]);
select t.expect_ok('B19 teléfono repetido permitido (es solo contacto; el cliente se identifica por Google)',
  array[$q$insert into cliente (telefono) values ('+593990004521')$q$]);
select t.expect_fail('B20 historial: actor EMPLEADO sin id_empleado', 'check',
  array[$q$insert into historial_cita (id_cita, tipo_actor, tipo_evento) select id_cita, 'EMPLEADO', 'OTRO' from cita limit 1$q$]);
select t.expect_fail('B21 análisis de barbero sin empleado', 'check',
  array[format($q$insert into analisis_ia (id_cliente, tipo_origen, imagen_original_path) values (%L, 'BARBERO', 'x.jpg')$q$, :'luis')]);
select t.expect_fail('B22 no se puede borrar un servicio con citas', 'foreign key',
  array[format($q$delete from servicio where id_servicio = %L$q$, :'s_corte')]);

-- =====================================================================
-- C. Disponibilidad (slots_disponibles)
-- =====================================================================
select t.assert_eq('C1 Mateo mañana, corte 30 min = 17 horarios (10:00 ocupado)',
  (select count(*)::text from slots_disponibles(:'mateo', :'manana'::date, 30, 30)), '17');
select t.assert_eq('C2 el horario 10:00 no aparece',
  (select count(*)::text from slots_disponibles(:'mateo', :'manana'::date, 30, 30)
    where to_char(inicio at time zone 'America/Guayaquil','HH24:MI') = '10:00'), '0');
select t.assert_eq('C3 Mateo mañana, combo 50 min = 15 (se pierden 09:30 y 10:00)',
  (select count(*)::text from slots_disponibles(:'mateo', :'manana'::date, 50, 30)), '15');
select t.assert_eq('C4 primer horario local = 09:00',
  (select to_char(min(inicio) at time zone 'America/Guayaquil','HH24:MI') from slots_disponibles(:'mateo', :'manana'::date, 30, 30)), '09:00');
select t.assert_eq('C5 último horario de un corte de 30 min = 17:30',
  (select to_char(max(inicio) at time zone 'America/Guayaquil','HH24:MI') from slots_disponibles(:'mateo', :'manana'::date, 30, 30)), '17:30');
select t.assert_eq('C6 barbero inactivo (Andrés) = 0',
  (select count(*)::text from slots_disponibles(:'andres', :'manana'::date, 30, 30)), '0');
select t.assert_eq('C7 domingo cerrado = 0',
  (select count(*)::text from slots_disponibles(:'mateo', :'dom'::date, 30, 30)), '0');
select t.assert_eq('C8 feriado 2 nov = 0',
  (select count(*)::text from slots_disponibles(:'mateo', date '2026-11-02', 30, 30)), '0');
select t.assert_eq('C9 sábado Mateo 09-14, 30 min = 10',
  (select count(*)::text from slots_disponibles(:'mateo', :'sab'::date, 30, 30)), '10');
select t.assert_eq('C10 sábado Diego 09-18, 30 min = 18',
  (select count(*)::text from slots_disponibles(:'diego', :'sab'::date, 30, 30)), '18');
select t.assert_eq('C11 paso de 10 min da más horarios que paso de 30',
  (select (count(*) > 17)::text from slots_disponibles(:'mateo', :'manana'::date, 30, 10)), 'true');
select t.assert_eq('C12 hoy: ningún horario cruza una cita ni está en el pasado',
  (select count(*)::text from slots_disponibles(:'mateo', :'hoy'::date, 30, 30) s
    where s.inicio <= now()
       or exists (select 1 from cita c where c.id_empleado = :'mateo' and c.estado <> 'CANCELADA'
                  and tstzrange(c.fecha_hora_inicio, c.fecha_hora_fin) && tstzrange(s.inicio, s.fin))), '0');

select t.assert_eq('C13 incluir_ocupados devuelve 18 y marca 10:00 como no disponible',
  (select count(*)::text || '/' || count(*) filter (where not disponible)::text
     from slots_disponibles(:'mateo', :'manana'::date, 30, 30, null, true)), '18/1');
select t.assert_eq('C14 excluir_cita libera el horario propio (30 min → 18 horarios)',
  (select count(*)::text from slots_disponibles(:'mateo', :'manana'::date, 30, 30,
     (select id_cita from cita where id_empleado = :'mateo' and fecha_hora_inicio = (:'manana' || ' 10:00-05')::timestamptz))), '18');
select t.assert_eq('C15 combo reprogramado sobre su propio intervalo (10:30 con excluir_cita)',
  (select count(*)::text from slots_disponibles(:'mateo', :'manana'::date, 50, 30,
     (select id_cita from cita where id_empleado = :'mateo' and fecha_hora_inicio = (:'manana' || ' 10:00-05')::timestamptz))
   where to_char(inicio at time zone 'America/Guayaquil', 'HH24:MI') = '10:00'), '1');

-- =====================================================================
-- D. RLS y permisos
-- =====================================================================
insert into auth.users (email) values ('mateo@barb.app'), ('diego@barb.app'), ('jefe@barb.app'), ('nadie@x.com');
update empleado set auth_user_id = (select id from auth.users where email = 'mateo@barb.app') where id_empleado = :'mateo';
update empleado set auth_user_id = (select id from auth.users where email = 'diego@barb.app') where id_empleado = :'diego';
update empleado set auth_user_id = (select id from auth.users where email = 'jefe@barb.app')  where id_empleado = :'jefe';
insert into auditoria (id_barberia, tipo_actor, tipo_accion, entidad) select id_barberia, 'SISTEMA', 'seed', 'cita' from barberia;
select id::text as u_mateo from auth.users where email = 'mateo@barb.app' \gset
select id::text as u_diego from auth.users where email = 'diego@barb.app' \gset
select id::text as u_jefe  from auth.users where email = 'jefe@barb.app' \gset
select id::text as u_nadie from auth.users where email = 'nadie@x.com' \gset

-- ===== como MATEO (barbero) =====
set role authenticated;
select set_config('request.jwt.claim.sub', :'u_mateo', false);
select count(*) as m_cita from cita \gset
select count(*) as m_cli  from cliente \gset
select count(*) as m_rec  from recomendacion_ia \gset
select count(*) as m_ana  from analisis_ia \gset
select count(*) as m_his  from historial_cita \gset
select count(*) as m_not  from notificacion \gset
select count(*) as m_srv  from servicio \gset
select count(*) as m_est  from estilo_corte \gset
select count(*) as m_hor  from horario_barbero \gset
select count(*) as m_emp  from empleado \gset
select count(*) as m_aud  from auditoria \gset
select count(*) as m_bar  from barberia \gset
select count(*) as m_dnl  from dia_no_laborable \gset
select t.expect_fail('D-m1 barbero no puede leer dispositivos (tokens)', 'permission denied', array['select * from dispositivo_empleado']);
select t.expect_fail('D-m2 barbero no puede insertar servicios', 'permission denied', array[$q$insert into servicio (id_barberia,nombre,duracion_minutos,precio_min,precio_max) select id_barberia,'Z',10,1,1 from barberia$q$]);
select t.expect_fail('D-m3 barbero no puede actualizar citas directo', 'permission denied', array[$q$update cita set estado='ATENDIDO'$q$]);
select t.expect_fail('D-m4 barbero no puede cambiar su horario', 'permission denied', array[$q$update horario_barbero set hora_fin='23:00'$q$]);
select t.expect_fail('D-m5 barbero no puede ejecutar slots_disponibles', 'permission denied', array[format($q$select * from slots_disponibles(%L, current_date, 30, 30)$q$, :'mateo')]);
reset role;

-- ===== como DIEGO (barbero) =====
set role authenticated;
select set_config('request.jwt.claim.sub', :'u_diego', false);
select count(*) as d_cita from cita \gset
select count(*) as d_cli  from cliente \gset
select count(*) as d_rec  from recomendacion_ia \gset
select count(*) as d_ana  from analisis_ia \gset
select count(*) as d_his  from historial_cita \gset
select count(*) as d_not  from notificacion \gset
select count(*) as d_emp  from empleado \gset
reset role;

-- ===== como JEFE =====
set role authenticated;
select set_config('request.jwt.claim.sub', :'u_jefe', false);
select count(*) as j_cita from cita \gset
select count(*) as j_cli  from cliente \gset
select count(*) as j_rec  from recomendacion_ia \gset
select count(*) as j_ana  from analisis_ia \gset
select count(*) as j_his  from historial_cita \gset
select count(*) as j_not  from notificacion \gset
select count(*) as j_hor  from horario_barbero \gset
select count(*) as j_emp  from empleado \gset
select count(*) as j_aud  from auditoria \gset
reset role;

-- ===== usuario autenticado SIN empleado vinculado =====
set role authenticated;
select set_config('request.jwt.claim.sub', :'u_nadie', false);
select count(*) as n_cita from cita \gset
select count(*) as n_srv  from servicio \gset
select count(*) as n_emp  from empleado \gset
reset role;

-- ===== anon =====
set role anon;
select t.expect_fail('D-a1 anon no lee citas', 'permission denied', array['select * from cita']);
select t.expect_fail('D-a2 anon no lee clientes', 'permission denied', array['select * from cliente']);
select t.expect_fail('D-a3 anon no lee servicios', 'permission denied', array['select * from servicio']);
reset role;

-- ===== service_role (FastAPI) =====
set role service_role;
select count(*) as sr_slots from slots_disponibles(:'mateo', :'manana'::date, 30, 30) \gset
select count(*) as sr_cita from cita \gset
reset role;

select t.assert_eq('D-m  Mateo ve solo sus 5 citas', :'m_cita', '5');
select t.assert_eq('D-m  Mateo ve 3 clientes (los de sus citas)', :'m_cli', '3');
select t.assert_eq('D-m  Mateo ve 1 recomendación (la elegida en su cita)', :'m_rec', '1');
select t.assert_eq('D-m  Mateo ve 1 análisis', :'m_ana', '1');
select t.assert_eq('D-m  Mateo ve el historial de sus 5 citas (6 eventos)', :'m_his', '6');
select t.assert_eq('D-m  Mateo ve sus 3 avisos', :'m_not', '3');
select t.assert_eq('D-m  Mateo ve el catálogo (5 servicios, con el personalizado)', :'m_srv', '5');
select t.assert_eq('D-m  Mateo ve los 7 estilos', :'m_est', '7');
select t.assert_eq('D-m  Mateo ve solo SU horario (6 filas)', :'m_hor', '6');
select t.assert_eq('D-m  Mateo ve solo su ficha de empleado', :'m_emp', '1');
select t.assert_eq('D-m  Mateo NO ve auditoría', :'m_aud', '0');
select t.assert_eq('D-m  Mateo ve su barbería', :'m_bar', '1');
select t.assert_eq('D-m  Mateo ve los días no laborables', :'m_dnl', '1');
select t.assert_eq('D-d  Diego ve solo su 1 cita', :'d_cita', '1');
select t.assert_eq('D-d  Diego ve solo 1 cliente', :'d_cli', '1');
select t.assert_eq('D-d  Diego NO ve la recomendación de otra cita', :'d_rec', '0');
select t.assert_eq('D-d  Diego NO ve el análisis de otra cita', :'d_ana', '0');
select t.assert_eq('D-d  Diego ve el historial de su cita', :'d_his', '1');
select t.assert_eq('D-d  Diego no ve avisos de Mateo', :'d_not', '0');
select t.assert_eq('D-d  Diego ve solo su ficha', :'d_emp', '1');
select t.assert_eq('D-j  Jefe ve las 6 citas', :'j_cita', '6');
select t.assert_eq('D-j  Jefe ve 3 clientes', :'j_cli', '3');
select t.assert_eq('D-j  Jefe ve la recomendación asociada a una cita', :'j_rec', '1');
select t.assert_eq('D-j  Jefe ve el análisis asociado', :'j_ana', '1');
select t.assert_eq('D-j  Jefe ve todo el historial (7)', :'j_his', '7');
select t.assert_eq('D-j  Jefe no ve avisos de empleados', :'j_not', '0');
select t.assert_eq('D-j  Jefe ve los horarios de todos (18)', :'j_hor', '18');
select t.assert_eq('D-j  Jefe ve los 4 empleados', :'j_emp', '4');
select t.assert_eq('D-j  Jefe ve la auditoría de su barbería', :'j_aud', '1');
select t.assert_eq('D-n  usuario sin empleado: 0 citas', :'n_cita', '0');
select t.assert_eq('D-n  usuario sin empleado: 0 servicios', :'n_srv', '0');
select t.assert_eq('D-n  usuario sin empleado: 0 empleados', :'n_emp', '0');
select t.assert_eq('D-s  service_role ejecuta slots_disponibles', (:'sr_slots'::int > 0)::text, 'true');
select t.assert_eq('D-s  service_role lee todas las citas (se salta RLS)', :'sr_cita', '6');


-- =====================================================================
-- E. Correo y servicio personalizado
-- =====================================================================
select id_servicio as s_otro from servicio where es_personalizado \gset
select (:'hoy'::date + 3)::text as d3 \gset

-- Clientes
select t.expect_ok('E1 cliente solo con correo', array[
  $q$insert into cliente (correo, correo_verificado_en) values ('ana@correo.com', now())$q$]);
select t.expect_fail('E2 cliente sin celular ni correo', 'cliente_tiene_contacto',
  array[$q$insert into cliente (nombres) values ('Nadie')$q$]);
select t.expect_fail('E3 correo debe ir en minúsculas', 'correo',
  array[$q$insert into cliente (correo) values ('Ana@Correo.com')$q$]);
select t.expect_fail('E4 correo con formato inválido', 'correo',
  array[$q$insert into cliente (correo) values ('sin-arroba')$q$]);
select t.expect_fail('E5 correo repetido', 'unique|duplicate',
  array[$q$insert into cliente (correo) values ('dup@correo.com')$q$,
        $q$insert into cliente (correo) values ('dup@correo.com')$q$]);
select t.expect_ok('E6 dos clientes sin celular a la vez (null no choca)', array[
  $q$insert into cliente (correo) values ('uno@correo.com')$q$,
  $q$insert into cliente (correo) values ('dos@correo.com')$q$]);

-- Citas de un cliente con correo y sin celular
select t.expect_ok('E7 cita con solo correo de contacto', array[
  format($q$insert into cita (id_barberia,id_cliente,correo_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final)
            select b.id_barberia,%L,'laura@correo.com',%L,%L,%L::timestamptz,%L::timestamptz + interval '30 minutes',30,6 from barberia b where b.nombre='BarB'$q$,
         :'laura', :'mateo', :'s_corte', :'d3' || ' 10:00-05', :'d3' || ' 10:00-05')]);
select t.expect_fail('E8 cita sin ningún contacto', 'cita_contacto_valido',
  array[format($q$insert into cita (id_barberia,id_cliente,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final)
            select b.id_barberia,%L,%L,%L,%L::timestamptz,%L::timestamptz + interval '30 minutes',30,6 from barberia b where b.nombre='BarB'$q$,
         :'laura', :'mateo', :'s_corte', :'d3' || ' 10:00-05', :'d3' || ' 10:00-05')]);

-- Servicio personalizado
select t.assert_eq('E9  existe un único servicio personalizado, de 60 min y $0',
  (select count(*)::text || '/' || min(duracion_minutos)::text || '/' || min(precio_actual)::text from servicio where es_personalizado), '1/60/0.00');
select t.expect_fail('E10 segundo servicio personalizado en la misma barbería', 'servicio_un_personalizado|unique|duplicate',
  array[$q$insert into servicio (id_barberia,nombre,duracion_minutos,precio_min,precio_max,es_personalizado) select id_barberia,'Otro 2',30,0,0,true from barberia where nombre='BarB'$q$]);
select t.expect_fail('E11 personalizado no puede marcar cabello/barba', 'servicio_personalizado_sin_flags',
  array[$q$insert into servicio (id_barberia,nombre,duracion_minutos,precio_min,precio_max,es_personalizado,incluye_cabello) select id_barberia,'Raro',30,0,0,true,true from barberia where nombre='BarB'$q$]);
select t.expect_fail('E12 cita personalizada sin descripción', 'requiere una descripci',
  array[format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final,precio_por_confirmar)
            select b.id_barberia,%L,'+593990004521',%L,%L,%L::timestamptz,%L::timestamptz + interval '60 minutes',60,0,true from barberia b where b.nombre='BarB'$q$,
         :'laura', :'mateo', :'s_otro', :'d3' || ' 11:00-05', :'d3' || ' 11:00-05')]);
select t.expect_fail('E13 cita personalizada con descripción en blanco', 'requiere una descripci',
  array[format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final,precio_por_confirmar,descripcion_personalizada)
            select b.id_barberia,%L,'+593990004521',%L,%L,%L::timestamptz,%L::timestamptz + interval '60 minutes',60,0,true,'   ' from barberia b where b.nombre='BarB'$q$,
         :'laura', :'mateo', :'s_otro', :'d3' || ' 11:00-05', :'d3' || ' 11:00-05')]);
select t.expect_ok('E14 cita personalizada con descripción y precio por confirmar', array[
  format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final,precio_por_confirmar,descripcion_personalizada)
            select b.id_barberia,%L,'+593990004521',%L,%L,%L::timestamptz,%L::timestamptz + interval '60 minutes',60,0,true,'Corte para boda, barba larga' from barberia b where b.nombre='BarB'$q$,
         :'laura', :'mateo', :'s_otro', :'d3' || ' 11:00-05', :'d3' || ' 11:00-05')]);
select t.expect_fail('E15 precio por confirmar exige precio 0', 'cita_precio_pendiente_coherente',
  array[format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final,precio_por_confirmar,descripcion_personalizada)
            select b.id_barberia,%L,'+593990004521',%L,%L,%L::timestamptz,%L::timestamptz + interval '60 minutes',60,5,true,'algo' from barberia b where b.nombre='BarB'$q$,
         :'laura', :'mateo', :'s_otro', :'d3' || ' 11:00-05', :'d3' || ' 11:00-05')]);
select t.expect_fail('E16 el personalizado también respeta el solape (60 min)', 'cita_sin_solape',
  array[
    format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final,precio_por_confirmar,descripcion_personalizada)
            select b.id_barberia,%L,'+593990004521',%L,%L,%L::timestamptz,%L::timestamptz + interval '60 minutes',60,0,true,'algo' from barberia b where b.nombre='BarB'$q$,
         :'laura', :'mateo', :'s_otro', :'d3' || ' 15:00-05', :'d3' || ' 15:00-05'),
    format($q$insert into cita (id_barberia,id_cliente,telefono_contacto,id_empleado,id_servicio,fecha_hora_inicio,fecha_hora_fin,duracion_aplicada_minutos,precio_final)
            select b.id_barberia,%L,'+593990004521',%L,%L,%L::timestamptz,%L::timestamptz + interval '30 minutes',30,6 from barberia b where b.nombre='BarB'$q$,
         :'laura', :'mateo', :'s_corte', :'d3' || ' 15:30-05', :'d3' || ' 15:30-05')]);

-- Google: identificador estable y celular de contacto
select t.expect_ok('E17 cliente con google_sub, correo y foto', array[
  $q$insert into cliente (google_sub, correo, nombres, foto_url) values ('g-111', 'goog@correo.com', 'Gus', 'https://x/y.png')$q$]);
select t.expect_fail('E18 google_sub repetido', 'unique|duplicate',
  array[$q$insert into cliente (google_sub, correo) values ('g-222', 'a1@correo.com')$q$,
        $q$insert into cliente (google_sub, correo) values ('g-222', 'a2@correo.com')$q$]);
select t.expect_ok('E19 el mismo celular puede estar en dos clientes (solo es contacto)', array[
  $q$insert into cliente (correo, telefono) values ('c1@correo.com', '+593991119999')$q$,
  $q$insert into cliente (correo, telefono) values ('c2@correo.com', '+593991119999')$q$]);
select t.assert_eq('E20 ya no existe la tabla de códigos de verificación', (to_regclass('public.codigo_verificacion') is null)::text, 'true');
select t.assert_eq('E21 los empleados del seed tienen correo (para entrar con Google)',
  (select count(*) from empleado where correo is not null)::text, '4');

-- Versión 3: día libre de un barbero y foto de estilo
create temp table f_dia as
  select (current_date + 14 + ((8 - extract(isodow from current_date + 14)::int) % 7))::date as lunes;   -- un lunes futuro
select t.assert_eq('F1 el lunes futuro tiene horarios para Mateo y Diego',
  ((select count(*) from slots_disponibles((select id_empleado from empleado where nombres='Mateo'), (select lunes from f_dia), 30, 30) ) > 0
   and (select count(*) from slots_disponibles((select id_empleado from empleado where nombres='Diego'), (select lunes from f_dia), 30, 30)) > 0)::text, 'true');
insert into dia_libre_barbero (id_empleado, fecha, motivo)
  select id_empleado, (select lunes from f_dia), 'Vacaciones' from empleado where nombres = 'Mateo';
select t.assert_eq('F2 con día libre, Mateo no tiene horarios ese día',
  (select count(*) from slots_disponibles((select id_empleado from empleado where nombres='Mateo'), (select lunes from f_dia), 30, 30, null, true))::text, '0');
select t.assert_eq('F3 el día libre de Mateo no afecta a Diego',
  ((select count(*) from slots_disponibles((select id_empleado from empleado where nombres='Diego'), (select lunes from f_dia), 30, 30)) > 0)::text, 'true');
select t.expect_fail('F4 no se repite el mismo día libre del mismo barbero', 'unique|duplicate', array[
  $q$insert into dia_libre_barbero (id_empleado, fecha) select id_empleado, (select lunes from f_dia) from empleado where nombres = 'Mateo'$q$]);
select t.expect_ok('F5 foto de estilo válida', array[
  $q$update estilo_corte set imagen = '\x89504e47'::bytea, imagen_tipo = 'image/png', imagen_fecha = now() where nombre = 'Degradado alto'$q$]);
select t.expect_fail('F6 tipo de imagen no permitido', 'estilo_imagen_coherente', array[
  $q$update estilo_corte set imagen = '\x00'::bytea, imagen_tipo = 'application/pdf' where nombre = 'Degradado alto'$q$]);
select t.expect_fail('F7 imagen demasiado grande (más de 500 KB)', 'estilo_imagen_coherente', array[
  $q$update estilo_corte set imagen = decode(repeat('00', 500001), 'hex'), imagen_tipo = 'image/jpeg' where nombre = 'Degradado alto'$q$]);
select t.expect_fail('F8 imagen sin tipo', 'estilo_imagen_coherente', array[
  $q$update estilo_corte set imagen = '\x00'::bytea, imagen_tipo = null where nombre = 'Degradado alto'$q$]);
delete from dia_libre_barbero;

-- Versión 3.2: combos y varios servicios por cita
select t.assert_eq('G1 el combo del seed agrupa dos servicios',
  (select count(*) from servicio_combo_item i join servicio s on s.id_servicio = i.id_combo where s.es_combo)::text, '2');
select t.expect_fail('G2 un combo no puede incluirse a sí mismo', 'check|violates', array[
  $q$insert into servicio_combo_item (id_combo, id_servicio) select id_servicio, id_servicio from servicio where es_combo$q$]);
select t.expect_fail('G3 no se repite el mismo servicio dentro de un combo', 'unique|duplicate', array[
  $q$insert into servicio_combo_item (id_combo, id_servicio) select id_combo, id_servicio from servicio_combo_item limit 1$q$]);
select t.expect_fail('G4 el servicio personalizado no puede ser combo', 'servicio_combo_no_personalizado', array[
  $q$update servicio set es_combo = true where es_personalizado$q$]);
select t.assert_eq('G5 toda cita del seed tiene al menos una línea de servicio',
  (select count(*) from cita c where not exists (select 1 from cita_servicio l where l.id_cita = c.id_cita))::text, '0');
select t.assert_eq('G6 duración y precio de cada cita del seed son la suma de sus líneas',
  (select count(*) from cita c where c.duracion_aplicada_minutos <> (select sum(duracion_minutos) from cita_servicio l where l.id_cita = c.id_cita))::text, '0');
select t.expect_fail('G7 no se repite un servicio en la misma cita', 'unique|duplicate', array[
  $q$insert into cita_servicio (id_cita, id_servicio, orden, nombre, duracion_minutos, precio, precio_min, precio_max) select id_cita, id_servicio, orden, nombre, duracion_minutos, precio, precio_min, precio_max from cita_servicio limit 1$q$]);

-- Versión 3.3: precios referenciales (rango)
select t.assert_eq('H1 precio_actual es el promedio del rango (Corte 5–7 => 6.00)',
  (select precio_actual::text from servicio where nombre = 'Corte de cabello'), '6.00');
select t.expect_fail('H2 el precio máximo no puede ser menor que el mínimo', 'servicio_rango_valido',
  array[$q$insert into servicio (id_barberia,nombre,duracion_minutos,precio_min,precio_max) select id_barberia,'Rango malo',20,9,5 from barberia where nombre='BarB'$q$]);
select t.expect_fail('H3 precio_actual no se escribe a mano (lo calcula la base)', 'only be updated to DEFAULT|generated',
  array[$q$update servicio set precio_actual = 99 where nombre = 'Barba'$q$]);
select t.expect_fail('H4 el precio mínimo no puede ser negativo', 'precio_min|check',
  array[$q$insert into servicio (id_barberia,nombre,duracion_minutos,precio_min,precio_max) select id_barberia,'Negativo',20,-1,3 from barberia where nombre='BarB'$q$]);
select t.expect_fail('H5 la línea de una cita no admite máx menor que mín', 'cita_servicio_precio_max_check|check',
  array[$q$update cita_servicio set precio_min = 9, precio_max = 5 where ctid = (select ctid from cita_servicio limit 1)$q$]);
select t.assert_eq('H6 toda línea de cita del seed guarda su rango',
  (select count(*) from cita_servicio where precio_min is null or precio_max is null)::text, '0');

-- =====================================================================
-- Resumen
-- =====================================================================
\echo
\echo ============ RESULTADOS ============
select case when ok then 'PASS' else 'FAIL' end as r, nombre, detalle from t.res order by n;
select count(*) filter (where ok) as pass, count(*) filter (where not ok) as fail, count(*) as total from t.res;
