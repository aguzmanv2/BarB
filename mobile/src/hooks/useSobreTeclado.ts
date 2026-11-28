import { useCallback, useEffect, useRef, useState, type ComponentRef } from 'react';
import {
  Keyboard,
  Platform,
  ScrollView,
  TextInput,
  View,
  type KeyboardEvent,
  type NativeScrollEvent,
  type NativeSyntheticEvent,
} from 'react-native';

/** Cuántas hojas (Modal) hay abiertas: mientras haya una, las pantallas de atrás ignoran el teclado. */
let hojasAbiertas = 0;

/**
 * En Android el teclado se dibuja ENCIMA de la app (y de un Modal) sin empujar nada. Devuelve `levantar` (cuánto tapa el
 * teclado, para usar de relleno inferior), las refs `raiz` y `lista`, y `alEnfocar`/`alDesplazar` para que el campo enfocado se vea.
 */
export function useSobreTeclado({ activo = true, esHoja = false }: { activo?: boolean; esHoja?: boolean } = {}) {
  const raiz = useRef<ComponentRef<typeof View>>(null);
  const lista = useRef<ComponentRef<typeof ScrollView>>(null);
  const desplazado = useRef(0);
  const [levantar, setLevantar] = useState(0);

  useEffect(() => {
    if (!esHoja || !activo) return;
    hojasAbiertas += 1;
    return () => {
      hojasAbiertas -= 1;
    };
  }, [esHoja, activo]);

  useEffect(() => {
    if (!activo) {
      setLevantar(0);
      desplazado.current = 0;
      return;
    }
    const mostrar = Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow';
    const ocultar = Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide';
    const alMostrar = Keyboard.addListener(mostrar, (e: KeyboardEvent) => {
      if (!esHoja && hojasAbiertas > 0) return;
      const { height, screenY } = e.endCoordinates;
      const ventana = raiz.current;
      if (!ventana || !Number.isFinite(screenY)) {
        setLevantar(height);
        return;
      }
      // Solape real entre el teclado y el fondo de esta vista (no depende de barras del sistema ni de pestañas).
      ventana.measureInWindow((_x, y, _w, h) => setLevantar(Math.max(0, Math.min(height, y + h - screenY))));
    });
    const alOcultar = Keyboard.addListener(ocultar, () => setLevantar(0));
    return () => {
      alMostrar.remove();
      alOcultar.remove();
    };
  }, [activo, esHoja]);

  /** Si el campo enfocado queda bajo el borde de la lista (o sobre el de arriba), la desplaza hasta verlo. */
  const verCampoEnfocado = useCallback(() => {
    const campo = TextInput.State.currentlyFocusedInput();
    const scroll = lista.current;
    if (!campo || !scroll) return;
    campo.measureInWindow((_x, campoY, _w, campoAlto) => {
      scroll.measureInWindow((_sx, listaY, _sw, listaAlto) => {
        const margen = 16;
        const sobra = campoY + campoAlto + margen - (listaY + listaAlto);
        const falta = listaY + margen - campoY;
        if (sobra > 0) scroll.scrollTo({ y: desplazado.current + sobra, animated: true });
        else if (falta > 0) scroll.scrollTo({ y: Math.max(0, desplazado.current - falta), animated: true });
      });
    });
  }, []);

  // La vista cambia de tamaño al abrir el teclado: se espera a que se acomode antes de medir.
  useEffect(() => {
    if (levantar <= 0) return;
    const t = setTimeout(verCampoEnfocado, 150);
    return () => clearTimeout(t);
  }, [levantar, verCampoEnfocado]);

  // Cambiar de campo con el teclado ya abierto no vuelve a disparar el evento del teclado.
  const alEnfocar = useCallback(() => {
    setTimeout(verCampoEnfocado, 150);
  }, [verCampoEnfocado]);

  const alDesplazar = useCallback((e: NativeSyntheticEvent<NativeScrollEvent>) => {
    desplazado.current = e.nativeEvent.contentOffset.y;
  }, []);

  return { raiz, lista, levantar, alEnfocar, alDesplazar };
}
