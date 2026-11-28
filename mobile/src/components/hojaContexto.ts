import { createContext, useContext } from 'react';

/**
 * La `Hoja` la provee y los campos de texto (`Campo`) la llaman al enfocarse:
 * así la hoja desplaza su contenido para que el campo no quede bajo el teclado.
 * Fuera de una hoja vale null y no pasa nada.
 */
export const ContextoHoja = createContext<(() => void) | null>(null);

export function useAlEnfocarEnHoja(): (() => void) | null {
  return useContext(ContextoHoja);
}
