import { usePathname, useRouter } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { View } from 'react-native';
import { api } from '@/api/cliente';
import { useCatalogo } from '@/api/CatalogoContext';
import type { AvisoCita, AvisoExtra } from '@/api/tipos';
import { borrar, guardar, leer } from '@/auth/almacen';
import { duracion, fechaCorta, rangoPrecio } from '@/lib/fechas';
import { useReserva } from '@/reserva/ReservaContext';
import { colores, fuentes } from '@/theme';
import { Hoja } from './Hoja';
import { Boton, Tarjeta, Texto } from './ui';

const CLAVE = 'barb.avisos.vistos.v1';

async function vistos(): Promise<string[]> {
  try {
    const crudo = await leer(CLAVE);
    const lista = crudo ? (JSON.parse(crudo) as unknown) : [];
    return Array.isArray(lista) ? lista.filter((x): x is string => typeof x === 'string') : [];
  } catch {
    await borrar(CLAVE);
    return [];
  }
}

// Las pestañas Reservar y Mis citas muestran el mismo aviso: al cerrarlo en una, se cierra en ambas.
const oyentes = new Set<(id: string) => void>();

/**
 * Avisos de citas que la barbería canceló (p. ej. el barbero no está disponible).
 * Invita al cliente a elegir otro barbero u otro horario. "Entendido" lo oculta en este teléfono.
 */
export function AvisosCliente() {
  const router = useRouter();
  const { catalogo } = useCatalogo();
  const { reiniciar, cambiar } = useReserva();
  const [avisos, setAvisos] = useState<AvisoCita[]>([]);
  // Servicios que el barbero agregó o quitó de sus citas (el servidor recuerda cuáles ya se leyeron).
  const [extras, setExtras] = useState<AvisoExtra[]>([]);
  const [extraCerrado, setExtraCerrado] = useState(false);

  const ruta = usePathname();
  const [cerradoAhora, setCerradoAhora] = useState(false);

  // Si llega un aviso nuevo, la ventana vuelve a abrirse.
  const antes = useRef(0);
  useEffect(() => {
    if (avisos.length > antes.current) setCerradoAhora(false);
    antes.current = avisos.length;
  }, [avisos.length]);
  const antesExtra = useRef(0);
  useEffect(() => {
    if (extras.length > antesExtra.current) setExtraCerrado(false);
    antesExtra.current = extras.length;
  }, [extras.length]);

  // Se revisa al entrar y cada vez que el cliente cambia de pestaña.
  useEffect(() => {
    let vivo = true;
    (async () => {
      try {
        const [todos, ya] = await Promise.all([api.avisosCliente(), vistos()]);
        if (vivo) setAvisos(todos.filter((a) => !ya.includes(a.id_cita)));
      } catch {
        // un aviso que no carga no debe estorbar la pantalla
      }
    })();
    (async () => {
      try {
        const nuevos = await api.avisosExtra();
        if (vivo) setExtras(nuevos);
      } catch {
        // sin el aviso, la cita se ve igual de correcta en Mis citas
      }
    })();
    return () => {
      vivo = false;
    };
  }, [ruta]);

  useEffect(() => {
    const alOcultar = (id: string) => setAvisos((prev) => prev.filter((a) => a.id_cita !== id));
    oyentes.add(alOcultar);
    return () => {
      oyentes.delete(alOcultar);
    };
  }, []);

  async function entendido(id: string) {
    oyentes.forEach((f) => f(id));
    const ya = await vistos();
    await guardar(CLAVE, JSON.stringify([id, ...ya].slice(0, 50)));
  }

  /** Vuelve a armar la reserva con lo mismo; el cliente solo elige un nuevo horario (y barbero si ya no está). */
  function reagendar(a: AvisoCita) {
    const barberoOk = a.barbero_disponible && catalogo.barberos.some((b) => b.id_empleado === a.id_empleado);
    // Solo se vuelven a elegir los servicios que siguen activos en el catálogo.
    const ids = a.ids_servicio.filter((i) => catalogo.servicios.some((s) => s.id_servicio === i));
    const conCabello = ids.some((i) => {
      const s = catalogo.servicios.find((x) => x.id_servicio === i);
      return !!s && !s.personalizado && s.incluye_cabello;
    });
    reiniciar();
    cambiar({
      idsServicio: ids,
      idEstilo: conCabello && catalogo.estilos.some((e) => e.id_estilo === a.id_estilo) ? a.id_estilo : null,
      idEmpleado: barberoOk ? a.id_empleado : null,
      paraOtro: !!a.para,
      alias: a.para ?? '',
      nota: a.nota ?? '',
    });
    void entendido(a.id_cita);
    router.navigate('/inicio');
  }

  async function extrasEntendidos() {
    const lista = extras;
    setExtras([]);
    await Promise.all(lista.map((a) => api.leerAvisoExtra(a.id_aviso).catch(() => undefined)));
  }

  const hayCancelacion = avisos.length > 0 && !cerradoAhora;
  const todosAgregados = extras.every((a) => a.tipo === 'EXTRA_AGREGADO');
  const todosQuitados = extras.every((a) => a.tipo === 'EXTRA_QUITADO');
  const tituloExtras = todosAgregados
    ? extras.length === 1
      ? 'Tu barbero agregó un servicio'
      : 'Tu barbero agregó servicios'
    : todosQuitados
      ? extras.length === 1
        ? 'Tu barbero quitó un servicio'
        : 'Tu barbero quitó servicios'
      : 'Cambios en tu cita';
  // Un bloque por cita: sus cambios y cómo queda (hora de fin y rango).
  const porCita = [...new Map(extras.map((a) => [a.id_cita, a])).values()].map((primero) => ({
    primero,
    lineas: extras.filter((a) => a.id_cita === primero.id_cita),
  }));

  return (
    <>
    <Hoja
      visible={extras.length > 0 && !extraCerrado && !hayCancelacion}
      titulo={tituloExtras}
      onCerrar={() => setExtraCerrado(true)}
    >
      {porCita.map(({ primero, lineas }) => (
        <Tarjeta key={primero.id_cita} style={{ gap: 10 }}>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>
            Tu cita del {fechaCorta(primero.fecha_local)} · {primero.hora_inicio} con {primero.barbero}
          </Texto>
          {lineas.map((a) => (
            <View key={a.id_aviso} style={{ gap: 2 }}>
              <Texto style={{ fontFamily: fuentes.serif, fontSize: 17 }}>
                {a.tipo === 'EXTRA_AGREGADO' ? '+ ' : 'Quitado: '}
                {a.servicio}
              </Texto>
              <Texto style={{ color: colores.suave, fontSize: 13 }}>
                {a.duracion_minutos > 0 ? `${duracion(a.duracion_minutos)} · ` : ''}
                {rangoPrecio(a.precio_min, a.precio_max)}
              </Texto>
            </View>
          ))}
          <Texto style={{ lineHeight: 22 }}>
            Tu cita ahora termina a las <Texto style={{ fontFamily: fuentes.textoSemi }}>{primero.hora_fin}</Texto>.{'\n'}
            Precio referencial total:{' '}
            <Texto style={{ fontFamily: fuentes.textoSemi }}>{rangoPrecio(primero.precio_cita_min, primero.precio_cita_max)}</Texto>.
          </Texto>
        </Tarjeta>
      ))}
      <Texto style={{ color: colores.suave, fontSize: 13 }}>
        Pagas en efectivo. El barbero confirma el valor final dentro de ese rango.
      </Texto>
      <Boton texto="Entendido" onPress={() => void extrasEntendidos()} />
    </Hoja>
    <Hoja
      visible={hayCancelacion}
      titulo={avisos.length === 1 ? 'Tu cita fue cancelada' : 'Tus citas fueron canceladas'}
      onCerrar={() => setCerradoAhora(true)}
    >
      {avisos.map((a) => (
        <Tarjeta key={a.id_cita} style={{ gap: 10, backgroundColor: colores.ambarSuave, borderColor: colores.ambar }}>
          <Texto style={{ fontFamily: fuentes.textoSemi }}>
            {a.servicio} con {a.barbero}
          </Texto>
          <Texto>
            {fechaCorta(a.fecha_local)} · {a.hora_inicio}
          </Texto>
          <Texto style={{ color: colores.suave }}>{a.mensaje}</Texto>
          <View style={{ flexDirection: 'row', gap: 8 }}>
            <Boton
              texto="Reagendar"
              onPress={() => {
                setCerradoAhora(true);
                reagendar(a);
              }}
              style={{ flex: 1, minHeight: 44 }}
            />
            <Boton texto="Entendido" variante="secundario" onPress={() => void entendido(a.id_cita)} style={{ minHeight: 44 }} />
          </View>
        </Tarjeta>
      ))}
    </Hoja>
    </>
  );
}
