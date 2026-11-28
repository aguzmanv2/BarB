import * as ImageManipulator from 'expo-image-manipulator';
import * as ImagePicker from 'expo-image-picker';

export type FotoLista = { tipo: 'image/jpeg'; base64: string };

/** El servidor acepta hasta 500 KB; el base64 pesa ~4/3 del archivo. */
const MAX_BASE64 = 600_000;

/**
 * Abre la galería, achica la foto (800 px de ancho) y la comprime a JPEG hasta que quepa.
 * Devuelve null si el jefe cancela. Lanza un Error con mensaje claro si no hay permiso o no cabe.
 */
export async function elegirFoto(): Promise<FotoLista | null> {
  const permiso = await ImagePicker.requestMediaLibraryPermissionsAsync();
  if (!permiso.granted) throw new Error('Activa el permiso de fotos en los ajustes del teléfono.');

  const r = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], allowsEditing: true, aspect: [1, 1], quality: 1 });
  if (r.canceled || r.assets.length === 0) return null;

  for (const calidad of [0.7, 0.5, 0.35]) {
    const out = await ImageManipulator.manipulateAsync(r.assets[0].uri, [{ resize: { width: 800 } }], {
      compress: calidad,
      format: ImageManipulator.SaveFormat.JPEG,
      base64: true,
    });
    if (out.base64 && out.base64.length <= MAX_BASE64) return { tipo: 'image/jpeg', base64: out.base64 };
  }
  throw new Error('La foto es muy pesada. Elige otra más pequeña.');
}

export type FotoRostro = { uri: string; tipo: 'image/jpeg'; base64: string };

/** El servidor acepta hasta 2 MB de foto; el base64 pesa ~4/3 del archivo. */
const MAX_BASE64_ROSTRO = 2_400_000;

/**
 * Foto del rostro para Estilo IA: se toma (o se elige), se achica a 1024 px de ancho y se comprime a JPEG.
 * Devuelve la dirección local (para mostrarla) y el base64 (para analizarla). null si la persona cancela.
 */
export async function fotoRostro(origen: 'camara' | 'galeria'): Promise<FotoRostro | null> {
  const opciones = { mediaTypes: ['images'] as ImagePicker.MediaType[], allowsEditing: true, aspect: [3, 4] as [number, number], quality: 0.9 };
  let r: ImagePicker.ImagePickerResult;
  if (origen === 'camara') {
    const permiso = await ImagePicker.requestCameraPermissionsAsync();
    if (!permiso.granted) throw new Error('Activa el permiso de cámara en los ajustes del teléfono.');
    r = await ImagePicker.launchCameraAsync(opciones);
  } else {
    const permiso = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permiso.granted) throw new Error('Activa el permiso de fotos en los ajustes del teléfono.');
    r = await ImagePicker.launchImageLibraryAsync(opciones);
  }
  if (r.canceled || r.assets.length === 0) return null;

  for (const calidad of [0.85, 0.7, 0.5]) {
    const out = await ImageManipulator.manipulateAsync(r.assets[0].uri, [{ resize: { width: 1024 } }], {
      compress: calidad,
      format: ImageManipulator.SaveFormat.JPEG,
      base64: true,
    });
    if (out.base64 && out.base64.length <= MAX_BASE64_ROSTRO) return { uri: out.uri, tipo: 'image/jpeg', base64: out.base64 };
  }
  throw new Error('La foto es muy pesada. Elige otra más pequeña.');
}
