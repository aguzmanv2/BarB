import { } from 'react-native';
import { Text } from '@/components/Text';
import type { Recomendacion } from '@/api/tipos';
import { rangoPrecio } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

/** Rango referencial del corte de una recomendación de IA ("Precio referencial: $5 – $7"). No muestra nada si no hay rango. */
export function PrecioReferencial({ x }: { x: Pick<Recomendacion, 'precio_min' | 'precio_max'> }) {
  if (x.precio_min == null || x.precio_max == null) return null;
  return (
    <Text style={{ fontFamily: fuentes.textoSemi, fontSize: 13, color: colores.tinta }}>
      Precio referencial: {rangoPrecio(x.precio_min, x.precio_max)}
    </Text>
  );
}
