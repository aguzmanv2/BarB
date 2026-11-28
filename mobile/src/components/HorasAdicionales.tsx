import { useMemo, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { api } from '@/api/cliente';
import type { CitaAfectada, HorarioSemana } from '@/api/tipos';
import { diaSemana, fechaLarga, rangoDias } from '@/lib/fechas';
import { colores, fuentes, radios } from '@/theme';
import { FranjaDias } from './Agenda';
import { Aviso, Boton, Etiqueta, Segmentado, Tarjeta, Texto } from './ui';

/** Lo que la hoja de confirmación necesita para pedir permiso antes de tocar citas. */
export type Confirmar = {
  titulo: string;
  mensaje: string;
  sinCitas?: string;
  textoConfirmar: string;
  ejecutar: (cancelar: boolean) => Promise<unknown>;
};

type Posicion = 'FINAL' | 'INICIO';

const OPCIONES_MINUTOS = [30, 60, 90, 120, 150, 180, 240];
const LIMITE_INICIO = 5 * 60; // el servidor no deja empezar antes de las 05:00…
const LIMITE_FIN = 23 * 60; // …ni terminar después de las 23:00
const DIAS_PLURAL = ['domingos', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábados'];

const aMinutos = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));
const aHora = (m: number) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;

export function duracion(minutos: number): string {
  const h = Math.floor(minutos / 60);
  const m = minutos % 60;
  if (h && m) return `${h} h ${m} min`;
  return h ? `${h} h` : `${m} min`;
}

type Props = {
  barbero: { id_empleado: string; nombres: string; activo: boolean };
  hoy: string | null;
  horario: HorarioSemana | null | undefined;
  cerrados: Set<string>;
  trabajando: boolean;
  preparar: (accion: () => Promise<void>) => Promise<void>;
  conConfirmacion: (p: Confirmar, citas: CitaAfectada[]) => Promise<void>;
  onAgregado: (aviso: string) => Promise<void>;
};

export function HorasAdicionales({ barbero, hoy, horario, cerrados, trabajando, preparar, conConfirmacion, onAgregado }: Props) {
  const [fecha, setFecha] = useState<string | null>(null);
  const [minutos, setMinutos] = useState(120);
  const [posicion, setPosicion] = useState<Posicion>('FINAL');

  const dias = useMemo(() => (hoy ? rangoDias(hoy, 60) : []), [hoy]);
  const programadas = horario?.horas_extra ?? [];
  const libres = useMemo(() => new Set((horario?.dias_libres ?? []).map((l) => l.fecha)), [horario]);
  const conExtra = useMemo(() => new Set(programadas.map((p) => p.fecha)), [programadas]);

  const diaElegido = fecha ?? hoy;
  const turno = useMemo(() => {
    if (!diaElegido || !horario) return null;
    const dow = diaSemana(diaElegido) || 7; // la app cuenta el domingo como 0; el servidor, como 7
    return horario.dias.find((d) => d.dia_semana === dow) ?? null;
  }, [diaElegido, horario]);

  function motivoBloqueo(d: string): string | null {
    if (cerrados.has(d)) return 'La barbería está cerrada ese día. Elige otro día.';
    if (libres.has(d)) return `${barbero.nombres} tiene ese día libre. Elige otro día.`;
    if (horario && !horario.dias.some((x) => x.dia_semana === (diaSemana(d) || 7))) {
      return `${barbero.nombres} descansa los ${DIAS_PLURAL[diaSemana(d)]}. Elige otro día.`;
    }
    return null;
  }

  const bloqueados = useMemo(
    () => new Set(dias.filter((d) => motivoBloqueo(d) !== null)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [dias, cerrados, libres, horario, barbero.nombres],
  );

  const bloqueo = diaElegido ? motivoBloqueo(diaElegido) : null;
  const yaTiene = !!diaElegido && conExtra.has(diaElegido);

  const ini = turno ? aMinutos(turno.hora_inicio) : 0;
  const fin = turno ? aMinutos(turno.hora_fin) : 0;
  const nuevoIni = posicion === 'INICIO' ? ini - minutos : ini;
  const nuevoFin = posicion === 'FINAL' ? fin + minutos : fin;
  const limite =
    turno && posicion === 'FINAL' && nuevoFin > LIMITE_FIN
      ? `El turno terminaría después de las ${aHora(LIMITE_FIN)}. Elige menos tiempo.`
      : turno && posicion === 'INICIO' && nuevoIni < LIMITE_INICIO
        ? `El turno empezaría antes de las ${aHora(LIMITE_INICIO)}. Elige menos tiempo.`
        : null;

  const puede = !!diaElegido && !!turno && !bloqueo && !yaTiene && !limite && barbero.activo && !trabajando;

  function agregar() {
    if (!diaElegido) return;
    const d = diaElegido;
    void preparar(async () => {
      await api.agregarHoraExtra(barbero.id_empleado, d, minutos, posicion);
      setFecha(null);
      await onAgregado(`Listo, ${barbero.nombres} atenderá ${duracion(minutos)} más el ${fechaLarga(d).toLowerCase()}.`);
    });
  }

  function quitar(id: string) {
    void preparar(async () => {
      const citas = await api.horaExtraQuitarAfectadas(barbero.id_empleado, id);
      await conConfirmacion(
        {
          titulo: 'Quitar horas adicionales',
          mensaje: 'Quedarían fuera del turno de ese día.',
          textoConfirmar: 'Quitar y cancelar esas citas',
          ejecutar: (c) => api.quitarHoraExtra(barbero.id_empleado, id, c),
        },
        citas,
      );
    });
  }

  return (
    <View style={{ gap: 10 }}>
      <Etiqueta>Horas adicionales</Etiqueta>
      <Tarjeta style={{ gap: 14 }}>
        <Texto style={{ color: colores.suave, fontSize: 13.5, lineHeight: 19 }}>
          Amplía el turno de {barbero.nombres} solo por un día, sin cambiar su horario de la semana.
        </Texto>

        {!hoy ? null : (
          <>
            <View style={{ gap: 8 }}>
              <Texto style={estilos.pregunta}>¿Qué día?</Texto>
              <FranjaDias dias={dias} valor={diaElegido ?? ''} onCambio={setFecha} bloqueados={bloqueados} tocables />
              {diaElegido ? (
                <View style={estilos.diaElegido} accessible accessibilityLabel={`Día elegido: ${fechaLarga(diaElegido)}`}>
                  <Texto style={estilos.diaElegidoEtiqueta}>DÍA ELEGIDO</Texto>
                  <Texto style={estilos.diaElegidoTexto}>{fechaLarga(diaElegido)}</Texto>
                </View>
              ) : null}
            </View>

            {bloqueo ? <Aviso tono="ambar" texto={bloqueo} /> : null}
            {!bloqueo && yaTiene ? (
              <Aviso tono="ambar" texto="Ese día ya tiene horas adicionales. Quítalas en «Programadas» para agregar otras." />
            ) : null}
            {!barbero.activo ? <Aviso tono="ambar" texto={`${barbero.nombres} está desactivado.`} /> : null}

            <View style={[{ gap: 14 }, (bloqueo || yaTiene) && { opacity: 0.45 }]}>
              <View style={{ gap: 8 }}>
                <Texto style={estilos.pregunta}>¿Cuánto tiempo extra?</Texto>
                <ScrollView
                  horizontal
                  showsHorizontalScrollIndicator={false}
                  style={{ marginHorizontal: -12, flexGrow: 0 }}
                  contentContainerStyle={estilos.fichas}
                >
                  {OPCIONES_MINUTOS.map((m) => {
                    const activa = m === minutos;
                    return (
                      <Pressable
                        key={m}
                        onPress={() => setMinutos(m)}
                        accessibilityRole="button"
                        accessibilityLabel={`Sumar ${duracion(m)}`}
                        accessibilityState={{ selected: activa }}
                        style={[estilos.ficha, activa && estilos.fichaActiva]}
                      >
                        <Texto style={[estilos.fichaTexto, activa && { color: '#fff', fontFamily: fuentes.textoSemi }]}>+{duracion(m)}</Texto>
                      </Pressable>
                    );
                  })}
                </ScrollView>
              </View>

              <View style={{ gap: 8 }}>
                <Texto style={estilos.pregunta}>¿Dónde se suman?</Texto>
                <Segmentado<Posicion>
                  opciones={[
                    { valor: 'FINAL', texto: 'Al final del turno' },
                    { valor: 'INICIO', texto: 'Antes de la entrada' },
                  ]}
                  valor={posicion}
                  onCambio={setPosicion}
                />
              </View>

              {turno ? <Vista ini={ini} fin={fin} nuevoIni={nuevoIni} nuevoFin={nuevoFin} minutos={minutos} /> : null}
            </View>

            {limite ? <Aviso tono="ambar" texto={limite} /> : null}

            <Texto style={{ color: colores.suave, fontSize: 13, lineHeight: 18 }}>
              Los clientes podrán reservar esas horas solo ese día. Sus citas actuales no cambian.
            </Texto>

            <Boton
              texto={`Agregar ${duracion(minutos)}`}
              deshabilitado={!puede}
              cargando={trabajando}
              onPress={agregar}
            />
          </>
        )}
      </Tarjeta>

      {programadas.length > 0 ? (
        <View style={{ gap: 10, marginTop: 6 }}>
          <Etiqueta>Programadas</Etiqueta>
          <Tarjeta style={{ gap: 14 }}>
            {programadas.map((p, i) => (
              <View key={p.id_hora_extra}>
                {i > 0 ? <View style={estilos.separador} /> : null}
                <View style={estilos.programada}>
                  <View style={{ flex: 1, gap: 2 }}>
                    <Texto style={{ fontFamily: fuentes.textoMedio }}>{fechaLarga(p.fecha)}</Texto>
                    <Texto style={{ color: colores.suave, fontSize: 13 }}>
                      {p.hora_inicio} – {p.hora_fin} · +{duracion(p.minutos)} {p.posicion === 'FINAL' ? 'al final' : 'antes de la entrada'}
                    </Texto>
                  </View>
                  <Boton
                    texto="Quitar"
                    variante="secundario"
                    deshabilitado={trabajando}
                    onPress={() => quitar(p.id_hora_extra)}
                    style={{ minHeight: 40, paddingHorizontal: 14 }}
                  />
                </View>
              </View>
            ))}
          </Tarjeta>
        </View>
      ) : null}
    </View>
  );
}

/** Dos barras sobre la misma escala: el turno normal y el de ese día con lo agregado en azul. */
function Vista({ ini, fin, nuevoIni, nuevoFin, minutos }: { ini: number; fin: number; nuevoIni: number; nuevoFin: number; minutos: number }) {
  const desde = Math.floor(Math.min(ini, nuevoIni) / 60) * 60;
  const hasta = Math.ceil(Math.max(fin, nuevoFin) / 60) * 60;
  const total = Math.max(hasta - desde, 60);
  const pct = (m: number) => `${((m - desde) / total) * 100}%` as const;
  const ancho = (a: number, b: number) => `${((b - a) / total) * 100}%` as const;

  return (
    <View style={estilos.vista} accessible accessibilityLabel={`Turno normal de ${aHora(ini)} a ${aHora(fin)}. Ese día de ${aHora(Math.min(ini, nuevoIni))} a ${aHora(Math.max(fin, nuevoFin))}`}>
      <View style={{ gap: 4 }}>
        <View style={estilos.vistaTitulo}>
          <Texto style={estilos.vistaEtiqueta}>Turno normal</Texto>
          <Texto style={estilos.vistaHoras}>{aHora(ini)} – {aHora(fin)}</Texto>
        </View>
        <View style={estilos.pista}>
          <View style={[estilos.tramo, { left: pct(ini), width: ancho(ini, fin), backgroundColor: colores.tenue }]} />
        </View>
      </View>
      <View style={{ gap: 4 }}>
        <View style={estilos.vistaTitulo}>
          <Texto style={[estilos.vistaEtiqueta, { color: colores.azul }]}>Ese día +{duracion(minutos)}</Texto>
          <Texto style={estilos.vistaHoras}>{aHora(Math.min(ini, nuevoIni))} – {aHora(Math.max(fin, nuevoFin))}</Texto>
        </View>
        <View style={estilos.pista}>
          <View style={[estilos.tramo, { left: pct(ini), width: ancho(ini, fin), backgroundColor: colores.tinta }]} />
          {nuevoIni < ini ? <View style={[estilos.tramo, { left: pct(nuevoIni), width: ancho(nuevoIni, ini), backgroundColor: colores.azul }]} /> : null}
          {nuevoFin > fin ? <View style={[estilos.tramo, { left: pct(fin), width: ancho(fin, nuevoFin), backgroundColor: colores.azul }]} /> : null}
        </View>
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  pregunta: { fontFamily: fuentes.textoMedio, fontSize: 14 },
  fichas: { gap: 8, paddingHorizontal: 12 },
  diaElegido: {
    backgroundColor: colores.azulSuave,
    borderRadius: radios.m,
    paddingVertical: 10,
    paddingHorizontal: 14,
    gap: 2,
  },
  diaElegidoEtiqueta: { fontFamily: fuentes.mono, fontSize: 11, letterSpacing: 0.8, color: colores.azul },
  diaElegidoTexto: { fontFamily: fuentes.serif, fontSize: 20, lineHeight: 26, color: colores.azul },
  ficha: {
    minHeight: 44,
    paddingHorizontal: 16,
    borderRadius: radios.pill,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  fichaActiva: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  fichaTexto: { fontFamily: fuentes.textoMedio, fontSize: 14 },
  vista: { gap: 12, backgroundColor: colores.placeholder, borderRadius: radios.m, padding: 12 },
  vistaTitulo: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  vistaEtiqueta: { fontSize: 12.5, color: colores.suave, fontFamily: fuentes.textoMedio },
  vistaHoras: { fontFamily: fuentes.monoMedio, fontSize: 12.5 },
  pista: { height: 12, borderRadius: 6, backgroundColor: colores.linea, overflow: 'hidden' },
  tramo: { position: 'absolute', top: 0, bottom: 0 },
  programada: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  separador: { height: 1, backgroundColor: colores.linea, marginBottom: 14 },
});
