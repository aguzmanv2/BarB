import { Ionicons } from '@expo/vector-icons';
import { Image, StyleSheet, View, useWindowDimensions } from 'react-native';
import { Text } from '@/components/Text';
import Svg, { Defs, LinearGradient, Rect, Stop } from 'react-native-svg';
import { colores, fuentes } from '@/theme';
import { imagenAntes, imagenDespues } from './imagenesAntesDespues';

/**
 * Retrato partido de la bienvenida: a la izquierda el corte actual ("Antes") y a la derecha el sugerido por la IA
 * ("Después"). Se difumina hacia el azul de la marca por abajo para fundirse con el resto de la pantalla.
 * Las fotos están en `imagenesAntesDespues.ts`.
 */
export function RetratoAntesDespues({ alto }: { alto: number }) {
  const { width } = useWindowDimensions();

  return (
    <View style={[estilos.caja, { height: alto }]} accessible accessibilityLabel="Retrato dividido: el corte actual a la izquierda y un corte nuevo sugerido por la IA a la derecha">
      <View style={{ flexDirection: 'row' }}>
        <View style={{ width: width / 2, height: alto, overflow: 'hidden' }}>
          <Image source={imagenAntes} style={{ width, height: alto }} resizeMode="cover" />
        </View>
        <View style={{ width: width / 2, height: alto, overflow: 'hidden' }}>
          <Image source={imagenDespues} style={{ width, height: alto, marginLeft: -width / 2 }} resizeMode="cover" />
        </View>
      </View>

      <View pointerEvents="none" style={estilos.divisor} />
      <View pointerEvents="none" style={[estilos.manija, { top: alto * 0.58 - 19 }]}>
        <Ionicons name="swap-horizontal" size={22} color={colores.azul} />
      </View>

      <View pointerEvents="none" style={StyleSheet.absoluteFill}>
        <Svg width="100%" height="100%" preserveAspectRatio="none">
          <Defs>
            <LinearGradient id="velo" x1="0" y1="0" x2="0" y2="1">
              <Stop offset="0.6" stopColor={colores.azul} stopOpacity="0" />
              <Stop offset="1" stopColor={colores.azul} stopOpacity="1" />
            </LinearGradient>
          </Defs>
          <Rect x="0" y="0" width="100%" height="100%" fill="url(#velo)" />
        </Svg>
      </View>

      <View pointerEvents="none" style={estilos.etiquetas}>
        <View style={[estilos.pildora, { backgroundColor: '#FFFFFF' }]}>
          <Text style={[estilos.pildoraTexto, { color: colores.tinta }]}>Antes</Text>
        </View>
        <View style={[estilos.pildora, { backgroundColor: colores.rojo }]}>
          <Text style={[estilos.pildoraTexto, { color: '#FFFFFF' }]}>Después</Text>
        </View>
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  caja: { width: '100%', overflow: 'hidden', backgroundColor: '#DCE3FA' },
  divisor: { position: 'absolute', left: '50%', marginLeft: -1.5, top: 0, bottom: 0, width: 3, backgroundColor: '#FFFFFF' },
  manija: {
    position: 'absolute',
    left: '50%',
    marginLeft: -19,
    width: 38,
    height: 38,
    borderRadius: 19,
    backgroundColor: '#FFFFFF',
    alignItems: 'center',
    justifyContent: 'center',
  },
  etiquetas: {
    position: 'absolute',
    left: 24,
    right: 24,
    bottom: 24,
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  pildora: { height: 30, paddingHorizontal: 14, borderRadius: 999, justifyContent: 'center' },
  pildoraTexto: { fontFamily: fuentes.textoSemi, fontSize: 13 },
});
