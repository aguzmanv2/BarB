/**
 * Solo funciona en la development build: Expo Go no trae el módulo nativo y el botón avisa que use el modo de prueba.
 * Necesita `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID`, el mismo ID de `GOOGLE_CLIENT_IDS` del backend.
 */
import type { GoogleSignin as GoogleSigninTipo } from '@react-native-google-signin/google-signin';

const WEB_CLIENT_ID = (process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID ?? '').trim();

type Libreria = {
  GoogleSignin: typeof GoogleSigninTipo;
  isErrorWithCode: (e: unknown) => e is { code: string; message?: string };
  statusCodes: Readonly<Record<string, string>>;
};

/** Error pensado para mostrarse tal cual al usuario. */
export class ErrorGoogle extends Error {}

/** La persona cerró el selector sin elegir cuenta: no es un error, no se muestra nada. */
export class GoogleCancelado extends Error {}

let libreria: Libreria | null | undefined;
let configurado = false;

function cargarLibreria(): Libreria | null {
  if (libreria !== undefined) return libreria;
  try {
    libreria = require('@react-native-google-signin/google-signin') as Libreria;
  } catch {
    libreria = null; // Expo Go (o web): no existe el módulo nativo
  }
  return libreria;
}

function preparar(): Libreria {
  const lib = cargarLibreria();
  if (!lib) {
    throw new ErrorGoogle(
      'El botón de Google solo funciona en la app instalable, no en Expo Go. Usa el modo de prueba.',
    );
  }
  if (!WEB_CLIENT_ID) {
    throw new ErrorGoogle(
      'Falta configurar el acceso con Google (EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID).',
    );
  }
  if (!configurado) {
    // webClientId es lo que hace que Google entregue el idToken (su `aud` será este ID).
    lib.GoogleSignin.configure({ webClientId: WEB_CLIENT_ID });
    configurado = true;
  }
  return lib;
}

export async function obtenerIdTokenDeGoogle(): Promise<string> {
  const lib = preparar();
  const { GoogleSignin, isErrorWithCode, statusCodes } = lib;
  try {
    await GoogleSignin.hasPlayServices({ showPlayServicesUpdateDialog: true });
    const respuesta = await GoogleSignin.signIn();
    if (respuesta.type !== 'success') throw new GoogleCancelado();
    const idToken = respuesta.data.idToken;
    if (!idToken) {
      throw new ErrorGoogle(
        'Google no confirmó tu cuenta. Revisa el Web client ID de la app.',
      );
    }
    return idToken;
  } catch (e) {
    if (e instanceof GoogleCancelado || e instanceof ErrorGoogle) throw e;
    if (isErrorWithCode(e)) {
      switch (e.code) {
        case statusCodes.SIGN_IN_CANCELLED:
        case statusCodes.IN_PROGRESS: // ya hay un acceso abierto; no se duplica
          throw new GoogleCancelado();
        case statusCodes.PLAY_SERVICES_NOT_AVAILABLE:
          throw new ErrorGoogle('Actualiza los Servicios de Google Play e intenta de nuevo.');
        case '10': // DEVELOPER_ERROR: lo que Google tiene registrado no coincide con la app
          throw new ErrorGoogle(
            'Google rechazó la configuración de la app (DEVELOPER_ERROR). Revisa en Google Cloud el paquete ec.barb.app, la huella SHA-1 y el Web client ID.',
          );
        case '7': // NETWORK_ERROR
          throw new ErrorGoogle('Sin conexión con Google. Revisa tu internet.');
      }
    }
    throw new ErrorGoogle('No pudimos abrir el acceso con Google. Intenta de nuevo.');
  }
}

/**
 * Cierra también la cuenta de Google de este celular, para que la próxima vez salga el
 * selector de cuentas (y se pueda entrar con otra). Nunca falla: es un "por si acaso".
 */
export async function cerrarSesionDeGoogle(): Promise<void> {
  const lib = cargarLibreria();
  if (!lib || !configurado) return;
  try {
    await lib.GoogleSignin.signOut();
  } catch {
    // no hay nada que cerrar
  }
}
