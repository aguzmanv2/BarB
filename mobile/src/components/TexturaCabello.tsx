import { memo } from 'react';
import Svg, { Path } from 'react-native-svg';
import type { TexturaCabello } from '@/api/tipos';
import { colores } from '@/theme';

/**
 * Símbolos de referencia de cada textura (clasificación 1A–4C), dibujados en código: tres mechones vistos de frente.
 * 1 = liso · 2 = ondulado · 3 = rizado · 4 = afro. La letra A/B/C marca cuánto se define la onda, el rizo o el zigzag.
 */
type Trazo =
  | { forma: 'seno'; amp: number; ciclos: number; grosor: number }
  | { forma: 'bucle'; radio: number; ciclos: number; grosor: number }
  | { forma: 'zigzag'; amp: number; ciclos: number; grosor: number };

const TRAZOS: Record<TexturaCabello, Trazo> = {
  '1A': { forma: 'seno', amp: 0, ciclos: 1, grosor: 1.5 },
  '1B': { forma: 'seno', amp: 1.4, ciclos: 1, grosor: 1.9 },
  '1C': { forma: 'seno', amp: 0.8, ciclos: 1.5, grosor: 2.6 },
  '2A': { forma: 'seno', amp: 3, ciclos: 1.5, grosor: 1.7 },
  '2B': { forma: 'seno', amp: 4.4, ciclos: 2.5, grosor: 2 },
  '2C': { forma: 'seno', amp: 5.4, ciclos: 3.5, grosor: 2.3 },
  '3A': { forma: 'bucle', radio: 4.8, ciclos: 3, grosor: 1.9 },
  '3B': { forma: 'bucle', radio: 3.9, ciclos: 4.5, grosor: 2.1 },
  '3C': { forma: 'bucle', radio: 3.1, ciclos: 6, grosor: 2.3 },
  '4A': { forma: 'seno', amp: 3.2, ciclos: 7, grosor: 2.4 },
  '4B': { forma: 'zigzag', amp: 4.6, ciclos: 5, grosor: 2.7 },
  '4C': { forma: 'zigzag', amp: 3.6, ciclos: 8, grosor: 3 },
};

const LIENZO = 48;
const Y0 = 5;
const LARGO = 38;
const MECHONES = [10, 24, 38];
const PUNTOS = 90;

function onda(t: number): number {
  // Triángulo entre -1 y 1 (para el zigzag).
  return 2 * Math.abs(2 * (t - Math.floor(t + 0.5))) - 1;
}

/** Una cadena "M x y L x y …" de un mechón centrado en x0. */
export function caminoMechon(trazo: Trazo, x0: number): string {
  const partes: string[] = [];
  for (let i = 0; i <= PUNTOS; i++) {
    const t = i / PUNTOS;
    let x = x0;
    let y = Y0 + LARGO * t;
    if (trazo.forma === 'seno') x += trazo.amp * Math.sin(2 * Math.PI * trazo.ciclos * t);
    else if (trazo.forma === 'bucle') {
      const a = 2 * Math.PI * trazo.ciclos * t;
      x += trazo.radio * Math.cos(a);
      y += trazo.radio * Math.sin(a);
    } else x += trazo.amp * onda(trazo.ciclos * t);
    partes.push(`${i === 0 ? 'M' : 'L'}${x.toFixed(2)} ${y.toFixed(2)}`);
  }
  return partes.join(' ');
}

export const SimboloTextura = memo(function SimboloTextura({
  textura,
  tamano = 48,
  color = colores.tinta,
}: {
  textura: TexturaCabello;
  tamano?: number;
  color?: string;
}) {
  const trazo = TRAZOS[textura];
  return (
    <Svg width={tamano} height={tamano} viewBox={`0 0 ${LIENZO} ${LIENZO}`} accessibilityElementsHidden importantForAccessibility="no">
      {MECHONES.map((x0) => (
        <Path key={x0} d={caminoMechon(trazo, x0)} stroke={color} strokeWidth={trazo.grosor} strokeLinecap="round" strokeLinejoin="round" fill="none" />
      ))}
    </Svg>
  );
});
