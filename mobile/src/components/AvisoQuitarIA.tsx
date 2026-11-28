import { Ionicons } from '@expo/vector-icons';
import { Modal, Pressable, ScrollView, StyleSheet, View, useWindowDimensions } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Text } from '@/components/Text';
import { FotoEstilo } from '@/components/Foto';
import { Boton, Chip, Etiqueta } from '@/components/ui';
import { colores, fuentes, radios } from '@/theme';

/**
 * Aviso centrado al abrir «Tipo de corte» con una recomendación IA elegida: elegir un corte del catálogo (o «Sin preferencia»)
 * quita la imagen IA de la cita, y esto lo avisa antes. El botón principal («Mantener») es la opción segura.
 */
export function AvisoQuitarIA({
  visible,
  nombre,
  imagen,
  onMantener,
  onContinuar,
}: {
  visible: boolean;
  nombre: string;
  imagen: string | null | undefined;
  onMantener: () => void;
  onContinuar: () => void;
}) {
  return (
    <AvisoImagen
      visible={visible}
      titulo="Se quitará tu corte con IA"
      texto="Si eliges un corte del catálogo, se quita la imagen de IA de tu cita."
      etiqueta="Recomendación IA elegida"
      nombre={nombre}
      imagen={imagen}
      textoMantener="Mantener mi corte con IA"
      textoContinuar="Elegir otro tipo de corte"
      onMantener={onMantener}
      onContinuar={onContinuar}
    />
  );
}

/**
 * Aviso al quitar el último servicio con corte de cabello cuando hay una imagen IA o un tipo de corte elegido:
 * ambos solo aplican si la cita incluye corte, así que se descartan al cerrar la hoja de servicios.
 */
export function AvisoQuitarCorte({
  visible,
  servicio,
  esIA,
  nombre,
  imagen,
  onMantener,
  onContinuar,
}: {
  visible: boolean;
  servicio: string;
  esIA: boolean;
  nombre: string;
  imagen: string | null | undefined;
  onMantener: () => void;
  onContinuar: () => void;
}) {
  const que = esIA ? 'la imagen generada con IA' : 'el tipo de corte que elegiste';
  return (
    <AvisoImagen
      visible={visible}
      titulo={esIA ? 'Se borrará tu corte con IA' : 'Se borrará tu tipo de corte'}
      texto={`Si quitas «${servicio}», ${que} se elimina de tu cita. Para conservarlo, elige otro servicio con corte.`}
      etiqueta={esIA ? 'Recomendación IA elegida' : 'Tipo de corte elegido'}
      nombre={nombre}
      imagen={imagen}
      textoMantener="Mantener el corte"
      textoContinuar="Quitar de todos modos"
      onMantener={onMantener}
      onContinuar={onContinuar}
    />
  );
}

function AvisoImagen({
  visible,
  titulo,
  texto,
  etiqueta,
  nombre,
  imagen,
  textoMantener,
  textoContinuar,
  onMantener,
  onContinuar,
}: {
  visible: boolean;
  titulo: string;
  texto: string;
  etiqueta: string;
  nombre: string;
  imagen: string | null | undefined;
  textoMantener: string;
  textoContinuar: string;
  onMantener: () => void;
  onContinuar: () => void;
}) {
  const { height } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="fade" onRequestClose={onMantener} statusBarTranslucent>
      <View style={estilos.raiz}>
        {/* Tocar fuera equivale a «Mantener»: lo seguro es no perder nada por un toque accidental. */}
        <Pressable style={estilos.telon} onPress={onMantener} accessibilityLabel="Cerrar aviso" accessibilityRole="button" />
        {/* Con pantalla baja o letra grande, la tarjeta se limita a la pantalla y su contenido se desplaza. */}
        <View style={[estilos.tarjeta, { maxHeight: height - insets.top - insets.bottom - 48 }]} accessibilityViewIsModal>
          <ScrollView
            bounces={false}
            showsVerticalScrollIndicator={false}
            contentContainerStyle={estilos.contenido}
          >
          <View style={estilos.icono}>
            <Ionicons name="warning-outline" size={24} color={colores.ambar} />
          </View>
          <Text accessibilityRole="header" style={estilos.titulo}>
            {titulo}
          </Text>
          <Text style={estilos.texto}>{texto}</Text>

          <View style={estilos.recuadro}>
            <FotoEstilo ruta={imagen} tamano={52} retrato />
            <View style={{ flex: 1, gap: 3 }}>
              <Etiqueta style={{ fontSize: 11 }}>{etiqueta}</Etiqueta>
              <Text style={estilos.nombre} numberOfLines={2}>
                {nombre}
              </Text>
              <View style={{ alignSelf: 'flex-start' }}>
                <Chip texto="Se quitaría de tu cita" color="ambar" />
              </View>
            </View>
          </View>

          <View style={{ gap: 10, marginTop: 20 }}>
            <Boton texto={textoMantener} onPress={onMantener} />
            <Boton texto={textoContinuar} variante="secundario" onPress={onContinuar} />
          </View>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const estilos = StyleSheet.create({
  raiz: { flex: 1, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 24 },
  telon: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: colores.scrim },
  tarjeta: {
    width: '100%',
    maxWidth: 420,
    borderRadius: 24,
    backgroundColor: colores.superficie,
    elevation: 12,
    shadowColor: '#000',
    shadowOpacity: 0.28,
    shadowRadius: 30,
    shadowOffset: { width: 0, height: 12 },
  },
  contenido: { padding: 24 },
  icono: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: colores.ambarSuave,
    alignItems: 'center',
    justifyContent: 'center',
  },
  titulo: { marginTop: 16, fontFamily: fuentes.serif, fontSize: 24, lineHeight: 30, color: colores.tinta },
  texto: { marginTop: 10, fontFamily: fuentes.texto, fontSize: 15, lineHeight: 22, color: colores.suave },
  recuadro: {
    marginTop: 16,
    padding: 12,
    borderRadius: radios.l,
    backgroundColor: colores.placeholder,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  nombre: { fontFamily: fuentes.textoSemi, fontSize: 15, color: colores.tinta },
});
