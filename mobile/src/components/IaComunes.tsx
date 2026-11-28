import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, Modal, Pressable, StyleSheet, View } from 'react-native';
import { Text } from '@/components/Text';
import type { FormaRostro, Recomendacion, TexturaCabello, TipoCabello } from '@/api/tipos';
import { FotoEstilo } from '@/components/Foto';
import { PrecioReferencial } from '@/components/PrecioReferencial';
import { SimboloTextura } from '@/components/TexturaCabello';
import { Etiqueta, Tarjeta, Texto } from '@/components/ui';
import { colores, fuentes, radios } from '@/theme';

/** Piezas que comparten Estilo IA del cliente y el del barbero. */
export const ROSTROS: [FormaRostro, string][] = [
  ['OVALADO', 'Ovalado'],
  ['REDONDO', 'Redondo'],
  ['CUADRADO', 'Cuadrado'],
  ['CORAZON', 'Corazón'],
  ['ALARGADO', 'Alargado'],
];
/** «Afro» es como se llama en la app lo que el servidor guarda como CRESPO. */
export const CABELLOS: [TipoCabello, string][] = [
  ['LISO', 'Liso'],
  ['ONDULADO', 'Ondulado'],
  ['RIZADO', 'Rizado'],
  ['CRESPO', 'Afro'],
];

/** Texturas de cada tipo (1A–4C) con su nombre corto. El símbolo se dibuja en `SimboloTextura`. */
export const TEXTURAS: Record<TipoCabello, [TexturaCabello, string][]> = {
  LISO: [
    ['1A', 'Liso fino'],
    ['1B', 'Liso con cuerpo'],
    ['1C', 'Liso grueso'],
  ],
  ONDULADO: [
    ['2A', 'Onda suave'],
    ['2B', 'Onda definida'],
    ['2C', 'Onda marcada'],
  ],
  RIZADO: [
    ['3A', 'Rizo suelto'],
    ['3B', 'Rizo definido'],
    ['3C', 'Rizo apretado'],
  ],
  CRESPO: [
    ['4A', 'Rizo en S'],
    ['4B', 'Zigzag'],
    ['4C', 'Zigzag cerrado'],
  ],
};

/** Tipo de cabello (Liso, Ondulado, Rizado, Afro) y, debajo, sus tres texturas con un símbolo de referencia. */
export function SelectorCabello({
  tipo,
  textura,
  onTipo,
  onTextura,
}: {
  tipo: TipoCabello | null;
  textura: TexturaCabello | null;
  onTipo: (t: TipoCabello) => void;
  onTextura: (t: TexturaCabello) => void;
}) {
  return (
    <View style={{ gap: 14 }}>
      <Grupo
        titulo="Tipo de cabello"
        opciones={CABELLOS}
        valor={tipo}
        onCambio={(t) => {
          if (t !== tipo) onTipo(t);
        }}
      />
      {tipo ? (
        <View style={{ gap: 8 }}>
          <Etiqueta>Textura</Etiqueta>
          <View style={estilos.texturas}>
            {TEXTURAS[tipo].map(([codigo, nombre]) => {
              const sel = textura === codigo;
              return (
                <Pressable
                  key={codigo}
                  onPress={() => onTextura(codigo)}
                  accessibilityRole="button"
                  accessibilityLabel={`Textura ${codigo}, ${nombre}`}
                  accessibilityState={{ selected: sel }}
                  style={[estilos.textura, sel && estilos.texturaActiva]}
                >
                  <SimboloTextura textura={codigo} tamano={56} color={sel ? '#fff' : colores.tinta} />
                  <Text style={[estilos.texturaCodigo, sel && { color: '#fff' }]}>{codigo}</Text>
                  <Text style={[estilos.texturaNombre, sel && { color: '#e8e8e8' }]} numberOfLines={2}>
                    {nombre}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>
      ) : null}
    </View>
  );
}

/** «X» en la esquina de la foto para quitarla y empezar de nuevo con otra. */
export function QuitarFoto({ onPress }: { onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      hitSlop={10}
      accessibilityRole="button"
      accessibilityLabel="Quitar la foto"
      style={estilos.quitarFoto}
    >
      <Ionicons name="close" size={18} color="#fff" />
    </Pressable>
  );
}

/** Mientras las imágenes se generan (≈1 min con el modelo real) se bloquea la pantalla con el avance. */
export function GenerandoIA({ visible, listas, total, quien }: { visible: boolean; listas: number; total: number; quien?: string }) {
  return (
    <Modal visible={visible} transparent animationType="fade" statusBarTranslucent>
      <View style={estilos.velo}>
        <View style={estilos.cajaEspera}>
          <ActivityIndicator size="large" color={colores.tinta} />
          <Text style={{ fontFamily: fuentes.serif, fontSize: 19, textAlign: 'center', color: colores.tinta }}>
            {quien ? `Generando las opciones de ${quien}…` : 'Generando tus opciones…'}
          </Text>
          <Text style={{ fontFamily: fuentes.textoSemi, fontSize: 15, color: colores.tinta }}>
            {total > 0 ? `${listas} de ${total} listas` : 'Analizando…'}
          </Text>
          <Text style={{ fontFamily: fuentes.texto, color: colores.suave, fontSize: 13.5, textAlign: 'center', lineHeight: 20 }}>
            Puede tardar cerca de 1 minuto. No cierres esta pantalla.
          </Text>
        </View>
      </View>
    </Modal>
  );
}

/** `onAmpliar`: si viene, la foto (vertical y completa) se puede tocar para verla grande (lo usa el barbero). */
export function OpcionIA({
  x,
  activa,
  onPress,
  onAmpliar,
}: {
  x: Recomendacion;
  activa: boolean;
  onPress: () => void;
  onAmpliar?: () => void;
}) {
  return (
    <Tarjeta seleccionada={activa} onPress={onPress}>
      <View style={estilos.fila}>
        {onAmpliar ? (
          <Pressable onPress={onAmpliar} hitSlop={6} accessibilityRole="button" accessibilityLabel={`Ver grande: ${x.nombre}`}>
            <FotoEstilo ruta={x.imagen_url} tamano={80} retrato />
            <View style={estilos.ampliar}>
              <Ionicons name="expand-outline" size={14} color="#fff" />
            </View>
          </Pressable>
        ) : (
          <FotoEstilo ruta={x.imagen_url} tamano={80} />
        )}
        <View style={{ flex: 1, gap: 2 }}>
          <Texto style={{ fontFamily: fuentes.serif, fontSize: 18 }}>{x.nombre}</Texto>
          <Texto style={{ color: colores.suave, fontSize: 13 }} numberOfLines={4}>
            {x.descripcion}
          </Texto>
          <PrecioReferencial x={x} />
        </View>
        {activa ? <Ionicons name="checkmark-circle" size={22} color={colores.tinta} /> : null}
      </View>
    </Tarjeta>
  );
}

export function Grupo<T extends string>({
  titulo,
  opciones,
  valor,
  onCambio,
}: {
  titulo: string;
  opciones: [T, string][];
  valor: T | null;
  onCambio: (v: T) => void;
}) {
  return (
    <View style={{ gap: 8 }}>
      <Etiqueta>{titulo}</Etiqueta>
      <View style={estilos.pildoras}>
        {opciones.map(([v, texto]) => {
          const sel = valor === v;
          return (
            <Pressable
              key={v}
              onPress={() => onCambio(v)}
              accessibilityRole="button"
              accessibilityState={{ selected: sel }}
              style={[estilos.pildora, sel && estilos.pildoraActiva]}
            >
              <Text style={[estilos.pildoraTexto, sel && { color: '#fff' }]}>{texto}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  quitarFoto: {
    position: 'absolute',
    top: 8,
    right: 8,
    width: 32,
    height: 32,
    borderRadius: 16,
    backgroundColor: 'rgba(17,17,17,0.75)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  ampliar: {
    position: 'absolute',
    right: 4,
    bottom: 4,
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: 'rgba(17,17,17,0.75)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  texturas: { flexDirection: 'row', gap: 8 },
  textura: {
    flex: 1,
    alignItems: 'center',
    gap: 4,
    paddingVertical: 10,
    paddingHorizontal: 4,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
  },
  texturaActiva: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  texturaCodigo: { fontFamily: fuentes.monoMedio, fontSize: 14, color: colores.tinta },
  texturaNombre: { fontFamily: fuentes.texto, fontSize: 11.5, color: colores.suave, textAlign: 'center', minHeight: 30 },
  velo: { flex: 1, backgroundColor: 'rgba(250,250,248,0.9)', alignItems: 'center', justifyContent: 'center', padding: 30 },
  cajaEspera: {
    width: '100%',
    gap: 14,
    alignItems: 'center',
    padding: 26,
    borderRadius: radios.l + 2,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
  },
  fila: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  pildoras: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  pildora: {
    minHeight: 44,
    paddingHorizontal: 18,
    borderRadius: radios.pill,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pildoraActiva: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  pildoraTexto: { fontFamily: fuentes.textoSemi, fontSize: 14, color: colores.tinta },
});
