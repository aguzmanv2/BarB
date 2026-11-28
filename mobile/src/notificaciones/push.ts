/**
 * Push del barbero y del cliente (Expo). Solo Android, y solo en la development build: Expo Go no trae el módulo nativo,
 * así que sin él todo queda en silencio y los avisos siguen llegando por la pantalla Avisos.
 */
import Constants from 'expo-constants';
import type * as Notificaciones from 'expo-notifications';
import { Platform } from 'react-native';
import { api } from '@/api/cliente';
import { borrar, guardar, leer } from '@/auth/almacen';

type Libreria = typeof Notificaciones;

const CLAVE_TOKEN = 'barb.push.token';
const CLAVE_ROL = 'barb.push.rol'; // de quién es el token guardado: decide a qué endpoint se da de baja

export type RolPush = 'barbero' | 'cliente';
const CANAL = 'citas'; // el mismo canal que el servidor pide en cada push

let libreria: Libreria | null | undefined;
let preparado = false;
let ultimaAtendida = '';

function cargarLibreria(): Libreria | null {
  if (libreria !== undefined) return libreria;
  try {
    libreria = Platform.OS === 'android' ? (require('expo-notifications') as Libreria) : null;
  } catch {
    libreria = null; // build vieja sin el módulo nativo, o Expo Go
  }
  return libreria;
}

/** Con la app abierta también se muestra el aviso, y el canal existe antes de pedir el permiso (Android 13+). */
async function preparar(lib: Libreria): Promise<void> {
  if (preparado) return;
  lib.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldPlaySound: true,
      shouldSetBadge: false,
    }),
  });
  await lib.setNotificationChannelAsync(CANAL, {
    name: 'Citas',
    importance: lib.AndroidImportance.HIGH,
    vibrationPattern: [0, 250, 250, 250], // sin `sound`: Android usa el sonido de notificación del sistema
  });
  preparado = true;
}

/** Pide el permiso, obtiene el token de Expo y lo deja registrado a nombre de quien entró. Nunca lanza. */
export async function registrarDispositivo(rol: RolPush): Promise<void> {
  const lib = cargarLibreria();
  if (!lib) return;
  try {
    await preparar(lib);
    let permiso = await lib.getPermissionsAsync();
    if (permiso.status !== 'granted' && permiso.canAskAgain) permiso = await lib.requestPermissionsAsync();
    if (permiso.status !== 'granted') return;
    const projectId = Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId;
    const { data: token } = await lib.getExpoPushTokenAsync(projectId ? { projectId } : undefined);
    await (rol === 'cliente' ? api.registrarDispositivoCliente(token) : api.registrarDispositivo(token));
    await guardar(CLAVE_TOKEN, token);
    await guardar(CLAVE_ROL, rol);
  } catch {
    // sin permiso, sin Google Play o sin internet: se reintenta la próxima vez que abra la app
  }
}

/** Al cerrar sesión: este celular deja de recibir los avisos de quien salió. Hay que llamarla antes de soltar el token de sesión. */
export async function quitarDispositivo(): Promise<void> {
  const token = await leer(CLAVE_TOKEN);
  if (!token) return;
  const rol = await leer(CLAVE_ROL);
  try {
    await (rol === 'cliente' ? api.quitarDispositivoCliente(token) : api.quitarDispositivo(token));
    await borrar(CLAVE_TOKEN);
    await borrar(CLAVE_ROL);
  } catch {
    // sin internet: queda registrado hasta que otra persona entre con este celular
  }
}

type Escucha = { alRecibir: () => void; alAbrir: () => void };

/** Avisa cuando llega un push con la app abierta y cuando la persona toca uno. Devuelve cómo dejar de escuchar. */
export function escucharNotificaciones({ alRecibir, alAbrir }: Escucha): () => void {
  const lib = cargarLibreria();
  if (!lib) return () => undefined;

  const abrir = (r: Notificaciones.NotificationResponse) => {
    const id = r.notification.request.identifier;
    if (r.actionIdentifier !== lib.DEFAULT_ACTION_IDENTIFIER || id === ultimaAtendida) return;
    ultimaAtendida = id;
    alAbrir();
  };

  const recibida = lib.addNotificationReceivedListener(() => alRecibir());
  const tocada = lib.addNotificationResponseReceivedListener(abrir);
  // Si la app estaba cerrada y la abrió el push, el toque ocurrió antes de escuchar.
  void lib
    .getLastNotificationResponseAsync()
    .then((r) => r && abrir(r))
    .catch(() => undefined);

  return () => {
    recibida.remove();
    tocada.remove();
  };
}
