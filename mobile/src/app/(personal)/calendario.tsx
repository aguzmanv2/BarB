import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import { useCallback, useMemo, useState } from 'react';
import { Pressable, ScrollView, View } from 'react-native';
import { api } from '@/api/cliente';
import type { BarberoAdmin, CitaAfectada } from '@/api/tipos';
import { FranjaDias } from '@/components/Agenda';
import { HojaAfectadas } from '@/components/Afectadas';
import { Hoja } from '@/components/Hoja';
import { SoloJefe } from '@/components/SoloJefe';
import {
  Aviso,
  Boton,
  Campo,
  Cargando,
  Chip,
  ErrorReintentar,
  Etiqueta,
  Pantalla,
  Segmentado,
  Tarjeta,
  Texto,
  Titulo,
} from '@/components/ui';
import { mensajeError, useCarga } from '@/hooks/useCarga';
import { fechaLarga, rangoDias } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

export default function Calendario() {
  return (
    <SoloJefe>
      <Contenido />
    </SoloJefe>
  );
}

type Tipo = 'CERRADO' | 'DESCANSO' | 'ESPECIAL';
type Modo = 'tipo' | 'cerrar' | 'descanso' | 'especial';
type Elemento = {
  clave: string;
  fecha: string;
  tipo: Tipo;
  detalle: string;
  motivo: string | null;
  quitar: () => void;
};
type Pendiente = {
  citas: CitaAfectada[];
  titulo: string;
  mensaje: string;
  textoConfirmar: string;
  ejecutar: (cancelar: boolean) => Promise<{ canceladas: number } | null | void>;
  exito: string;
};

const HORA = /^([01]?\d|2[0-3]):[0-5]\d$/;
const normalizar = (t: string) => (HORA.test(t.trim()) ? t.trim().padStart(5, '0') : null);
const PRESETS = [
  { texto: 'Mañana', ini: '08:00', fin: '13:00' },
  { texto: 'Medio día', ini: '09:00', fin: '14:00' },
  { texto: 'Día completo', ini: '09:00', fin: '18:00' },
];
const CHIP: Record<Tipo, { texto: string; color: 'rojo' | 'ambar' | 'verde' }> = {
  CERRADO: { texto: 'Cerrado', color: 'rojo' },
  DESCANSO: { texto: 'Descanso', color: 'ambar' },
  ESPECIAL: { texto: 'Horario especial', color: 'verde' },
};

function Contenido() {
  const hoy = useCarga(() => api.hoy(), []);
  const cerrados = useCarga(() => api.diasCerrados(), []);
  const especiales = useCarga(() => api.horariosEspeciales(), []);
  const descansos = useCarga(() => api.diasLibresTodos(), []);
  const equipo = useCarga(() => api.equipo(), []);

  const [abierto, setAbierto] = useState(false);
  const [modo, setModo] = useState<Modo>('tipo');
  const [fecha, setFecha] = useState<string | null>(null);
  const [motivo, setMotivo] = useState('');
  const [alcance, setAlcance] = useState<'TODOS' | 'UNO'>('TODOS');
  const [idBarbero, setIdBarbero] = useState<string | null>(null);
  const [ini, setIni] = useState('09:00');
  const [fin, setFin] = useState('13:00');
  const [pendiente, setPendiente] = useState<Pendiente | null>(null);
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const recargarTodo = useCallback(async () => {
    await Promise.all([cerrados.recargar(), especiales.recargar(), descansos.recargar(), hoy.recargar(), equipo.recargar()]);
  }, [cerrados.recargar, especiales.recargar, descansos.recargar, hoy.recargar, equipo.recargar]); // eslint-disable-line react-hooks/exhaustive-deps

  useFocusEffect(
    useCallback(() => {
      void recargarTodo();
    }, [recargarTodo]),
  );

  const barberos: BarberoAdmin[] = useMemo(() => (equipo.datos ?? []).filter((b) => b.activo), [equipo.datos]);
  const dias = useMemo(() => (hoy.datos ? rangoDias(hoy.datos.hoy, 90) : []), [hoy.datos]);

  // Lista
  const elementos: Elemento[] = useMemo(() => {
    const lista: Elemento[] = [];
    for (const d of cerrados.datos ?? []) {
      lista.push({ clave: `c-${d.fecha}`, fecha: d.fecha, tipo: 'CERRADO', detalle: 'Toda la barbería', motivo: d.motivo, quitar: () => void reabrir(d.fecha) });
    }
    for (const d of descansos.datos ?? []) {
      lista.push({ clave: `d-${d.id_empleado}-${d.fecha}`, fecha: d.fecha, tipo: 'DESCANSO', detalle: d.barbero, motivo: d.motivo, quitar: () => void quitarDescanso(d.id_empleado, d.fecha) });
    }
    for (const e of especiales.datos ?? []) {
      lista.push({
        clave: `e-${e.id_horario_especial}`,
        fecha: e.fecha,
        tipo: 'ESPECIAL',
        detalle: `${e.hora_inicio} – ${e.hora_fin} · ${e.barbero ?? 'Toda la barbería'}`,
        motivo: e.motivo,
        quitar: () => void quitarEspecial(e.id_horario_especial),
      });
    }
    return lista.sort((a, b) => a.fecha.localeCompare(b.fecha) || a.tipo.localeCompare(b.tipo));
  }, [cerrados.datos, descansos.datos, especiales.datos]); // eslint-disable-line react-hooks/exhaustive-deps

  // Días que no se pueden elegir según lo que se está agregando.
  const bloqueados = useMemo(() => {
    const cerr = new Set((cerrados.datos ?? []).map((d) => d.fecha));
    if (modo === 'descanso') {
      for (const d of descansos.datos ?? []) if (d.id_empleado === idBarbero) cerr.add(d.fecha);
    }
    if (modo === 'especial') {
      const uno = alcance === 'UNO' ? idBarbero : null;
      for (const e of especiales.datos ?? []) if (e.id_empleado === uno) cerr.add(e.fecha);
      if (uno) for (const d of descansos.datos ?? []) if (d.id_empleado === uno) cerr.add(d.fecha);
    }
    return cerr;
  }, [modo, alcance, idBarbero, cerrados.datos, descansos.datos, especiales.datos]);

  // Acciones
  async function ejecutar(p: Omit<Pendiente, 'citas'>, vista: Promise<CitaAfectada[]>) {
    setTrabajando(true);
    setError(null);
    setAviso(null);
    try {
      const citas = await vista;
      if (citas.length > 0) {
        setPendiente({ ...p, citas });
        return;
      }
      await terminar(p, false);
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  async function terminar(p: Omit<Pendiente, 'citas'>, cancelar: boolean) {
    const r = await p.ejecutar(cancelar);
    const n = r && 'canceladas' in r ? r.canceladas : 0;
    setPendiente(null);
    setAbierto(false);
    setAviso(n ? `${p.exito} Se cancelaron ${n} cita(s) y se avisó a los clientes.` : p.exito);
    await recargarTodo();
  }

  async function confirmar() {
    if (!pendiente) return;
    setTrabajando(true);
    setError(null);
    try {
      await terminar(pendiente, true);
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  async function reabrir(f: string) {
    setTrabajando(true);
    setError(null);
    setAviso(null);
    try {
      await api.abrirDia(f);
      setAviso('Listo, ese día vuelve a tener atención.');
      await recargarTodo();
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  async function quitarDescanso(id: string, f: string) {
    setTrabajando(true);
    setError(null);
    setAviso(null);
    try {
      await api.quitarDiaLibre(id, f);
      setAviso('Listo, ese día vuelve a ser laborable para el barbero.');
      await recargarTodo();
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  function quitarEspecial(id: string) {
    void ejecutar(
      {
        titulo: 'Quitar horario especial',
        mensaje: 'Esas citas quedan fuera del horario normal de ese día.',
        textoConfirmar: 'Quitar y cancelar citas',
        ejecutar: (c) => api.quitarEspecial(id, c),
        exito: 'Listo, ese día vuelve a su horario normal.',
      },
      api.quitarEspecialAfectadas(id),
    );
  }

  function abrirHoja() {
    setModo('tipo');
    setFecha(null);
    setMotivo('');
    setAlcance('TODOS');
    setIdBarbero(null);
    setIni('09:00');
    setFin('13:00');
    setError(null);
    setAviso(null);
    setAbierto(true);
  }

  function elegirModo(m: Modo) {
    setModo(m);
    setFecha(null);
    setError(null);
    if (m === 'descanso' && !idBarbero && barberos.length > 0) setIdBarbero(barberos[0].id_empleado);
  }

  const horasOk = normalizar(ini) !== null && normalizar(fin) !== null && (normalizar(fin) as string) > (normalizar(ini) as string);
  const falta =
    !fecha
      ? 'Elige un día.'
      : (modo === 'descanso' || (modo === 'especial' && alcance === 'UNO')) && !idBarbero
        ? 'Elige un barbero.'
        : modo === 'especial' && !horasOk
          ? 'La salida debe ser después de la entrada (ej. 09:00).'
          : null;

  function guardar() {
    if (!fecha || falta) return;
    const m = motivo.trim() || null;
    if (modo === 'cerrar') {
      void ejecutar(
        {
          titulo: 'Cerrar este día',
          mensaje: 'Los clientes deberán elegir otro día.',
          textoConfirmar: 'Cerrar y cancelar citas',
          ejecutar: (c) => api.cerrarDia(fecha, m, c),
          exito: 'Día cerrado.',
        },
        api.cierreAfectadas(fecha),
      );
    } else if (modo === 'descanso' && idBarbero) {
      void ejecutar(
        {
          titulo: 'Descanso del barbero',
          mensaje: 'Los clientes deberán elegir otro barbero u otro horario.',
          textoConfirmar: 'Dar descanso y cancelar citas',
          ejecutar: (c) => api.agregarDiaLibre(idBarbero, fecha, m, c),
          exito: 'Descanso guardado.',
        },
        api.diaLibreAfectadas(idBarbero, fecha),
      );
    } else if (modo === 'especial') {
      const datos = {
        fecha,
        hora_inicio: normalizar(ini) as string,
        hora_fin: normalizar(fin) as string,
        id_empleado: alcance === 'UNO' ? idBarbero : null,
        motivo: m,
      };
      void ejecutar(
        {
          titulo: 'Horario especial',
          mensaje: 'Esas citas quedan fuera de las nuevas horas.',
          textoConfirmar: 'Guardar y cancelar citas',
          ejecutar: (c) => api.crearEspecial(datos, c),
          exito: 'Horario especial guardado.',
        },
        api.especialAfectadas(datos),
      );
    }
  }

  const titulos: Record<Modo, string> = {
    tipo: 'Agregar al calendario',
    cerrar: 'Cerrar la barbería',
    descanso: 'Descanso de un barbero',
    especial: 'Abrir con horario especial',
  };

  return (
    <Pantalla>
      <View style={{ gap: 4, paddingTop: 12 }}>
        <Etiqueta>Panel del jefe</Etiqueta>
        <Titulo>Calendario</Titulo>
      </View>
      <Texto style={{ color: colores.suave }}>
        Cierres, descansos y días con horario especial.
      </Texto>

      {aviso ? <Aviso tono="verde" texto={aviso} /> : null}
      {error && !abierto && !pendiente ? <Aviso texto={error} /> : null}

      <Boton texto="+ Agregar" onPress={abrirHoja} />

      <View style={{ gap: 10 }}>
        <Etiqueta>Programado</Etiqueta>
        {!cerrados.datos && cerrados.cargando ? (
          <Cargando />
        ) : cerrados.error && !cerrados.datos ? (
          <ErrorReintentar mensaje={cerrados.error} onReintentar={recargarTodo} />
        ) : elementos.length === 0 ? (
          <Texto style={{ color: colores.suave }}>No hay nada programado.</Texto>
        ) : (
          elementos.map((e) => (
            <Tarjeta key={e.clave} style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
              <View style={{ flex: 1, gap: 4 }}>
                <View style={{ flexDirection: 'row' }}>
                  <Chip texto={CHIP[e.tipo].texto} color={CHIP[e.tipo].color} />
                </View>
                <Texto style={{ fontFamily: fuentes.serif, fontSize: 18 }}>{fechaLarga(e.fecha)}</Texto>
                <Texto style={{ color: colores.suave, fontSize: 13 }}>
                  {e.detalle}
                  {e.motivo ? ` · ${e.motivo}` : ''}
                </Texto>
              </View>
              <Boton
                texto={e.tipo === 'CERRADO' ? 'Reabrir' : 'Quitar'}
                variante="secundario"
                onPress={e.quitar}
                deshabilitado={trabajando}
                style={{ minHeight: 40, paddingHorizontal: 14 }}
              />
            </Tarjeta>
          ))
        )}
      </View>

      <Hoja
        visible={abierto && pendiente === null}
        titulo={titulos[modo]}
        onCerrar={() => !trabajando && setAbierto(false)}
        pie={
          modo === 'tipo' ? undefined : (
            <>
              {error ? <Aviso texto={error} /> : null}
              <Boton
                texto={modo === 'cerrar' ? 'Cerrar este día' : modo === 'descanso' ? 'Dar descanso' : 'Guardar horario especial'}
                deshabilitado={!!falta || trabajando}
                cargando={trabajando}
                onPress={guardar}
              />
              {falta && fecha ? <Texto style={{ color: colores.suave, fontSize: 13, textAlign: 'center' }}>{falta}</Texto> : null}
              <Boton texto="Atrás" variante="texto" onPress={() => elegirModo('tipo')} deshabilitado={trabajando} />
            </>
          )
        }
      >
        {modo === 'tipo' ? (
          <>
            <OpcionTipo icono="close-circle-outline" titulo="Cerrar la barbería" texto="Feriado o mantenimiento: nadie atiende ese día." onPress={() => elegirModo('cerrar')} />
            <OpcionTipo icono="moon-outline" titulo="Descanso de un barbero" texto="Vacaciones o día libre de una sola persona." onPress={() => elegirModo('descanso')} />
            <OpcionTipo icono="time-outline" titulo="Abrir con horario especial" texto="Abre un día cerrado o cambia las horas de un día abierto." onPress={() => elegirModo('especial')} />
          </>
        ) : (
          <>
            {modo === 'especial' ? (
              <>
                <Segmentado
                  opciones={[
                    { valor: 'TODOS', texto: 'Toda la barbería' },
                    { valor: 'UNO', texto: 'Un barbero' },
                  ]}
                  valor={alcance}
                  onCambio={(v) => {
                    setAlcance(v);
                    setFecha(null);
                    if (v === 'UNO' && !idBarbero && barberos.length > 0) setIdBarbero(barberos[0].id_empleado);
                  }}
                />
              </>
            ) : null}
            {modo === 'descanso' || (modo === 'especial' && alcance === 'UNO') ? (
              <View style={{ gap: 6 }}>
                <Etiqueta>Barbero</Etiqueta>
                {barberos.map((b) => (
                  <Pressable
                    key={b.id_empleado}
                    onPress={() => {
                      setIdBarbero(b.id_empleado);
                      setFecha(null);
                    }}
                    accessibilityRole="radio"
                    accessibilityState={{ selected: idBarbero === b.id_empleado }}
                    style={[estiloFila, idBarbero === b.id_empleado && { borderColor: colores.tinta, borderWidth: 1.5 }]}
                  >
                    <Texto style={{ flex: 1 }}>
                      {b.nombres} {b.apellidos}
                    </Texto>
                    {idBarbero === b.id_empleado ? <Ionicons name="checkmark-circle" size={20} color={colores.tinta} /> : null}
                  </Pressable>
                ))}
              </View>
            ) : null}

            <View style={{ gap: 8 }}>
              <Etiqueta>Día</Etiqueta>
              {dias.length > 0 ? <FranjaDias dias={dias} valor={fecha ?? ''} onCambio={setFecha} bloqueados={bloqueados} /> : null}
            </View>

            {modo === 'especial' ? (
              <View style={{ gap: 8 }}>
                <Etiqueta>Horas de ese día</Etiqueta>
                <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: 8 }}>
                  {PRESETS.map((p) => (
                    <Pressable
                      key={p.texto}
                      onPress={() => {
                        setIni(p.ini);
                        setFin(p.fin);
                      }}
                      accessibilityRole="button"
                      accessibilityLabel={`${p.texto} ${p.ini} a ${p.fin}`}
                      style={[estiloPildora, ini === p.ini && fin === p.fin && { borderColor: colores.tinta, borderWidth: 1.5 }]}
                    >
                      <Texto style={{ fontSize: 13 }}>{p.texto}</Texto>
                    </Pressable>
                  ))}
                </ScrollView>
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 10 }}>
                  <TextoHora valor={ini} onCambio={setIni} etiqueta="Desde" />
                  <Texto style={{ color: colores.suave }}>a</Texto>
                  <TextoHora valor={fin} onCambio={setFin} etiqueta="Hasta" />
                </View>
                <Texto style={{ color: colores.suave, fontSize: 13 }}>
                  Reemplaza el horario normal solo ese día.
                </Texto>
              </View>
            ) : null}

            <Campo etiqueta="Motivo (opcional)" value={motivo} onChangeText={setMotivo} maxLength={100} placeholder={modo === 'descanso' ? 'Ej. Vacaciones' : modo === 'especial' ? 'Ej. Día del padre' : 'Ej. Feriado'} />
          </>
        )}
      </Hoja>

      <HojaAfectadas
        citas={pendiente?.citas ?? null}
        titulo={pendiente?.titulo ?? ''}
        mensaje={pendiente?.mensaje ?? ''}
        textoConfirmar={pendiente?.textoConfirmar ?? ''}
        trabajando={trabajando}
        error={error}
        onConfirmar={() => void confirmar()}
        onCerrar={() => {
          setPendiente(null);
          setError(null);
        }}
      />
    </Pantalla>
  );
}

const estiloFila = {
  flexDirection: 'row' as const,
  alignItems: 'center' as const,
  gap: 8,
  paddingVertical: 12,
  paddingHorizontal: 14,
  borderRadius: 14,
  borderWidth: 1,
  borderColor: colores.linea,
  backgroundColor: colores.superficie,
};

const estiloPildora = {
  paddingVertical: 8,
  paddingHorizontal: 12,
  borderRadius: 999,
  borderWidth: 1,
  borderColor: colores.linea,
  backgroundColor: colores.superficie,
};

function OpcionTipo({ icono, titulo, texto, onPress }: { icono: keyof typeof Ionicons.glyphMap; titulo: string; texto: string; onPress: () => void }) {
  return (
    <Pressable onPress={onPress} accessibilityRole="button" accessibilityLabel={titulo} style={({ pressed }) => [estiloFila, { gap: 12, paddingVertical: 14 }, pressed && { opacity: 0.85 }]}>
      <Ionicons name={icono} size={24} color={colores.tinta} />
      <View style={{ flex: 1, gap: 2 }}>
        <Texto style={{ fontFamily: fuentes.textoSemi }}>{titulo}</Texto>
        <Texto style={{ color: colores.suave, fontSize: 13 }}>{texto}</Texto>
      </View>
      <Ionicons name="chevron-forward" size={18} color={colores.suave} />
    </Pressable>
  );
}

function TextoHora({ valor, onCambio, etiqueta }: { valor: string; onCambio: (t: string) => void; etiqueta: string }) {
  return (
    <Campo
      value={valor}
      onChangeText={(t) => onCambio(t.replace(/[^\d:]/g, '').slice(0, 5))}
      keyboardType="numbers-and-punctuation"
      maxLength={5}
      accessibilityLabel={etiqueta}
      style={{ width: 96, textAlign: 'center', fontFamily: fuentes.monoMedio, minHeight: 44, paddingVertical: 8 }}
    />
  );
}
