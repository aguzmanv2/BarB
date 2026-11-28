// Todas las fechas "de calendario" se manejan como texto YYYY-MM-DD en la zona de la barbería.
// Se calculan en UTC para que el huso del teléfono no mueva el día.

const DIAS_CORTOS = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];
const DIAS_LARGOS = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado'];
const MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
const MESES_LARGOS = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
];

function aFecha(iso: string): Date {
  const [a, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(a, m - 1, d));
}

function aIso(f: Date): string {
  return f.toISOString().slice(0, 10);
}

export function sumarDias(iso: string, dias: number): string {
  const f = aFecha(iso);
  f.setUTCDate(f.getUTCDate() + dias);
  return aIso(f);
}

export function rangoDias(desde: string, cantidad: number): string[] {
  return Array.from({ length: cantidad }, (_, i) => sumarDias(desde, i));
}

export function diaSemana(iso: string): number {
  return aFecha(iso).getUTCDay();
}

export function numeroDia(iso: string): number {
  return aFecha(iso).getUTCDate();
}

export function diaCorto(iso: string): string {
  return DIAS_CORTOS[diaSemana(iso)];
}

/** "Vie 16 oct" */
export function fechaCorta(iso: string): string {
  const f = aFecha(iso);
  return `${DIAS_CORTOS[f.getUTCDay()]} ${f.getUTCDate()} ${MESES_CORTOS[f.getUTCMonth()]}`;
}

/** "Viernes 16 de octubre" */
export function fechaLarga(iso: string): string {
  const f = aFecha(iso);
  return `${DIAS_LARGOS[f.getUTCDay()]} ${f.getUTCDate()} de ${MESES_LARGOS[f.getUTCMonth()]}`;
}

export function mesAnio(iso: string): string {
  const f = aFecha(iso);
  const mes = MESES_LARGOS[f.getUTCMonth()];
  return `${mes[0].toUpperCase()}${mes.slice(1)} ${f.getUTCFullYear()}`;
}

/** "Hoy", "Mañana" o la fecha corta. */
export function fechaRelativa(iso: string, hoy: string): string {
  if (iso === hoy) return 'Hoy';
  if (iso === sumarDias(hoy, 1)) return 'Mañana';
  return fechaCorta(iso);
}

export function dinero(valor: string | number): string {
  const n = typeof valor === 'number' ? valor : Number(valor);
  return `$${(Number.isFinite(n) ? n : 0).toFixed(2)}`;
}

/** "$5" o "$5.50": sin decimales cuando son ceros, para que el rango se lea corto. */
export function dineroCorto(valor: string | number): string {
  const n = typeof valor === 'number' ? valor : Number(valor);
  const v = Number.isFinite(n) ? n : 0;
  return Number.isInteger(v) ? `$${v}` : `$${v.toFixed(2)}`;
}

/** Precio referencial: "$5 – $7". Si mínimo y máximo coinciden, un solo valor. */
export function rangoPrecio(min: string | number, max: string | number, porConfirmar = false): string {
  if (porConfirmar) return 'A confirmar';
  const a = Number(min);
  const b = Number(max);
  return a === b ? dineroCorto(a) : `${dineroCorto(a)} – ${dineroCorto(b)}`;
}

export function duracion(min: number): string {
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  const r = min % 60;
  return r ? `${h} h ${r} min` : `${h} h`;
}

/** Ecuador: acepta 0991234567 o 991234567 y devuelve solo los 9 dígitos locales. */
export function soloDigitosLocales(texto: string): string {
  let d = texto.replace(/\D/g, '');
  if (d.startsWith('593')) d = d.slice(3);
  if (d.startsWith('0')) d = d.slice(1);
  return d.slice(0, 9);
}

/** "99 123 4567" para mostrar mientras se escribe. */
export function formatearLocal(digitos: string): string {
  const a = digitos.slice(0, 2);
  const b = digitos.slice(2, 5);
  const c = digitos.slice(5, 9);
  return [a, b, c].filter(Boolean).join(' ');
}

export function esCorreoValido(texto: string): boolean {
  const t = texto.trim();
  return t.length <= 254 && /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(t);
}

/** Días de la semana según el servidor: 1 = lunes … 7 = domingo. */
export const NOMBRES_DIA = ['', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'];
