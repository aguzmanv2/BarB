import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useRouter } from 'expo-router';
import { api } from '@/api/cliente';
import { escucharNotificaciones, registrarDispositivo, type RolPush } from '@/notificaciones/push';

type Valor = { noLeidos: number; refrescar: () => Promise<void> };
const Contexto = createContext<Valor>({ noLeidos: 0, refrescar: async () => undefined });

const CADA_MS = 30_000;

/** Cuenta los avisos sin leer (del barbero o del cliente) y los revisa cada 30 s mientras la app está abierta. */
export function ProveedorAvisos({
  activo,
  rol = 'barbero',
  children,
}: {
  activo: boolean;
  rol?: RolPush;
  children: ReactNode;
}) {
  const [noLeidos, setNoLeidos] = useState(0);
  const router = useRouter();

  const refrescar = useCallback(async () => {
    if (!activo) return;
    try {
      const r = rol === 'cliente' ? await api.notificacionesCliente() : await api.avisosPersonal();
      setNoLeidos(r.no_leidos);
    } catch {
      // sin conexión: se conserva el número anterior
    }
  }, [activo, rol]);

  useEffect(() => {
    void refrescar();
    if (!activo) return;
    const t = setInterval(() => void refrescar(), CADA_MS);
    return () => clearInterval(t);
  }, [activo, refrescar]);

  useEffect(() => {
    if (!activo) return;
    void registrarDispositivo(rol);
    return escucharNotificaciones({
      alRecibir: () => void refrescar(),
      alAbrir: () => {
        void refrescar();
        router.navigate(rol === 'cliente' ? '/notificaciones' : '/avisos');
      },
    });
  }, [activo, rol, refrescar, router]);

  const valor = useMemo(() => ({ noLeidos, refrescar }), [noLeidos, refrescar]);
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}

export function useAvisos(): Valor {
  return useContext(Contexto);
}
