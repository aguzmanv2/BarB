import { Redirect } from 'expo-router';
import type { ReactNode } from 'react';
import { rutaInicial, useSesion } from '@/auth/Sesion';

/** Las pantallas del panel solo las ve el jefe; un barbero que llegue por error vuelve a su agenda. */
export function SoloJefe({ children }: { children: ReactNode }) {
  const { rol } = useSesion();
  if (rol !== 'jefe') return <Redirect href={rutaInicial(rol)} />;
  return <>{children}</>;
}
