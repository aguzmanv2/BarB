import { useEffect, useRef } from 'react';
import { AppState } from 'react-native';

/** Minutos sin actividad que vive la selfie. El servidor la borra por su cuenta con el mismo plazo (backend: MINUTOS_FOTO). */
export const MINUTOS_FOTO = 30;
const REVISAR_CADA_MS = 30_000;

/**
 * La selfie vive solo mientras dura el flujo: con foto `activa`, a los 30 minutos sin actividad llama a `alCaducar`
 * (cuenta también con la app cerrada). `reinicio` reinicia el plazo y `ocupado` lo pausa mientras se analiza o genera.
 */
export function useFotoEfimera(activa: boolean, ocupado: boolean, reinicio: unknown, alCaducar: () => void) {
  const vence = useRef(0);
  const ocupadoRef = useRef(ocupado);
  const caducarRef = useRef(alCaducar);
  ocupadoRef.current = ocupado;
  caducarRef.current = alCaducar;

  useEffect(() => {
    if (!activa) return;
    const plazo = MINUTOS_FOTO * 60_000;
    vence.current = Date.now() + plazo;
    const revisar = () => {
      if (Date.now() < vence.current) return;
      if (ocupadoRef.current) {
        vence.current = Date.now() + plazo;
        return;
      }
      caducarRef.current();
    };
    const reloj = setInterval(revisar, REVISAR_CADA_MS);
    const suscripcion = AppState.addEventListener('change', (estado) => {
      if (estado === 'active') revisar();
    });
    return () => {
      clearInterval(reloj);
      suscripcion.remove();
    };
  }, [activa, reinicio]);
}
