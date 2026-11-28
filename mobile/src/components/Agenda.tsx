import { Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { Text } from '@/components/Text';
import type { Horario } from '@/api/tipos';
import { diaCorto, numeroDia } from '@/lib/fechas';
import { colores, fuentes, radios } from '@/theme';
import { Texto } from './ui';

/** Franja horizontal de días (hoy → hoy + N). Los días no laborables se ven tachados y no se pueden tocar. */
export function FranjaDias({
  dias,
  valor,
  onCambio,
  bloqueados,
  tocables = false,
}: {
  dias: string[];
  valor: string;
  onCambio: (d: string) => void;
  bloqueados: Set<string>;
  /** Si es true, los días bloqueados se ven atenuados pero se pueden tocar (para explicar por qué no hay atención). */
  tocables?: boolean;
}) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
      {dias.map((d) => {
        const activo = d === valor;
        const cerrado = bloqueados.has(d);
        return (
          <Pressable
            key={d}
            disabled={cerrado && !tocables}
            onPress={() => onCambio(d)}
            accessibilityRole="button"
            accessibilityLabel={`${diaCorto(d)} ${numeroDia(d)}${cerrado ? ', sin atención' : ''}`}
            accessibilityState={{ selected: activo, disabled: cerrado && !tocables }}
            style={[estilos.dia, activo && estilos.diaActivo, cerrado && { opacity: 0.4 }]}
          >
            <Text style={[estilos.diaSemana, activo && { color: '#fff' }]}>{diaCorto(d).toUpperCase()}</Text>
            <Text
              style={[
                estilos.diaNumero,
                activo && { color: '#fff' },
                cerrado && { textDecorationLine: 'line-through' },
              ]}
            >
              {numeroDia(d)}
            </Text>
          </Pressable>
        );
      })}
    </ScrollView>
  );
}

/** Rejilla de horas; las ocupadas se muestran tachadas. */
export function RejillaHorarios({
  horarios,
  valor,
  onCambio,
}: {
  horarios: Horario[];
  valor: string | null;
  onCambio: (h: Horario) => void;
}) {
  if (!horarios.some((h) => h.disponible)) {
    return (
      <Texto style={{ color: colores.suave }}>
        No hay horarios libres ese día. Prueba con otro día u otro barbero.
      </Texto>
    );
  }
  return (
    <View style={estilos.rejilla}>
      {horarios.map((h) => {
        const activo = h.inicio === valor;
        return (
          <Pressable
            key={h.inicio}
            disabled={!h.disponible}
            onPress={() => onCambio(h)}
            accessibilityRole="button"
            accessibilityLabel={`${h.hora}${h.disponible ? '' : ', ocupado'}`}
            accessibilityState={{ selected: activo, disabled: !h.disponible }}
            style={[estilos.hora, activo && estilos.horaActiva, !h.disponible && estilos.horaOcupada]}
          >
            <Text
              style={[
                estilos.horaTexto,
                activo && { color: '#fff' },
                !h.disponible && { color: colores.tenue, textDecorationLine: 'line-through' },
              ]}
            >
              {h.hora}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const estilos = StyleSheet.create({
  dia: {
    width: 48,
    minHeight: 58,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
  },
  diaActivo: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  diaSemana: { fontFamily: fuentes.mono, fontSize: 10, letterSpacing: 0.6, color: colores.suave },
  diaNumero: { fontFamily: fuentes.serif, fontSize: 19, color: colores.tinta },
  rejilla: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  hora: {
    width: '23%',
    flexGrow: 1,
    minHeight: 38,
    borderRadius: radios.s,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  horaActiva: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  horaOcupada: { backgroundColor: colores.placeholder, borderColor: colores.linea },
  horaTexto: { fontFamily: fuentes.monoMedio, fontSize: 13, color: colores.tinta },
});
