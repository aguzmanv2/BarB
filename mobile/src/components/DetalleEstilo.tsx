import { type ReactNode } from 'react';
import { View, useWindowDimensions } from 'react-native';
import { FotoEstilo } from '@/components/Foto';
import { Hoja } from '@/components/Hoja';
import { Chip, Texto } from '@/components/ui';
import { colores, fuentes } from '@/theme';

/** Vista grande de un corte (del catálogo o de la IA): foto vertical, nombre, precio y descripción. Los botones van como hijos. */
export function DetalleEstilo({
  visible,
  onCerrar,
  nombre,
  imagen,
  descripcion,
  ia = false,
  precio,
  grande = false,
  children,
}: {
  visible: boolean;
  onCerrar: () => void;
  nombre: string;
  imagen: string | null | undefined;
  descripcion?: string | null;
  ia?: boolean;
  precio?: ReactNode;
  /** Foto lo más grande que quepa en pantalla (para que el barbero vea el corte con detalle). */
  grande?: boolean;
  children?: ReactNode;
}) {
  const { width } = useWindowDimensions();
  const tamano = grande ? Math.min(width - 48, 340) : 240;
  return (
    <Hoja visible={visible} titulo={nombre} onCerrar={onCerrar}>
      <View style={{ alignItems: 'center', gap: 10 }}>
        <FotoEstilo ruta={imagen} tamano={tamano} retrato />
        {ia ? <Chip texto="Recomendado por IA" color="celeste" /> : null}
        {precio}
        {descripcion ? (
          <Texto style={{ color: colores.suave, textAlign: 'center', fontFamily: fuentes.texto }}>{descripcion}</Texto>
        ) : null}
      </View>
      {children}
    </Hoja>
  );
}
