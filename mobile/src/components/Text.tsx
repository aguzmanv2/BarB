import { Text as TextoNativo, type TextProps } from 'react-native';

/**
 * Tope de la escala de letra del sistema (1.3 = hasta 30 % más grande) para que botones, chips y tablas no se desborden.
 * Un texto concreto puede pedir otro tope con su propio `maxFontSizeMultiplier`.
 */
export const MAX_ESCALA_FUENTE = 1.3;

/** `Text` de React Native con el tope de escala ya aplicado. Úsalo en lugar de importar `Text` de 'react-native'. */
export function Text(props: TextProps) {
  return <TextoNativo maxFontSizeMultiplier={MAX_ESCALA_FUENTE} {...props} />;
}
