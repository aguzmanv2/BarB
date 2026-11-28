import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { alExpirar, api, fijarToken } from '@/api/cliente';
import type { Cliente, Empleado, Rol, Sesion } from '@/api/tipos';
import { quitarDispositivo } from '@/notificaciones/push';
import { borrar, guardar, leer } from './almacen';
import { cerrarSesionDeGoogle } from './google';

const CLAVE = 'barb.sesion.v2';

type Valor = {
  /** true mientras se lee la sesión guardada al abrir la app */
  cargando: boolean;
  token: string | null;
  rol: Rol | null;
  cliente: Cliente | null;
  empleado: Empleado | null;
  iniciar: (s: Sesion) => Promise<void>;
  actualizarCliente: (c: Cliente) => Promise<void>;
  cerrar: () => Promise<void>;
};

const Contexto = createContext<Valor | null>(null);

/** A dónde va cada rol al entrar. */
export function rutaInicial(rol: Rol | null): '/inicio' | '/agenda' | '/reportes' | '/bienvenida' {
  if (rol === 'cliente') return '/inicio';
  if (rol === 'barbero') return '/agenda';
  if (rol === 'jefe') return '/reportes';
  return '/bienvenida';
}

export function ProveedorSesion({ children }: { children: ReactNode }) {
  const [cargando, setCargando] = useState(true);
  const [sesion, setSesion] = useState<Sesion | null>(null);

  // Con la sesión vencida el servidor ya no atiende: ahí no se intenta quitar el celular de los avisos.
  const salir = useCallback(async (quitarAvisos: boolean) => {
    if (quitarAvisos) await quitarDispositivo(); // antes de soltar el token: la petición lo usa
    fijarToken(null);
    setSesion(null);
    await borrar(CLAVE);
    void cerrarSesionDeGoogle(); // para que la próxima vez salga el selector de cuentas
  }, []);

  const cerrar = useCallback(() => salir(true), [salir]);

  useEffect(() => {
    alExpirar(() => {
      void salir(false);
    });
    return () => alExpirar(null);
  }, [salir]);

  useEffect(() => {
    let vivo = true;
    (async () => {
      const crudo = await leer(CLAVE);
      if (crudo) {
        try {
          const s = JSON.parse(crudo) as Sesion;
          if (s?.token && s?.rol && (s.cliente || s.empleado)) {
            fijarToken(s.token);
            if (vivo) setSesion(s);
          } else {
            await borrar(CLAVE);
          }
        } catch {
          await borrar(CLAVE);
        }
      }
      if (vivo) setCargando(false);
    })();
    return () => {
      vivo = false;
    };
  }, []);

  const iniciar = useCallback(async (s: Sesion) => {
    fijarToken(s.token);
    setSesion(s);
    await guardar(CLAVE, JSON.stringify(s));
  }, []);

  const actualizarCliente = useCallback(async (c: Cliente) => {
    setSesion((prev) => {
      if (!prev) return prev;
      const nueva = { ...prev, cliente: c };
      void guardar(CLAVE, JSON.stringify(nueva));
      return nueva;
    });
  }, []);

  // Si el token guardado ya venció (o desactivaron al empleado), la llamada devuelve 401 y alExpirar cierra la sesión.
  useEffect(() => {
    if (!sesion) return;
    if (sesion.rol === 'cliente') api.perfil().then(actualizarCliente).catch(() => undefined);
    else api.personalYo().catch(() => undefined);
    // solo al restaurar / iniciar sesión
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sesion?.token]);

  const valor = useMemo<Valor>(
    () => ({
      cargando,
      token: sesion?.token ?? null,
      rol: sesion?.rol ?? null,
      cliente: sesion?.cliente ?? null,
      empleado: sesion?.empleado ?? null,
      iniciar,
      actualizarCliente,
      cerrar,
    }),
    [cargando, sesion, iniciar, actualizarCliente, cerrar],
  );

  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}

export function useSesion(): Valor {
  const v = useContext(Contexto);
  if (!v) throw new Error('useSesion debe usarse dentro de ProveedorSesion');
  return v;
}
