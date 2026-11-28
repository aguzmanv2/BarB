import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import type { Servicio } from '@/api/tipos';

/**
 * Estado de la reserva (pantalla Agendar). Cada vez que cambian los servicios, el barbero
 * o el día, se descarta la hora elegida porque ya no es válida.
 */
export type Reserva = {
  idsServicio: string[];
  idEstilo: string | null; // "Tipo de corte" del catálogo
  idRecomendacion: string | null; // o una recomendación de la IA (una u otra)
  idEmpleado: string | null;
  fecha: string | null;
  inicio: string | null; // ISO con zona
  hora: string | null; // "10:30"
  paraOtro: boolean;
  alias: string;
  nota: string;
};

const INICIAL: Reserva = {
  idsServicio: [],
  idEstilo: null,
  idRecomendacion: null,
  idEmpleado: null,
  fecha: null,
  inicio: null,
  hora: null,
  paraOtro: false,
  alias: '',
  nota: '',
};

type Valor = {
  r: Reserva;
  cambiar: (parcial: Partial<Reserva>) => void;
  /** Cambia algo que invalida la hora elegida. */
  cambiarYLimpiarHora: (parcial: Partial<Reserva>) => void;
  reiniciar: () => void;
};

const Contexto = createContext<Valor | null>(null);

export function ProveedorReserva({ children }: { children: ReactNode }) {
  const [r, setR] = useState<Reserva>(INICIAL);
  const cambiar = useCallback((p: Partial<Reserva>) => setR((x) => ({ ...x, ...p })), []);
  const cambiarYLimpiarHora = useCallback(
    (p: Partial<Reserva>) => setR((x) => ({ ...x, ...p, inicio: null, hora: null })),
    [],
  );
  const reiniciar = useCallback(() => setR(INICIAL), []);
  const valor = useMemo(() => ({ r, cambiar, cambiarYLimpiarHora, reiniciar }), [r, cambiar, cambiarYLimpiarHora, reiniciar]);
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>;
}

export function useReserva() {
  const v = useContext(Contexto);
  if (!v) throw new Error('useReserva debe usarse dentro de ProveedorReserva');
  return v;
}

export const MAX_SERVICIOS = 6;

/**
 * Por qué un servicio no se puede marcar ahora, o null si se puede. Es la misma regla del servidor:
 * un servicio no convive con un combo que lo incluye, ni dos combos con un servicio en común.
 * "Otro / personalizado" no se bloquea: al marcarlo reemplaza lo demás.
 */
export function motivoBloqueo(servicios: Servicio[], actuales: string[], s: Servicio): string | null {
  if (actuales.includes(s.id_servicio) || s.personalizado) return null;
  const elegidos = actuales
    .map((i) => servicios.find((x) => x.id_servicio === i))
    .filter((x): x is Servicio => !!x && !x.personalizado);
  if (s.combo) {
    const suelto = elegidos.find((e) => !e.combo && s.incluye_ids.includes(e.id_servicio));
    if (suelto) return `Incluye «${suelto.nombre}», que ya elegiste`;
    const otro = elegidos.find((e) => e.combo && e.incluye_ids.some((i) => s.incluye_ids.includes(i)));
    if (otro) {
      const comunId = otro.incluye_ids.find((i) => s.incluye_ids.includes(i));
      const comun = servicios.find((x) => x.id_servicio === comunId)?.nombre;
      return comun ? `Comparte «${comun}» con «${otro.nombre}»` : `Se cruza con «${otro.nombre}»`;
    }
  } else {
    const combo = elegidos.find((e) => e.combo && e.incluye_ids.includes(s.id_servicio));
    if (combo) return `Ya incluido en «${combo.nombre}»`;
  }
  if (elegidos.length >= MAX_SERVICIOS) return `Máximo ${MAX_SERVICIOS} servicios`;
  return null;
}

/** Marca o desmarca un servicio. Si está bloqueado (motivoBloqueo) no cambia nada. */
export function alternarServicio(servicios: Servicio[], actuales: string[], id: string): string[] {
  if (actuales.includes(id)) return actuales.filter((x) => x !== id);
  const nuevo = servicios.find((s) => s.id_servicio === id);
  if (!nuevo) return actuales;
  if (nuevo.personalizado) return [id];
  if (motivoBloqueo(servicios, actuales, nuevo)) return actuales;
  const sinPersonalizado = actuales.filter((x) => !servicios.find((y) => y.id_servicio === x)?.personalizado);
  return [...sinPersonalizado, id];
}

/** Si alguno de los servicios elegidos incluye corte de cabello. */
export function incluyeCabello(servicios: Servicio[], ids: string[]): boolean {
  return ids.some((i) => {
    const s = servicios.find((x) => x.id_servicio === i);
    return !!s && !s.personalizado && s.incluye_cabello;
  });
}

export type Totales = {
  minutos: number;
  precio: number; // promedio
  precioMin: number;
  precioMax: number;
  porConfirmar: boolean;
  cantidad: number;
  ahorro: number;
};

export function totales(servicios: Servicio[], ids: string[]): Totales {
  const elegidos = ids.map((i) => servicios.find((s) => s.id_servicio === i)).filter((s): s is Servicio => !!s);
  return {
    cantidad: elegidos.length,
    minutos: elegidos.reduce((t, s) => t + s.duracion_minutos, 0),
    precio: elegidos.reduce((t, s) => t + Number(s.precio), 0),
    precioMin: elegidos.reduce((t, s) => t + Number(s.precio_min), 0),
    precioMax: elegidos.reduce((t, s) => t + Number(s.precio_max), 0),
    porConfirmar: elegidos.some((s) => s.personalizado),
    ahorro: elegidos.reduce((t, s) => t + Number(s.ahorro ?? 0), 0),
  };
}

export function nombresServicios(servicios: Servicio[], ids: string[]): string {
  return ids.map((i) => servicios.find((s) => s.id_servicio === i)?.nombre).filter(Boolean).join(' + ');
}
