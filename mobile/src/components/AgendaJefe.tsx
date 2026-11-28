import { Ionicons } from '@expo/vector-icons';
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { Text } from '@/components/Text';
import { api } from '@/api/cliente';
import type { AgendaJefe as AgendaDatos, CitaPersonal, EstadoCita } from '@/api/tipos';
import { FranjaDias } from '@/components/Agenda';
import { HojaCita } from '@/components/HojaCita';
import { Hoja } from '@/components/Hoja';
import { Aviso, Boton, Campo, Cargando, Chip, ErrorReintentar, Etiqueta, Pantalla, Segmentado, Tarjeta, Texto, Titulo, Vacio } from '@/components/ui';
import { useCarga } from '@/hooks/useCarga';
import { fechaLarga, rangoDias, sumarDias } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

const ESTADOS: Record<EstadoCita, { texto: string; color: 'ambar' | 'verde' | 'rojo' | 'gris' }> = {
  POR_ATENDER: { texto: 'Por atender', color: 'ambar' },
  ATENDIDO: { texto: 'Atendido', color: 'verde' },
  NO_ASISTIO: { texto: 'No asistió', color: 'rojo' },
  CANCELADA: { texto: 'Cancelada', color: 'gris' },
};
const REFRESCO_MS = 30_000;
const MUCHOS = 6; // desde aquí el selector de barbero muestra un buscador

type Vista = 'hora' | 'barbero';

/** Agenda del jefe: las citas de un día de todos los barberos (o de uno), con el detalle igual al del barbero. */
export function AgendaJefe() {
  const [dia, setDia] = useState<string | undefined>(undefined); // undefined = hoy
  const [hoy, setHoy] = useState<string | null>(null);
  const [idEmp, setIdEmp] = useState<string | null>(null); // null = todos
  const [vista, setVista] = useState<Vista>('hora');
  const [elegirBarbero, setElegirBarbero] = useState(false);
  const [elegida, setElegida] = useState<CitaPersonal | null>(null);
  const { datos, error, cargando, recargar } = useCarga(() => api.agendaJefe(dia), [dia]);

  useEffect(() => {
    if (datos?.es_hoy) setHoy(datos.fecha);
  }, [datos]);

  useFocusEffect(
    useCallback(() => {
      void recargar();
      const t = setInterval(() => void recargar(), REFRESCO_MS);
      return () => clearInterval(t);
    }, [recargar]),
  );

  const dias = hoy ? rangoDias(sumarDias(hoy, -3), 12) : [];
  const actual = dia ?? hoy ?? '';
  const sinCambios = useMemo(() => new Set<string>(), []);
  const barbero = datos?.barberos.find((b) => b.id_empleado === idEmp) ?? null;
  // Si el barbero elegido ya no aparece (otro día), se vuelve a "Todos".
  useEffect(() => {
    if (datos && idEmp && !datos.barberos.some((b) => b.id_empleado === idEmp)) setIdEmp(null);
  }, [datos, idEmp]);

  const citas = (datos?.citas ?? []).filter((c) => !idEmp || c.id_empleado === idEmp);
  const resumen = useMemo(() => {
    const n = (e: EstadoCita) => citas.filter((c) => c.estado === e).length;
    return { porAtender: n('POR_ATENDER'), atendidas: n('ATENDIDO') };
  }, [citas]);

  return (
    <Pantalla
      pie={<Boton texto="+ Agendar cita" onPress={() => router.push('/agendar')} />}
    >
      <View style={{ gap: 4, paddingTop: 12 }}>
        <Etiqueta>{datos?.es_hoy ? 'Agenda de hoy' : 'Agenda'}</Etiqueta>
        <Titulo>{datos ? fechaLarga(datos.fecha) : 'Agenda'}</Titulo>
      </View>

      <Pressable onPress={() => setElegirBarbero(true)} accessibilityRole="button" style={estilos.selector}>
        <Ionicons name="person-outline" size={16} color={colores.tinta} />
        <Text style={estilos.selectorTexto} numberOfLines={1}>
          {barbero ? barbero.nombres : `Todos (${datos?.barberos.length ?? '…'})`}
        </Text>
        <Text style={estilos.selectorAccion}>Elegir ›</Text>
      </Pressable>

      {hoy ? <FranjaDias dias={dias} valor={actual} onCambio={(d) => setDia(d === hoy ? undefined : d)} bloqueados={sinCambios} /> : null}

      {!datos && cargando ? (
        <Cargando />
      ) : error && !datos ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : datos ? (
        <>
          {datos.cerrado ? <Aviso tono="ambar" texto={datos.cerrado} /> : null}
          <View style={estilos.resumen}>
            <Dato valor={String(resumen.porAtender)} texto="Por atender" />
            <Dato valor={String(resumen.atendidas)} texto="Atendidas" />
          </View>
          {!idEmp ? (
            <Segmentado
              valor={vista}
              onCambio={setVista}
              opciones={[
                { valor: 'hora', texto: 'Por hora' },
                { valor: 'barbero', texto: 'Por barbero' },
              ]}
            />
          ) : null}
          {citas.length === 0 ? (
            <Vacio titulo={datos.cerrado ? 'Sin atención' : 'Sin citas'} texto={datos.cerrado ? undefined : 'No hay citas este día.'} />
          ) : !idEmp && vista === 'barbero' ? (
            <PorBarbero datos={datos} citas={citas} onAbrir={setElegida} />
          ) : (
            <View style={{ gap: 12 }}>
              {citas.map((c) => (
                <TarjetaCita key={c.id_cita} cita={c} mostrarBarbero={!idEmp} onPress={() => setElegida(c)} />
              ))}
            </View>
          )}
        </>
      ) : null}

      <SelectorBarbero
        visible={elegirBarbero}
        datos={datos}
        valor={idEmp}
        onCerrar={() => setElegirBarbero(false)}
        onElegir={(id) => {
          setIdEmp(id);
          setElegirBarbero(false);
        }}
      />
      <HojaCita
        esJefe
        cita={elegida}
        onCerrar={() => setElegida(null)}
        onCambio={async () => {
          setElegida(null);
          await recargar();
        }}
        onActualizada={(c) => {
          setElegida(c);
          void recargar();
        }}
      />
    </Pantalla>
  );
}

function PorBarbero({ datos, citas, onAbrir }: { datos: AgendaDatos; citas: CitaPersonal[]; onAbrir: (c: CitaPersonal) => void }) {
  const [verTodos, setVerTodos] = useState(false);
  const grupos = datos.barberos
    .map((b) => ({ b, lista: citas.filter((c) => c.id_empleado === b.id_empleado) }))
    .filter((g) => g.lista.length > 0);
  const mostrados = verTodos ? grupos : grupos.slice(0, 3);
  return (
    <View style={{ gap: 14 }}>
      {mostrados.map(({ b, lista }) => (
        <View key={b.id_empleado} style={{ gap: 8 }}>
          <View style={estilos.cabeceraGrupo}>
            <Texto style={{ fontFamily: fuentes.serif, fontSize: 18 }}>{b.nombres}</Texto>
            <Texto style={{ color: colores.suave, fontSize: 13 }}>
              {b.citas} cita{b.citas === 1 ? '' : 's'}
            </Texto>
          </View>
          {lista.map((c) => (
            <TarjetaCita key={c.id_cita} cita={c} mostrarBarbero={false} onPress={() => onAbrir(c)} />
          ))}
        </View>
      ))}
      {grupos.length > 3 ? (
        <Boton
          texto={verTodos ? 'Ver menos' : `Ver los otros ${grupos.length - 3} barberos ›`}
          variante="texto"
          onPress={() => setVerTodos((v) => !v)}
        />
      ) : null}
    </View>
  );
}

function SelectorBarbero({
  visible,
  datos,
  valor,
  onCerrar,
  onElegir,
}: {
  visible: boolean;
  datos: AgendaDatos | null;
  valor: string | null;
  onCerrar: () => void;
  onElegir: (id: string | null) => void;
}) {
  const [q, setQ] = useState('');
  const barberos = datos?.barberos ?? [];
  const lista = barberos.filter((b) => b.nombres.toLowerCase().includes(q.trim().toLowerCase()));
  const total = barberos.reduce((t, b) => t + b.citas, 0);
  return (
    <Hoja visible={visible} titulo="Barbero" onCerrar={onCerrar}>
      {barberos.length >= MUCHOS ? <Campo placeholder="Buscar barbero" value={q} onChangeText={setQ} autoCapitalize="none" /> : null}
      <Tarjeta seleccionada={valor === null} onPress={() => onElegir(null)}>
        <Texto style={{ fontFamily: fuentes.serif, fontSize: 17 }}>Todos</Texto>
        <Texto style={{ color: colores.suave, fontSize: 13 }}>
          {barberos.length} barberos · {total} citas
        </Texto>
      </Tarjeta>
      {lista.map((b) => (
        <Tarjeta key={b.id_empleado} seleccionada={valor === b.id_empleado} onPress={() => onElegir(b.id_empleado)}>
          <Texto style={{ fontFamily: fuentes.serif, fontSize: 17 }}>{b.nombres}</Texto>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>
            {b.citas} cita{b.citas === 1 ? '' : 's'}
          </Texto>
        </Tarjeta>
      ))}
    </Hoja>
  );
}

function Dato({ valor, texto }: { valor: string; texto: string }) {
  return (
    <View style={estilos.dato}>
      <Texto style={{ fontFamily: fuentes.serif, fontSize: 22 }}>{valor}</Texto>
      <Texto style={{ color: colores.suave, fontSize: 12 }}>{texto}</Texto>
    </View>
  );
}

function TarjetaCita({ cita, mostrarBarbero, onPress }: { cita: CitaPersonal; mostrarBarbero: boolean; onPress: () => void }) {
  const e = ESTADOS[cita.estado];
  const tachada = cita.estado === 'CANCELADA';
  return (
    <Tarjeta onPress={onPress} style={{ gap: 6 }}>
      <View style={estilos.fila}>
        <Etiqueta>
          {cita.hora_inicio} – {cita.hora_fin}
        </Etiqueta>
        <Chip texto={e.texto} color={e.color} />
      </View>
      <Texto style={[estilos.cliente, tachada && { textDecorationLine: 'line-through', color: colores.suave }]}>
        {cita.cliente}
        {cita.es_para_otro ? ' (para otra persona)' : ''}
      </Texto>
      <View style={estilos.fila}>
        <Texto style={{ color: colores.suave, flex: 1 }} numberOfLines={1}>
          {cita.servicio}
        </Texto>
        {mostrarBarbero ? <Texto style={{ color: colores.azul, fontFamily: fuentes.textoSemi }}>{cita.barbero}</Texto> : null}
      </View>
    </Tarjeta>
  );
}

const estilos = StyleSheet.create({
  fila: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  cabeceraGrupo: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline' },
  cliente: { fontFamily: fuentes.serif, fontSize: 20, lineHeight: 26 },
  resumen: { flexDirection: 'row', gap: 10 },
  dato: {
    flex: 1,
    gap: 2,
    padding: 12,
    borderRadius: 12,
    backgroundColor: colores.superficie,
    borderWidth: 1,
    borderColor: colores.linea,
  },
  selector: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    minHeight: 48,
    paddingHorizontal: 14,
    borderRadius: 12,
    borderWidth: 1.5,
    borderColor: colores.tinta,
    backgroundColor: colores.superficie,
  },
  selectorTexto: { flex: 1, fontFamily: fuentes.textoMedio, fontSize: 15, color: colores.tinta },
  selectorAccion: { fontFamily: fuentes.textoMedio, fontSize: 14, color: colores.azul },
});
