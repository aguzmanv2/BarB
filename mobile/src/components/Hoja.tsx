import { useState, type ReactNode } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, View, type LayoutChangeEvent } from 'react-native';
import { Text } from '@/components/Text';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useSobreTeclado } from '@/hooks/useSobreTeclado';
import { colores, fuentes, MARGEN, radios } from '@/theme';
import { ContextoHoja } from './hojaContexto';

/**
 * Hoja inferior con scroll propio. En Android el teclado se dibuja encima de un `Modal` sin empujar nada:
 * la hoja se levanta, se achica y desplaza su contenido para que el campo enfocado quede a la vista (`useSobreTeclado`).
 */
export function Hoja({
  visible,
  titulo,
  onCerrar,
  children,
  pie,
}: {
  visible: boolean;
  titulo: string;
  onCerrar: () => void;
  children: ReactNode;
  /** Botón(es) que quedan fijos abajo, fuera del scroll (útil cuando la lista es larga). */
  pie?: ReactNode;
}) {
  const insets = useSafeAreaInsets();
  const { raiz, lista, levantar, alEnfocar, alDesplazar } = useSobreTeclado({ activo: visible, esHoja: true });
  const [altoRaiz, setAltoRaiz] = useState(0);

  const alMedir = (e: LayoutChangeEvent) => setAltoRaiz(e.nativeEvent.layout.height);

  const conTeclado = levantar > 0;
  const altoMaximo = altoRaiz > 0 ? Math.min(altoRaiz * 0.85, altoRaiz - levantar - insets.top - 8) : '85%';

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onCerrar} statusBarTranslucent>
      <View ref={raiz} style={estilos.raiz} onLayout={alMedir}>
        <Pressable
          style={estilos.scrim}
          onPress={onCerrar}
          accessibilityLabel="Cerrar"
          accessibilityRole="button"
        />
        <View
          style={[
            estilos.hoja,
            {
              marginBottom: levantar,
              // Con el teclado abierto ya no hay barra de navegación debajo de la hoja.
              paddingBottom: conTeclado ? 16 : Math.max(insets.bottom, 16),
              maxHeight: altoMaximo,
            },
          ]}
        >
          <View style={estilos.asa} />
          <Text accessibilityRole="header" style={estilos.titulo}>
            {titulo}
          </Text>
          <ContextoHoja.Provider value={alEnfocar}>
            <ScrollView
              ref={lista}
              keyboardShouldPersistTaps="handled"
              showsVerticalScrollIndicator={false}
              scrollEventThrottle={16}
              onScroll={alDesplazar}
            >
              <View style={{ gap: 10, paddingBottom: 8 }}>{children}</View>
            </ScrollView>
          </ContextoHoja.Provider>
          {pie ? <View style={{ gap: 4 }}>{pie}</View> : null}
        </View>
      </View>
    </Modal>
  );
}

const estilos = StyleSheet.create({
  raiz: { flex: 1, justifyContent: 'flex-end' },
  scrim: { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: colores.scrim },
  hoja: {
    backgroundColor: colores.fondo,
    borderTopLeftRadius: radios.l + 8,
    borderTopRightRadius: radios.l + 8,
    paddingHorizontal: MARGEN,
    paddingTop: 10,
    gap: 12,
  },
  asa: { alignSelf: 'center', width: 40, height: 4, borderRadius: 2, backgroundColor: colores.lineaFuerte },
  titulo: { fontFamily: fuentes.serif, fontSize: 20, color: colores.tinta, marginTop: 2 },
});
