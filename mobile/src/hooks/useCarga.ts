import { useCallback, useEffect, useRef, useState } from 'react';
import { ErrorApi } from '@/api/cliente';

export function mensajeError(e: unknown): string {
  if (e instanceof ErrorApi) return e.message;
  return 'Ocurrió un error inesperado.';
}

/**
 * Carga datos al montar y cada vez que cambian `deps`.
 * Ignora respuestas viejas si el usuario cambió de día/barbero mientras tanto.
 */
export function useCarga<T>(fn: (() => Promise<T>) | null, deps: unknown[]) {
  const [datos, setDatos] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [cargando, setCargando] = useState(fn !== null);
  const turno = useRef(0);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const cargar = useCallback(async () => {
    const f = fnRef.current;
    const mio = ++turno.current;
    if (!f) {
      setCargando(false);
      return;
    }
    setCargando(true);
    setError(null);
    try {
      const r = await f();
      if (mio === turno.current) setDatos(r);
    } catch (e) {
      if (mio === turno.current) {
        setDatos(null);
        setError(mensajeError(e));
      }
    } finally {
      if (mio === turno.current) setCargando(false);
    }
  }, []);

  useEffect(() => {
    void cargar();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { datos, error, cargando, recargar: cargar };
}
