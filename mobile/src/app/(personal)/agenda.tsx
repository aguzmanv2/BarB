import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { api } from '@/api/cliente';
import type { CitaPersonal, EstadoCita } from '@/api/tipos';
import { useSesion } from '@/auth/Sesion';
import { FranjaDias } from '@/components/Agenda';
import { AgendaJefe } from '@/components/AgendaJefe';
import { HojaCita } from '@/components/HojaCita';
import { ResumenBarbero } from '@/components/ResumenBarbero';
import { Aviso, Cargando, Chip, ErrorReintentar, Etiqueta, Pantalla, Tarjeta, Texto, Titulo, Vacio } from '@/components/ui';
import { useCarga } from '@/hooks/useCarga';
import { dinero, duracion, fechaLarga, rangoDias, rangoPrecio } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

const ESTADOS: Record<EstadoCita, { texto: string; color: 'ambar' | 'verde' | 'rojo' | 'gris' }> = {
  POR_ATENDER: { texto: 'Por atender', color: 'ambar' },
  ATENDIDO: { texto: 'Atendido', color: 'verde' },
  NO_ASISTIO: { texto: 'No asistió', color: 'rojo' },
  CANCELADA: { texto: 'Cancelada', color: 'gris' },
};

const REFRESCO_MS = 30_000;

export default function Agenda() {
  const { rol } = useSesion();
  if (rol === 'jefe') return <AgendaJefe />;
  return <AgendaBarbero />;
}

function AgendaBarbero() {
  const { empleado } = useSesion();
  const [dia, setDia] = useState<string | undefined>(undefined); // undefined = hoy
  const [hoy, setHoy] = useState<string | null>(null);
  const { datos, error, cargando, recargar } = useCarga(() => api.agenda(dia), [dia]);
  const [elegida, setElegida] = useState<CitaPersonal | null>(null);
  const [verResumen, setVerResumen] = useState(false);

  useEffect(() => {
    if (datos?.es_hoy) setHoy(datos.fecha);
  }, [datos]);

  // Se refresca al volver a la pestaña y cada 30 s (entran citas nuevas durante el día).
  useFocusEffect(
    useCallback(() => {
      void recargar();
      const t = setInterval(() => void recargar(), REFRESCO_MS);
      return () => clearInterval(t);
    }, [recargar]),
  );

  const dias = hoy ? rangoDias(hoy, 8) : [];
  const actual = dia ?? hoy ?? '';
  const sinCambios = new Set<string>();

  return (
    <Pantalla>
      <View style={{ gap: 4, paddingTop: 12 }}>
        <Etiqueta>{datos?.es_hoy ? 'Agenda de hoy' : 'Agenda'}</Etiqueta>
        <Titulo>{datos ? fechaLarga(datos.fecha) : `Hola, ${empleado?.nombres ?? ''}`}</Titulo>
        {hoy ? (
          <Pressable onPress={() => setVerResumen(true)} accessibilityRole="button" hitSlop={8}>
            <Texto style={{ color: colores.azul, fontFamily: fuentes.textoMedio }}>Mi resumen ›</Texto>
          </Pressable>
        ) : null}
      </View>

      {hoy ? (
        <FranjaDias dias={dias} valor={actual} onCambio={(d) => setDia(d === hoy ? undefined : d)} bloqueados={sinCambios} />
      ) : null}

      {!datos && cargando ? (
        <Cargando />
      ) : error && !datos ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : datos ? (
        <>
          {datos.cerrado ? <Aviso tono="ambar" texto={datos.cerrado} /> : null}
          <View style={estilos.resumen}>
            <Dato valor={String(datos.resumen.por_atender)} texto="Por atender" />
            <Dato valor={String(datos.resumen.atendidas)} texto="Atendidas" />
            <Dato valor={dinero(datos.resumen.ingresos)} texto="Cobrado" />
          </View>
          {datos.citas.length === 0 ? (
            <Vacio
              titulo={datos.cerrado ? 'Sin atención' : 'Sin citas'}
              texto={datos.cerrado ? undefined : 'Cuando un cliente reserve contigo, aparecerá aquí.'}
            />
          ) : (
            <View style={{ gap: 12 }}>
              {datos.citas.map((c) => (
                <TarjetaCita key={c.id_cita} cita={c} onPress={() => setElegida(c)} />
              ))}
            </View>
          )}
        </>
      ) : null}

      {hoy ? <ResumenBarbero visible={verResumen} onCerrar={() => setVerResumen(false)} hoy={hoy} /> : null}

      <HojaCita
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

function Dato({ valor, texto }: { valor: string; texto: string }) {
  return (
    <View style={estilos.dato}>
      <Texto style={{ fontFamily: fuentes.serif, fontSize: 22 }}>{valor}</Texto>
      <Texto style={{ color: colores.suave, fontSize: 12 }}>{texto}</Texto>
    </View>
  );
}

function TarjetaCita({ cita, onPress }: { cita: CitaPersonal; onPress: () => void }) {
  const e = ESTADOS[cita.estado];
  const tachada = cita.estado === 'CANCELADA';
  return (
    <Tarjeta onPress={onPress} style={{ gap: 8 }}>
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
      <Texto style={{ color: colores.suave }}>
        {cita.servicio} · {duracion(cita.duracion_minutos)}
        {cita.estilo ? ` · ${cita.estilo}` : ''}
      </Texto>
      {cita.nota ? <Texto style={{ color: colores.suave, fontSize: 13 }}>“{cita.nota}”</Texto> : null}
      <View style={estilos.fila}>
        <Texto style={{ fontFamily: fuentes.textoSemi }}>
          {cita.estado === 'ATENDIDO' ? dinero(cita.precio) : rangoPrecio(cita.precio_min, cita.precio_max, cita.precio_por_confirmar)}
        </Texto>
        {cita.metodo_pago ? <Chip texto="Efectivo" color="gris" /> : null}
      </View>
    </Tarjeta>
  );
}

const estilos = StyleSheet.create({
  fila: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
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
});
