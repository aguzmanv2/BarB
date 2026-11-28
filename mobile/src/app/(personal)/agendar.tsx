import { router } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { Text } from '@/components/Text';
import { api } from '@/api/cliente';
import type { AgendarCatalogo, Estilo, ServicioAgendar } from '@/api/tipos';
import { DetalleEstilo } from '@/components/DetalleEstilo';
import { FotoEstilo } from '@/components/Foto';
import { FranjaDias, RejillaHorarios } from '@/components/Agenda';
import { Hoja } from '@/components/Hoja';
import { SoloJefe } from '@/components/SoloJefe';
import { Aviso, Boton, Campo, Cargando, ErrorReintentar, Etiqueta, Pantalla, Tarjeta, Texto, Titulo } from '@/components/ui';
import { mensajeError, useCarga } from '@/hooks/useCarga';
import { duracion, fechaCorta, rangoDias, rangoPrecio } from '@/lib/fechas';
import { alternarServicio, motivoBloqueo } from '@/reserva/ReservaContext';
import { colores, fuentes, radios } from '@/theme';

export default function Agendar() {
  return (
    <SoloJefe>
      <Formulario />
    </SoloJefe>
  );
}

/**
 * El jefe agenda una cita para un cliente de mostrador: solo servicios del catálogo (sin IA ni «personalizado»), tipo de corte opcional.
 * Lo que crece (servicios, horarios) se abre en una ventana.
 */
function Formulario() {
  const { datos: cat, error, cargando, recargar } = useCarga(() => api.agendarCatalogo(), []);
  const [ids, setIds] = useState<string[]>([]);
  const [idEmp, setIdEmp] = useState<string | null>(null);
  const [fecha, setFecha] = useState<string | null>(null);
  const [inicio, setInicio] = useState<string | null>(null);
  const [hora, setHora] = useState<string | null>(null);
  const [nombre, setNombre] = useState('');
  const [celular, setCelular] = useState('');
  const [idEstilo, setIdEstilo] = useState<string | null>(null);
  const [ventana, setVentana] = useState<'servicios' | 'estilo' | 'horario' | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [fallo, setFallo] = useState<string | null>(null);

  const elegidos = useMemo(() => (cat?.servicios ?? []).filter((s) => ids.includes(s.id_servicio)), [cat, ids]);
  const hayCabello = elegidos.some((x) => x.incluye_cabello);
  const estilo = (cat?.estilos ?? []).find((e) => e.id_estilo === idEstilo) ?? null;
  const minutos = elegidos.reduce((t, s) => t + s.duracion_minutos, 0);
  const pmin = elegidos.reduce((t, s) => t + Number(s.precio_min), 0);
  const pmax = elegidos.reduce((t, s) => t + Number(s.precio_max), 0);
  const barbero = cat?.barberos.find((b) => b.id_empleado === idEmp) ?? null;
  const digitos = celular.replace(/\D/g, '');
  const listo = ids.length > 0 && !!idEmp && !!inicio && nombre.trim().length >= 2 && digitos.length >= 9;

  // Cambiar los servicios cambia la duración: la hora elegida ya no vale.
  function cambiarServicios(nuevos: string[]) {
    setIds(nuevos);
    // El tipo de corte solo aplica si algún servicio incluye cabello.
    if (!(cat?.servicios ?? []).some((x) => nuevos.includes(x.id_servicio) && x.incluye_cabello)) setIdEstilo(null);
    setInicio(null);
    setHora(null);
  }

  async function agendar() {
    if (!listo || !idEmp || !inicio) return;
    setEnviando(true);
    setFallo(null);
    try {
      await api.agendarCita({ ids_servicio: ids, id_empleado: idEmp, inicio, cliente: nombre.trim(), telefono: celular.trim(), id_estilo: hayCabello ? idEstilo : null });
      router.replace('/agenda');
    } catch (e) {
      setFallo(mensajeError(e));
    } finally {
      setEnviando(false);
    }
  }

  if (!cat) {
    return (
      <Pantalla>
        <Titulo>Agendar cita</Titulo>
        {error ? <ErrorReintentar mensaje={error} onReintentar={recargar} /> : cargando ? <Cargando /> : null}
      </Pantalla>
    );
  }

  return (
    <Pantalla
      pie={
        <View style={{ gap: 8 }}>
          {fallo ? <Aviso texto={fallo} /> : null}
          <View style={estilos.total}>
            <Etiqueta>Total estimado</Etiqueta>
            <Texto style={{ fontFamily: fuentes.serif, fontSize: 20 }}>{ids.length ? rangoPrecio(pmin, pmax) : '—'}</Texto>
          </View>
          <Boton texto="Agendar cita" onPress={agendar} cargando={enviando} deshabilitado={!listo} />
        </View>
      }
    >
      <View style={{ paddingTop: 12, gap: 4 }}>
        <Pressable onPress={() => router.back()} accessibilityRole="button" hitSlop={8}>
          <Texto style={{ color: colores.azul, fontFamily: fuentes.textoMedio }}>‹ Agenda</Texto>
        </Pressable>
        <Titulo>Agendar cita</Titulo>
        <Texto style={{ color: colores.suave }}>Sin IA. Servicios y tipo de corte del catálogo.</Texto>
      </View>

      <Fila
        etiqueta="Servicios"
        titulo={elegidos.length ? elegidos.map((s) => s.nombre).join(' + ') : 'Elige uno o varios'}
        detalle={elegidos.length ? `${duracion(minutos)} · ${rangoPrecio(pmin, pmax)}` : undefined}
        hecho={elegidos.length > 0}
        onPress={() => setVentana('servicios')}
      />
      {hayCabello ? (
        <Fila
          etiqueta="Tipo de corte (opcional)"
          titulo={estilo ? estilo.nombre : 'Sin preferencia'}
          detalle={estilo ? undefined : 'El cliente lo conversa con el barbero'}
          hecho={!!estilo}
          onPress={() => setVentana('estilo')}
        />
      ) : null}
      <Fila
        etiqueta="Fecha y hora"
        titulo={inicio && barbero && fecha ? `${barbero.nombres} · ${fechaCorta(fecha)} · ${hora}` : 'Elige barbero, día y hora'}
        hecho={!!inicio}
        deshabilitada={ids.length === 0}
        detalle={ids.length === 0 ? 'Primero elige los servicios' : undefined}
        onPress={() => setVentana('horario')}
      />
      <Campo etiqueta="Nombre del cliente" value={nombre} onChangeText={setNombre} placeholder="Nombre y apellido" autoCapitalize="words" maxLength={60} />
      <Campo etiqueta="Celular" value={celular} onChangeText={setCelular} placeholder="0991234567" keyboardType="phone-pad" maxLength={20} />

      <VentanaServicios
        visible={ventana === 'servicios'}
        servicios={cat.servicios}
        categorias={cat.categorias}
        ids={ids}
        onCambio={cambiarServicios}
        onCerrar={() => setVentana(null)}
      />
      <VentanaEstilo
        visible={ventana === 'estilo'}
        estilos={cat.estilos}
        idEstilo={idEstilo}
        onElegir={(id) => {
          setIdEstilo(id);
          setVentana(null);
        }}
        onCerrar={() => setVentana(null)}
      />
      <VentanaHorario
        visible={ventana === 'horario'}
        cat={cat}
        ids={ids}
        minutos={minutos}
        idEmp={idEmp}
        fecha={fecha}
        inicio={inicio}
        onCambio={(c) => {
          if (c.idEmp !== undefined) setIdEmp(c.idEmp);
          if (c.fecha !== undefined) setFecha(c.fecha);
          if (c.inicio !== undefined) setInicio(c.inicio);
          if (c.hora !== undefined) setHora(c.hora);
        }}
        onCerrar={() => setVentana(null)}
      />
    </Pantalla>
  );
}

function Fila({
  etiqueta,
  titulo,
  detalle,
  hecho,
  deshabilitada,
  onPress,
}: {
  etiqueta: string;
  titulo: string;
  detalle?: string;
  hecho: boolean;
  deshabilitada?: boolean;
  onPress: () => void;
}) {
  return (
    <View style={{ gap: 6 }}>
      <Etiqueta>{etiqueta}</Etiqueta>
      <Tarjeta onPress={onPress} deshabilitada={deshabilitada} seleccionada={hecho} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
        <View style={{ flex: 1, gap: 2 }}>
          <Texto style={{ fontFamily: fuentes.serif, fontSize: 16 }} numberOfLines={2}>
            {titulo}
          </Texto>
          {detalle ? <Texto style={{ color: colores.suave, fontSize: 12.5 }}>{detalle}</Texto> : null}
        </View>
        <Text style={{ color: colores.azul, fontSize: 18 }}>›</Text>
      </Tarjeta>
    </View>
  );
}

// Ventana de tipo de corte
function VentanaEstilo({
  visible,
  estilos: catalogo,
  idEstilo,
  onElegir,
  onCerrar,
}: {
  visible: boolean;
  estilos: Estilo[];
  idEstilo: string | null;
  onElegir: (id: string | null) => void;
  onCerrar: () => void;
}) {
  const [ver, setVer] = useState<Estilo | null>(null);
  const lista = catalogo.filter((e) => e.zona === 'CABELLO');
  function elegir(id: string | null) {
    setVer(null);
    onElegir(id);
  }
  return (
    <>
      <Hoja visible={visible && !ver} titulo="Tipo de corte" onCerrar={onCerrar}>
        <Tarjeta seleccionada={idEstilo === null} onPress={() => elegir(null)}>
          <Texto style={{ fontFamily: fuentes.textoMedio }}>Sin preferencia</Texto>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>Lo conversa con el barbero en la silla.</Texto>
        </Tarjeta>
        {lista.map((e) => (
          <Tarjeta key={e.id_estilo} seleccionada={idEstilo === e.id_estilo} onPress={() => setVer(e)}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
              <FotoEstilo ruta={e.imagen_url} tamano={60} retrato />
              <Texto style={{ fontFamily: fuentes.textoMedio, flex: 1 }}>{e.nombre}</Texto>
              <Texto style={{ color: colores.suave, fontSize: 13 }}>Ver ›</Texto>
            </View>
          </Tarjeta>
        ))}
      </Hoja>
      <DetalleEstilo visible={visible && !!ver} onCerrar={() => setVer(null)} nombre={ver?.nombre ?? ''} imagen={ver?.imagen_url}>
        <Boton texto="Elegir este corte" onPress={() => ver && elegir(ver.id_estilo)} />
        <Boton texto="Ver otros" variante="texto" onPress={() => setVer(null)} />
      </DetalleEstilo>
    </>
  );
}

// Ventana de servicios
function VentanaServicios({
  visible,
  servicios,
  categorias,
  ids,
  onCambio,
  onCerrar,
}: {
  visible: boolean;
  servicios: ServicioAgendar[];
  categorias: string[];
  ids: string[];
  onCambio: (ids: string[]) => void;
  onCerrar: () => void;
}) {
  const [q, setQ] = useState('');
  const [cat, setCat] = useState<string | null>(null);
  const lista = servicios.filter(
    (s) => (!cat || s.categoria === cat) && s.nombre.toLowerCase().includes(q.trim().toLowerCase()),
  );
  const bloqueado = (s: ServicioAgendar) => motivoBloqueo(servicios, ids, s);
  function alternar(s: ServicioAgendar) {
    onCambio(alternarServicio(servicios, ids, s.id_servicio));
  }
  return (
    <Hoja
      visible={visible}
      titulo="Servicios"
      onCerrar={onCerrar}
      pie={<Boton texto={ids.length ? `Listo (${ids.length})` : 'Listo'} onPress={onCerrar} />}
    >
      <Campo placeholder="Buscar servicio" value={q} onChangeText={setQ} autoCapitalize="none" />
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
        {[null, ...categorias].map((c) => {
          const on = cat === c;
          return (
            <Pressable key={c ?? 'todos'} onPress={() => setCat(c)} accessibilityRole="button" style={[estilos.pildora, on && estilos.pildoraOn]}>
              <Text style={[estilos.pildoraTexto, on && { color: '#fff' }]}>{c ?? 'Todos'}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
      {lista.length === 0 ? <Texto style={{ color: colores.suave }}>No encontramos servicios con ese nombre.</Texto> : null}
      {lista.map((s) => {
        const on = ids.includes(s.id_servicio);
        const motivo = bloqueado(s);
        return (
          <Tarjeta key={s.id_servicio} rol="checkbox" seleccionada={on} deshabilitada={!!motivo} onPress={() => alternar(s)} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
            <View style={{ flex: 1, gap: 2 }}>
              <Texto style={{ fontFamily: fuentes.serif, fontSize: 17 }}>{s.nombre}</Texto>
              <Texto style={{ color: motivo ? colores.rojo : colores.suave, fontSize: 12.5 }}>
                {motivo ?? `${duracion(s.duracion_minutos)} · ${rangoPrecio(s.precio_min, s.precio_max)}`}
              </Texto>
            </View>
            <View style={[estilos.casilla, on && estilos.casillaOn]}>{on ? <Text style={{ color: '#fff', fontSize: 13 }}>✓</Text> : null}</View>
          </Tarjeta>
        );
      })}
    </Hoja>
  );
}

// Ventana de fecha y hora
function VentanaHorario({
  visible,
  cat,
  ids,
  minutos,
  idEmp,
  fecha,
  inicio,
  onCambio,
  onCerrar,
}: {
  visible: boolean;
  cat: AgendarCatalogo;
  ids: string[];
  minutos: number;
  idEmp: string | null;
  fecha: string | null;
  inicio: string | null;
  onCambio: (c: { idEmp?: string; fecha?: string; inicio?: string | null; hora?: string | null }) => void;
  onCerrar: () => void;
}) {
  const { barberia, barberos } = cat;
  const dias = useMemo(() => rangoDias(barberia.hoy, barberia.dias_reserva_max + 1), [barberia]);
  const cerrados = useMemo(() => new Set(cat.dias_no_laborables), [cat]);
  const barbero = barberos.find((b) => b.id_empleado === idEmp) ?? null;
  const sinAtencion = useMemo(() => new Set([...cat.dias_no_laborables, ...(barbero?.dias_libres ?? [])]), [cat, barbero]);
  const diaCerrado = !!fecha && cerrados.has(fecha);
  const barberoLibre = !!fecha && !!barbero?.dias_libres.includes(fecha);

  // Día por defecto: el primero que no sea feriado/cierre.
  useEffect(() => {
    if (visible && !fecha) {
      const libre = dias.find((d) => !cerrados.has(d));
      if (libre) onCambio({ fecha: libre });
    }
  }, [visible, fecha, dias, cerrados, onCambio]);

  const puede = visible && ids.length > 0 && !!idEmp && !!fecha && !diaCerrado && !barberoLibre;
  const { datos, error, cargando, recargar } = useCarga(
    puede ? () => api.agendarDisponibilidad({ id_empleado: idEmp!, ids_servicio: ids, fecha: fecha! }) : null,
    [ids.join(','), idEmp, fecha, visible],
  );

  return (
    <Hoja
      visible={visible}
      titulo="Fecha y hora"
      onCerrar={onCerrar}
      pie={<Boton texto="Listo" onPress={onCerrar} deshabilitado={!inicio} />}
    >
      <Etiqueta>{minutos ? `Barbero · cita de ${duracion(minutos)}` : 'Barbero'}</Etiqueta>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
        {barberos.map((b) => {
          const sel = idEmp === b.id_empleado;
          return (
            <Pressable
              key={b.id_empleado}
              onPress={() => onCambio({ idEmp: b.id_empleado, inicio: null, hora: null })}
              accessibilityRole="button"
              accessibilityState={{ selected: sel }}
              style={[estilos.pildora, sel && estilos.pildoraOn]}
            >
              <Text style={[estilos.pildoraTexto, sel && { color: '#fff' }]}>{b.nombres}</Text>
            </Pressable>
          );
        })}
      </ScrollView>

      <Etiqueta>Día</Etiqueta>
      {fecha ? <FranjaDias dias={dias} valor={fecha} bloqueados={sinAtencion} tocables onCambio={(d) => onCambio({ fecha: d, inicio: null, hora: null })} /> : null}

      <Etiqueta>Hora</Etiqueta>
      {diaCerrado ? (
        <Aviso tono="ambar" texto="No hay atención ese día. Elige otro día." />
      ) : barberoLibre ? (
        <Aviso tono="ambar" texto={`${barbero?.nombres} no atiende ese día. Elige otro barbero u otro día.`} />
      ) : !idEmp ? (
        <Texto style={{ color: colores.suave }}>Elige un barbero para ver los horarios.</Texto>
      ) : cargando && !datos ? (
        <View style={{ height: 120 }}>
          <Cargando />
        </View>
      ) : error ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : (
        <RejillaHorarios horarios={datos?.horarios ?? []} valor={inicio} onCambio={(h) => onCambio({ inicio: h.inicio, hora: h.hora })} />
      )}
    </Hoja>
  );
}

const estilos = StyleSheet.create({
  total: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  pildora: {
    minHeight: 38,
    paddingHorizontal: 16,
    borderRadius: radios.pill,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pildoraOn: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  pildoraTexto: { fontFamily: fuentes.textoSemi, fontSize: 14, color: colores.tinta },
  casilla: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 1.5,
    borderColor: colores.lineaFuerte,
    alignItems: 'center',
    justifyContent: 'center',
  },
  casillaOn: { backgroundColor: colores.tinta, borderColor: colores.tinta },
});
