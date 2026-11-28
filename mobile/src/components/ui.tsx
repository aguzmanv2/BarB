import { Ionicons } from '@expo/vector-icons';
import { Children, cloneElement, isValidElement, type ReactElement, type ReactNode } from 'react';
import { useSobreTeclado } from '@/hooks/useSobreTeclado';
import { ContextoHoja, useAlEnfocarEnHoja } from './hojaContexto';
import {
  ActivityIndicator,
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  TextInput,
  View,
  useWindowDimensions,
  type StyleProp,
  type TextInputProps,
  type TextProps,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import { MAX_ESCALA_FUENTE, Text } from '@/components/Text';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { colores, fuentes, MARGEN, radios } from '@/theme';

// Texto

export function Texto({ style, ...props }: TextProps) {
  return <Text {...props} style={[estilos.texto, style]} />;
}

/** Etiqueta pequeña en mayúsculas, estilo mono ("PASO 2 DE 4"). */
export function Etiqueta({ style, children, ...props }: TextProps) {
  return (
    <Text {...props} style={[estilos.etiqueta, style]}>
      {typeof children === 'string' ? children.toUpperCase() : children}
    </Text>
  );
}

export function Titulo({ style, ...props }: TextProps) {
  return <Text accessibilityRole="header" {...props} style={[estilos.titulo, style]} />;
}

// Botón

type PropsBoton = {
  texto: string;
  onPress: () => void;
  variante?: 'primario' | 'secundario' | 'peligro' | 'texto';
  cargando?: boolean;
  deshabilitado?: boolean;
  icono?: ReactNode;
  style?: StyleProp<ViewStyle>;
};

export function Boton({ texto, onPress, variante = 'primario', cargando, deshabilitado, icono, style }: PropsBoton) {
  const inactivo = deshabilitado || cargando;
  const v = variantes[variante];
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!inactivo, busy: !!cargando }}
      disabled={inactivo}
      onPress={onPress}
      style={({ pressed }) => [
        estilos.boton,
        v.caja,
        inactivo && variante === 'primario' && estilos.botonInactivo,
        pressed && { opacity: 0.85 },
        style,
      ]}
    >
      {cargando ? (
        <ActivityIndicator color={v.color} />
      ) : (
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 10 }}>
          {icono}
          <Text style={[estilos.botonTexto, { color: inactivo && variante === 'primario' ? colores.tenue : v.color }]}>
            {texto}
          </Text>
        </View>
      )}
    </Pressable>
  );
}

/**
 * Botones lado a lado si caben, o cada uno a todo el ancho si no. `anchoMinimo` (dp con letra normal) crece con la letra del sistema.
 * Acepta hijos condicionales (`null`/`false`).
 */
export function FilaBotones({
  children,
  anchoMinimo = 140,
  gap = 10,
  style,
}: {
  children: ReactNode;
  anchoMinimo?: number;
  gap?: number;
  style?: StyleProp<ViewStyle>;
}) {
  const { fontScale } = useWindowDimensions();
  const base = anchoMinimo * Math.min(Math.max(fontScale, 1), MAX_ESCALA_FUENTE);
  return (
    <View style={[{ flexDirection: 'row', flexWrap: 'wrap', gap }, style]}>
      {Children.toArray(children).map((hijo, i) => (
        <View key={i} style={{ flexGrow: 1, flexBasis: base, minWidth: 0 }}>
          {isValidElement(hijo)
            ? cloneElement(hijo as ReactElement<{ style?: StyleProp<ViewStyle> }>, {
                // Los botones de una misma línea quedan del mismo alto.
                style: [(hijo.props as { style?: StyleProp<ViewStyle> }).style, { flexGrow: 1 }],
              })
            : hijo}
        </View>
      ))}
    </View>
  );
}

const variantes = {
  primario: { caja: { backgroundColor: colores.tinta } as ViewStyle, color: '#fff' },
  secundario: {
    caja: { backgroundColor: colores.superficie, borderWidth: 1, borderColor: colores.lineaFuerte } as ViewStyle,
    color: colores.tinta,
  },
  peligro: {
    caja: { backgroundColor: colores.superficie, borderWidth: 1, borderColor: colores.rojo } as ViewStyle,
    color: colores.rojo,
  },
  texto: { caja: { backgroundColor: 'transparent', minHeight: 44 } as ViewStyle, color: colores.azul },
};

// Contenedores

export function Tarjeta({
  children,
  style,
  onPress,
  seleccionada,
  deshabilitada,
  rol = 'button',
  etiquetaAccesible,
}: {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  onPress?: () => void;
  seleccionada?: boolean;
  deshabilitada?: boolean;
  rol?: 'button' | 'checkbox';
  etiquetaAccesible?: string;
}) {
  const base = [estilos.tarjeta, seleccionada && estilos.tarjetaSel, deshabilitada && { opacity: 0.5 }, style];
  if (!onPress) return <View style={base}>{children}</View>;
  return (
    <Pressable
      accessibilityRole={rol}
      accessibilityLabel={etiquetaAccesible}
      accessibilityState={rol === 'checkbox' ? { checked: !!seleccionada, disabled: !!deshabilitada } : { selected: !!seleccionada, disabled: !!deshabilitada }}
      disabled={deshabilitada}
      onPress={onPress}
      style={({ pressed }) => [base, pressed && { opacity: 0.85 }]}
    >
      {children}
    </Pressable>
  );
}

/** Pantalla con margen seguro y, opcionalmente, una barra inferior fija (botón principal). */
export function Pantalla({
  children,
  pie,
  scroll = true,
  style,
}: {
  children: ReactNode;
  pie?: ReactNode;
  scroll?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  const insets = useSafeAreaInsets();
  // El teclado se dibuja encima de la app: la pantalla se levanta lo que le tapa, y así el botón fijo (pie)
  // queda sobre el teclado y el campo que se escribe se desplaza a la vista.
  const { raiz, lista, levantar, alEnfocar, alDesplazar } = useSobreTeclado();
  return (
    <View ref={raiz} style={[estilos.pantalla, { paddingTop: insets.top, paddingBottom: levantar }]}>
      <ContextoHoja.Provider value={alEnfocar}>
        {scroll ? (
          <ScrollView
            ref={lista}
            contentContainerStyle={[estilos.scroll, style]}
            keyboardShouldPersistTaps="handled"
            showsVerticalScrollIndicator={false}
            scrollEventThrottle={16}
            onScroll={alDesplazar}
          >
            {children}
          </ScrollView>
        ) : (
          <View style={[{ flex: 1, paddingHorizontal: MARGEN }, style]}>{children}</View>
        )}
      </ContextoHoja.Provider>
      {pie ? (
        <View style={[estilos.pie, { paddingBottom: levantar > 0 ? 12 : Math.max(insets.bottom, 12) }]}>{pie}</View>
      ) : null}
    </View>
  );
}

// Chips / segmentado

const COLORES_CHIP = {
  ambar: [colores.ambarSuave, colores.ambar],
  verde: [colores.verdeSuave, colores.verde],
  rojo: [colores.rojoSuave, colores.rojo],
  celeste: [colores.celesteSuave, colores.celeste],
  gris: [colores.placeholder, colores.suave],
} as const;

export function Chip({ texto, color = 'gris' }: { texto: string; color?: keyof typeof COLORES_CHIP }) {
  const [fondo, tinta] = COLORES_CHIP[color];
  return (
    <View style={[estilos.chip, { backgroundColor: fondo }]}>
      <Text style={[estilos.chipTexto, { color: tinta }]}>{texto.toUpperCase()}</Text>
    </View>
  );
}

export function Segmentado<T extends string>({
  opciones,
  valor,
  onCambio,
}: {
  opciones: { valor: T; texto: string; deshabilitada?: boolean }[];
  valor: T;
  onCambio: (v: T) => void;
}) {
  return (
    <View style={estilos.segmentado} accessibilityRole="tablist">
      {opciones.map((o) => {
        const activa = o.valor === valor;
        return (
          <Pressable
            key={o.valor}
            accessibilityRole="tab"
            accessibilityState={{ selected: activa, disabled: !!o.deshabilitada }}
            disabled={o.deshabilitada}
            onPress={() => onCambio(o.valor)}
            style={[estilos.segmento, activa && estilos.segmentoActivo, o.deshabilitada && { opacity: 0.45 }]}
          >
            <Text
              maxFontSizeMultiplier={1.15}
              style={[estilos.segmentoTexto, activa && { color: colores.tinta, fontFamily: fuentes.textoSemi }]}
            >
              {o.texto}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

// Casilla (marcar / desmarcar)

export function Casilla({ texto, activa, onPress }: { texto: string; activa: boolean; onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="checkbox"
      accessibilityState={{ checked: activa }}
      style={{ flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 44 }}
    >
      <Ionicons name={activa ? 'checkbox' : 'square-outline'} size={24} color={activa ? colores.tinta : colores.suave} />
      <Text style={{ fontFamily: fuentes.texto, fontSize: 15, color: colores.tinta }}>{texto}</Text>
    </Pressable>
  );
}

// Avatar / logo

export function Avatar({ iniciales, tamano = 44 }: { iniciales: string; tamano?: number }) {
  return (
    <View
      style={{
        width: tamano,
        height: tamano,
        borderRadius: tamano / 2,
        backgroundColor: colores.azulSuave,
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      <Text style={{ fontFamily: fuentes.textoSemi, color: colores.azul, fontSize: tamano * 0.36 }}>{iniciales}</Text>
    </View>
  );
}

export function Logo({ tamano = 72 }: { tamano?: number }) {
  return (
    <Image
      source={require('../../assets/logo.png')}
      style={{ width: tamano, height: tamano }}
      resizeMode="contain"
      accessibilityLabel="BarB"
    />
  );
}

// Campo de texto

export function Campo({
  etiqueta,
  error,
  style,
  ...props
}: TextInputProps & { etiqueta?: string; error?: string | null; style?: StyleProp<TextStyle> }) {
  const alEnfocarEnHoja = useAlEnfocarEnHoja(); // dentro de una Hoja, la lleva a mostrar este campo sobre el teclado
  return (
    <View style={{ gap: 6 }}>
      {etiqueta ? <Etiqueta>{etiqueta}</Etiqueta> : null}
      <TextInput
        maxFontSizeMultiplier={MAX_ESCALA_FUENTE}
        placeholderTextColor={colores.tenue}
        {...props}
        onFocus={(e) => {
          alEnfocarEnHoja?.();
          props.onFocus?.(e);
        }}
        style={[estilos.campo, error ? { borderColor: colores.rojo } : null, style]}
      />
      {error ? <Texto style={{ color: colores.rojo, fontSize: 13 }}>{error}</Texto> : null}
    </View>
  );
}

// Estados

export function Cargando({ texto }: { texto?: string }) {
  return (
    <View style={estilos.centro}>
      <ActivityIndicator color={colores.tinta} />
      {texto ? <Texto style={{ color: colores.suave }}>{texto}</Texto> : null}
    </View>
  );
}

export function Vacio({ titulo, texto, accion }: { titulo: string; texto?: string; accion?: ReactNode }) {
  return (
    <View style={estilos.centro}>
      <Text style={[estilos.titulo, { fontSize: 20, textAlign: 'center' }]}>{titulo}</Text>
      {texto ? <Texto style={{ color: colores.suave, textAlign: 'center' }}>{texto}</Texto> : null}
      {accion}
    </View>
  );
}

export function ErrorReintentar({ mensaje, onReintentar }: { mensaje: string; onReintentar: () => void }) {
  return (
    <View style={estilos.centro}>
      <Text style={[estilos.titulo, { fontSize: 20, textAlign: 'center' }]}>No pudimos cargar</Text>
      <Texto style={{ color: colores.suave, textAlign: 'center' }}>{mensaje}</Texto>
      <Boton texto="Reintentar" variante="secundario" onPress={onReintentar} style={{ alignSelf: 'stretch' }} />
    </View>
  );
}

export function Aviso({ texto, tono = 'rojo' }: { texto: string; tono?: 'rojo' | 'ambar' | 'verde' }) {
  const [fondo, tinta] = COLORES_CHIP[tono];
  return (
    <View style={{ backgroundColor: fondo, borderRadius: radios.m, padding: 12 }} accessibilityRole="alert">
      <Texto style={{ color: tinta, fontSize: 14 }}>{texto}</Texto>
    </View>
  );
}

const estilos = StyleSheet.create({
  texto: { fontFamily: fuentes.texto, fontSize: 14, lineHeight: 20, color: colores.tinta },
  etiqueta: { fontFamily: fuentes.mono, fontSize: 11, letterSpacing: 0.8, color: colores.suave },
  titulo: { fontFamily: fuentes.serif, fontSize: 24, lineHeight: 30, color: colores.tinta },
  boton: {
    minHeight: 46,
    borderRadius: radios.m,
    paddingHorizontal: 18,
    alignItems: 'center',
    justifyContent: 'center',
  },
  botonInactivo: { backgroundColor: colores.placeholder },
  botonTexto: { fontFamily: fuentes.textoSemi, fontSize: 15 },
  tarjeta: {
    backgroundColor: colores.superficie,
    borderRadius: radios.l,
    borderWidth: 1,
    borderColor: colores.linea,
    padding: 12,
  },
  tarjetaSel: { borderColor: colores.tinta, borderWidth: 2, padding: 11 },
  pantalla: { flex: 1, backgroundColor: colores.fondo },
  scroll: { paddingHorizontal: MARGEN, paddingTop: 8, paddingBottom: 24, gap: 12 },
  pie: {
    paddingHorizontal: MARGEN,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: colores.linea,
    backgroundColor: colores.fondo,
    gap: 8,
  },
  chip: { alignSelf: 'flex-start', borderRadius: radios.pill, paddingHorizontal: 10, paddingVertical: 4 },
  chipTexto: { fontFamily: fuentes.monoMedio, fontSize: 10, letterSpacing: 0.6 },
  segmentado: { flexDirection: 'row', backgroundColor: colores.placeholder, borderRadius: radios.m, padding: 4 },
  // Con letra grande el texto de un segmento puede pasar a 2 líneas: por eso `minHeight`, margen interno y centrado.
  segmento: { flex: 1, minHeight: 40, paddingVertical: 6, paddingHorizontal: 4, alignItems: 'center', justifyContent: 'center', borderRadius: radios.s },
  segmentoActivo: { backgroundColor: colores.superficie },
  segmentoTexto: { fontFamily: fuentes.textoMedio, fontSize: 14, color: colores.suave, textAlign: 'center' },
  campo: {
    minHeight: 46,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    paddingHorizontal: 14,
    fontFamily: fuentes.texto,
    fontSize: 16,
    color: colores.tinta,
  },
  centro: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 12, padding: 32 },
});
