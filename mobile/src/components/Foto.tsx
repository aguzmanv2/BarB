import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Image, View } from 'react-native';
import { urlImagen } from '@/api/cliente';
import { colores, radios } from '@/theme';

/**
 * Foto de un estilo de corte. Si no tiene (o no carga) se ve un cuadro neutro con una tijera.
 * `retrato`: formato vertical 3:4 (`tamano` es el ancho); el placeholder conserva el mismo tamaño.
 */
export function FotoEstilo({
  ruta,
  tamano = 64,
  retrato = false,
}: {
  ruta: string | null | undefined;
  tamano?: number;
  retrato?: boolean;
}) {
  const [fallo, setFallo] = useState(false);
  const uri = urlImagen(ruta);
  const alto = retrato ? Math.round((tamano * 4) / 3) : tamano;
  return (
    <View
      style={{
        width: tamano,
        height: alto,
        borderRadius: radios.m,
        backgroundColor: colores.placeholder,
        alignItems: 'center',
        justifyContent: 'center',
        overflow: 'hidden',
      }}
    >
      {uri && !fallo ? (
        <Image
          source={{ uri }}
          style={{ width: tamano, height: alto }}
          resizeMode="cover"
          onError={() => setFallo(true)}
          accessibilityLabel="Foto del estilo"
        />
      ) : (
        <Ionicons name="cut-outline" size={tamano * 0.4} color={colores.tenue} />
      )}
    </View>
  );
}

/**
 * Foto que llena todo su contenedor y se ve COMPLETA (sin recortar), centrada.
 * Para la vista ampliada: el barbero necesita ver el corte entero y con detalle.
 */
export function FotoGrande({ ruta }: { ruta: string | null | undefined }) {
  const [fallo, setFallo] = useState(false);
  const uri = urlImagen(ruta);
  if (!uri || fallo) {
    return (
      <View style={{ flex: 1, alignSelf: 'stretch', alignItems: 'center', justifyContent: 'center' }}>
        <Ionicons name="cut-outline" size={72} color={colores.tenue} />
      </View>
    );
  }
  return (
    <Image
      source={{ uri }}
      style={{ flex: 1, alignSelf: 'stretch' }}
      resizeMode="contain"
      onError={() => setFallo(true)}
      accessibilityLabel="Foto del estilo ampliada"
    />
  );
}
