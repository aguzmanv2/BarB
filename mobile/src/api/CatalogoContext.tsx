import { createContext, useContext, type ReactNode } from 'react';
import { useCarga } from '@/hooks/useCarga';
import { Cargando, ErrorReintentar } from '@/components/ui';
import { api } from './cliente';
import type { Catalogo } from './tipos';

const Contexto = createContext<{ catalogo: Catalogo; recargar: () => void } | null>(null);

/** Carga el catálogo una vez y lo comparte con todas las pantallas del cliente. */
export function ProveedorCatalogo({ children }: { children: ReactNode }) {
  const { datos, error, cargando, recargar } = useCarga(() => api.catalogo(), []);
  if (!datos) {
    return cargando ? (
      <Cargando texto="Cargando la barbería…" />
    ) : (
      <ErrorReintentar mensaje={error ?? 'Intenta de nuevo.'} onReintentar={recargar} />
    );
  }
  return <Contexto.Provider value={{ catalogo: datos, recargar }}>{children}</Contexto.Provider>;
}

export function useCatalogo() {
  const v = useContext(Contexto);
  if (!v) throw new Error('useCatalogo debe usarse dentro de ProveedorCatalogo');
  return v;
}
