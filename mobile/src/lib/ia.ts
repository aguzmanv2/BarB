import type { IaEstado } from '@/api/tipos';

const CADA_MS = 3000;
const MAXIMO_MS = 9 * 60 * 1000; // el servidor da por fallida una generación a los 10 min; con reintentos puede tardar más de 6
const FALLOS_SEGUIDOS = 4;

const dormir = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/**
 * Consulta el estado de una generación cada 3 s hasta que deje de estar PENDIENTE y devuelve el último estado.
 * Aguanta cortes breves de internet (hasta 4 consultas fallidas seguidas) y avisa cada avance con `alAvanzar`.
 * `activo` devuelve false cuando la pantalla ya no está (se deja de consultar sin lanzar error).
 */
export async function esperarGeneracion(
  consultar: () => Promise<IaEstado>,
  alAvanzar: (e: IaEstado) => void,
  activo: () => boolean,
): Promise<IaEstado | null> {
  const inicio = Date.now();
  let fallos = 0;
  while (activo()) {
    await dormir(CADA_MS);
    if (!activo()) return null;
    try {
      const e = await consultar();
      fallos = 0;
      if (!activo()) return null;
      alAvanzar(e);
      if (e.estado !== 'PENDIENTE') return e;
    } catch (err) {
      if (++fallos >= FALLOS_SEGUIDOS) throw err;
    }
    if (Date.now() - inicio > MAXIMO_MS) throw new Error('La generación tardó demasiado. Inténtalo de nuevo.');
  }
  return null;
}

/** Mensaje para mostrar de cualquier error (los del servidor ya vienen en español). */
export function mensajeIA(e: unknown): string {
  return e instanceof Error && e.message ? e.message : 'Ocurrió un error inesperado.';
}
