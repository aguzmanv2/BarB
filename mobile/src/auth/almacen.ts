import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

// En el celular el token va a Keychain/Keystore; en web (solo para desarrollo) a localStorage.
const esWeb = Platform.OS === 'web';

export async function leer(clave: string): Promise<string | null> {
  try {
    if (esWeb) return globalThis.localStorage?.getItem(clave) ?? null;
    return await SecureStore.getItemAsync(clave);
  } catch {
    return null;
  }
}

export async function guardar(clave: string, valor: string): Promise<void> {
  try {
    if (esWeb) globalThis.localStorage?.setItem(clave, valor);
    else await SecureStore.setItemAsync(clave, valor);
  } catch {
    // Sin almacenamiento la sesión dura solo mientras la app está abierta.
  }
}

export async function borrar(clave: string): Promise<void> {
  try {
    if (esWeb) globalThis.localStorage?.removeItem(clave);
    else await SecureStore.deleteItemAsync(clave);
  } catch {
    // nada que borrar
  }
}
