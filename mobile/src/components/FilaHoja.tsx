import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, View } from 'react-native';
import { Text } from '@/components/Text';
import { colores, fuentes, radios } from '@/theme';

/**
 * Fila compacta que abre una Hoja con una lista larga («Servicios», «Combos»): ocupa siempre el mismo espacio y muestra
 * cuántos elementos hay, cuántos están elegidos y, opcionalmente, un resumen.
 */
export function FilaHoja({
  titulo,
  cantidad,
  elegidos = 0,
  insignia,
  resumen,
  vacio,
  onPress,
}: {
  titulo: string;
  cantidad: number;
  elegidos?: number;
  /** Texto que reemplaza a «N elegidos» (p. ej. «Ya elegido»). */
  insignia?: string;
  resumen?: string;
  vacio?: string;
  onPress: () => void;
}) {
  const sinElementos = cantidad === 0;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={`${titulo}, ${cantidad}`}
      style={({ pressed }) => [st.fila, pressed && { opacity: 0.85 }]}
    >
      <View style={{ flex: 1, gap: 2 }}>
        <View style={st.titulos}>
          <Text style={st.titulo}>{titulo}</Text>
          <View style={st.cuenta}>
            <Text style={st.cuentaTexto}>{cantidad}</Text>
          </View>
          {elegidos > 0 ? (
            <View style={st.elegidos}>
              <Text style={st.elegidosTexto}>{insignia ?? (elegidos === 1 ? '1 elegido' : `${elegidos} elegidos`)}</Text>
            </View>
          ) : null}
        </View>
        <Text style={st.resumen} numberOfLines={1}>
          {sinElementos ? (vacio ?? 'Aún no hay elementos.') : (resumen ?? 'Toca para ver la lista')}
        </Text>
      </View>
      <Ionicons name="chevron-forward" size={18} color={colores.suave} />
    </Pressable>
  );
}

const st = StyleSheet.create({
  fila: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    minHeight: 56,
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
  },
  titulos: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  titulo: { fontFamily: fuentes.textoSemi, fontSize: 15, color: colores.tinta },
  cuenta: { minWidth: 22, height: 22, borderRadius: 11, paddingHorizontal: 6, alignItems: 'center', justifyContent: 'center', backgroundColor: colores.placeholder },
  cuentaTexto: { fontFamily: fuentes.textoSemi, fontSize: 12, color: colores.suave },
  elegidos: { paddingHorizontal: 8, height: 22, borderRadius: 11, justifyContent: 'center', backgroundColor: colores.azulSuave },
  elegidosTexto: { fontFamily: fuentes.textoSemi, fontSize: 11, color: colores.azul },
  resumen: { fontFamily: fuentes.texto, fontSize: 13, color: colores.suave },
});
