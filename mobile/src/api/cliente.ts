import { API_URL } from '@/config';
import type {
  Agenda,
  AgendaJefe,
  AgendarCatalogo,
  JefeCitaDatos,
  ResumenCitas,
  AvisoCita,
  AvisosPersonal,
  NotificacionesCliente,
  BarberoAdmin,
  BarberoDatos,
  BloqueHorario,
  Catalogo,
  CitaAfectada,
  DescansoBarbero,
  DiaEspecial,
  HorarioEspecial,
  HorarioEspecialDatos,
  EstiloAdmin,
  HorarioSemana,
  HoraBloqueada,
  HoraExtra,
  Reporte,
  ReporteCita,
  ResumenBarbero,
  ServicioAdmin,
  ServicioDatos,
  CitaPersonal,
  MetodoPago,
  Cita,
  Cliente,
  DatosIA,
  FotoIA,
  IaAnalisis,
  IaEstado,
  Disponibilidad,
  Recomendacion,
  AvisoExtra,
  Extras,
  IaBarbero,
  IaInfo,
  NuevaCita,
  Sesion,
  Empleado,
  Metodos,
} from './tipos';

export class ErrorApi extends Error {
  constructor(
    public estado: number,
    mensaje: string,
  ) {
    super(mensaje);
  }
}

let token: string | null = null;
let alExpirarSesion: (() => void) | null = null;

export function fijarToken(t: string | null) {
  token = t;
}
export function alExpirar(cb: (() => void) | null) {
  alExpirarSesion = cb;
}

type Query = Record<string, string | number | boolean | string[] | null | undefined>;

function aQuery(q?: Query): string {
  if (!q) return '';
  const partes = Object.entries(q)
    .filter(([, v]) => v !== undefined && v !== null)
    .flatMap(([k, v]) => (Array.isArray(v) ? v : [v]).map((x) => `${encodeURIComponent(k)}=${encodeURIComponent(String(x))}`));
  return partes.length ? `?${partes.join('&')}` : '';
}

/** FastAPI devuelve `detail` como texto o como lista de errores de validación. */
function mensajeDe(cuerpo: unknown, estado: number): string {
  const d = (cuerpo as { detail?: unknown } | null)?.detail;
  if (typeof d === 'string') return d;
  if (Array.isArray(d) && d.length) return 'Revisa los datos ingresados.';
  if (estado >= 500) return 'Algo salió mal de nuestro lado. Intenta de nuevo.';
  return 'No pudimos completar la acción.';
}

async function pedir<T>(
  metodo: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE',
  ruta: string,
  opciones: { cuerpo?: unknown; query?: Query; esperaMs?: number } = {},
): Promise<T> {
  const controlador = new AbortController();
  const corte = setTimeout(() => controlador.abort(), opciones.esperaMs ?? 20000);
  let res: Response;
  try {
    res = await fetch(`${API_URL}${ruta}${aQuery(opciones.query)}`, {
      method: metodo,
      signal: controlador.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: opciones.cuerpo === undefined ? undefined : JSON.stringify(opciones.cuerpo),
    });
  } catch {
    throw new ErrorApi(0, 'No pudimos conectar. Revisa tu internet e intenta de nuevo.');
  } finally {
    clearTimeout(corte);
  }

  const texto = await res.text();
  let json: unknown = null;
  try {
    json = texto ? JSON.parse(texto) : null;
  } catch {
    json = null;
  }
  if (!res.ok) {
    if (res.status === 401 && token && alExpirarSesion) alExpirarSesion();
    throw new ErrorApi(res.status, mensajeDe(json, res.status));
  }
  return json as T;
}

export const api = {
  metodos: () => pedir<Metodos>('GET', '/auth/metodos'),
  entrarGoogle: (idToken: string) => pedir<Sesion>('POST', '/auth/google', { cuerpo: { id_token: idToken } }),
  /** Solo si el servidor tiene AUTH_DEV activo (desarrollo). */
  entrarDev: (correo: string, nombres?: string) =>
    pedir<Sesion>('POST', '/auth/dev', { cuerpo: { correo, nombres: nombres || undefined } }),

  perfil: () => pedir<Cliente>('GET', '/me'),
  personalYo: () => pedir<Empleado>('GET', '/personal/yo'),
  /** Solo se actualizan los campos que vienen en el objeto. `telefono: ''` lo quita. */
  editarPerfil: (cambios: { nombres?: string | null; apellidos?: string | null; telefono?: string | null }) =>
    pedir<Cliente>('PATCH', '/me', { cuerpo: cambios }),

  catalogo: () => pedir<Catalogo>('GET', '/catalogo'),
  disponibilidad: (p: { id_empleado: string; ids_servicio: string[]; fecha: string; excluir_cita?: string }) =>
    pedir<Disponibilidad>('GET', '/disponibilidad', { query: p }),

  misCitas: (tab: 'proximas' | 'historial') => pedir<Cita[]>('GET', '/citas', { query: { tab } }),
  cita: (id: string) => pedir<Cita>('GET', `/citas/${id}`),
  crearCita: (datos: NuevaCita) => pedir<Cita>('POST', '/citas', { cuerpo: datos }),
  reprogramar: (id: string, datos: { inicio: string; id_empleado?: string }) =>
    pedir<Cita>('POST', `/citas/${id}/reprogramar`, { cuerpo: datos }),
  cancelar: (id: string, motivo: string | null) =>
    pedir<Cita>('POST', `/citas/${id}/cancelar`, { cuerpo: { motivo } }),
  /** Citas que la barbería canceló hace poco (para invitar a reservar de nuevo). */
  avisosCliente: () => pedir<AvisoCita[]>('GET', '/citas/avisos'),
  /** Servicios que el barbero agregó (o quitó) de sus citas, aún sin leer. */
  avisosExtra: () => pedir<AvisoExtra[]>('GET', '/citas/avisos-extra'),
  leerAvisoExtra: (id: string) => pedir<null>('POST', `/citas/avisos-extra/${id}/leer`),
  notificacionesCliente: () => pedir<NotificacionesCliente>('GET', '/notificaciones'),
  leerNotificacionesCliente: () => pedir<null>('POST', '/notificaciones/leer'),
  registrarDispositivoCliente: (token: string) =>
    pedir<null>('POST', '/notificaciones/dispositivo', { cuerpo: { token } }),
  quitarDispositivoCliente: (token: string) =>
    pedir<null>('POST', '/notificaciones/dispositivo/quitar', { cuerpo: { token }, esperaMs: 4000 }),

  /** Paso 1: la selfie. La primera vez el servidor descarga el modelo, por eso se espera más. */
  analizarIA: (foto: FotoIA) => pedir<IaAnalisis>('POST', '/ia/analisis', { cuerpo: foto, esperaMs: 120000 }),
  /** Paso 2: el cabello. Responde enseguida; las imágenes se generan después (ver `estadoIA`). */
  generarIA: (d: DatosIA) => pedir<IaEstado>('POST', '/ia/generar', { cuerpo: d, esperaMs: 40000 }),
  estadoIA: (idAnalisis: string) => pedir<IaEstado>('GET', `/ia/analisis/${idAnalisis}`),
  /** La «X»: borra tu selfie del servidor (las imágenes que ya generaste se quedan en tu galería). */
  quitarFotoIA: () => pedir<null>('DELETE', '/ia/foto'),
  recomendaciones: () => pedir<Recomendacion[]>('GET', '/ia/recomendaciones'),
  marcarFavorita: (id: string, favorita: boolean) =>
    pedir<Recomendacion>('PUT', `/ia/recomendaciones/${id}/favorita`, { cuerpo: { favorita } }),
  /** Horas del día en que no puede reservar (para esa persona, o por el tope de 3 a la vez). */
  horasBloqueadas: (p: { fecha: string; para?: string | null; excluir_cita?: string }) =>
    pedir<HoraBloqueada[]>('GET', '/citas/horas-bloqueadas', { query: p }),

  // Zona del personal
  agenda: (fecha?: string, idEmpleado?: string) =>
    pedir<Agenda>('GET', '/personal/agenda', { query: { fecha, id_empleado: idEmpleado } }),
  /** El cobro es en efectivo. `precio` debe caer dentro del rango sumado de la cita. */
  atender: (id: string, precio?: number) =>
    pedir<CitaPersonal>('POST', `/personal/citas/${id}/atender`, {
      cuerpo: { metodo_pago: 'EFECTIVO' satisfies MetodoPago, ...(precio === undefined ? {} : { precio }) },
    }),
  citaPersonal: (id: string) => pedir<CitaPersonal>('GET', `/personal/citas/${id}`),
  extrasDisponibles: (id: string) => pedir<Extras>('GET', `/personal/citas/${id}/extras`),
  agregarExtra: (id: string, idServicio: string) =>
    pedir<CitaPersonal>('POST', `/personal/citas/${id}/extras`, { cuerpo: { id_servicio: idServicio } }),
  quitarExtra: (id: string, idServicio: string) =>
    pedir<CitaPersonal>('DELETE', `/personal/citas/${id}/extras/${idServicio}`),
  iaInfo: () => pedir<IaInfo>('GET', '/personal/ia/info'),
  analizarIABarbero: (d: FotoIA & { id_cita: string; consentimiento: boolean }) =>
    pedir<IaAnalisis>('POST', '/personal/ia/analisis', { cuerpo: d, esperaMs: 120000 }),
  generarIABarbero: (d: DatosIA & { id_cita: string }) =>
    pedir<IaBarbero>('POST', '/personal/ia/generar', { cuerpo: d, esperaMs: 40000 }),
  /** La «X» del barbero: borra la foto que tomó del cliente de esa cita (las imágenes generadas se quedan). */
  quitarFotoIABarbero: (idCita: string) => pedir<null>('DELETE', `/personal/citas/${idCita}/ia/foto`),
  estadoIABarbero: (idCita: string, idAnalisis: string) =>
    pedir<IaEstado>('GET', `/personal/citas/${idCita}/ia/${idAnalisis}`),
  guardarPropuesta: (idCita: string, idRecomendacion: string) =>
    pedir<CitaPersonal>('POST', `/personal/citas/${idCita}/propuesta`, { cuerpo: { id_recomendacion: idRecomendacion } }),
  noAsistio: (id: string) => pedir<CitaPersonal>('POST', `/personal/citas/${id}/no-asistio`),
  cancelarComoPersonal: (id: string) => pedir<CitaPersonal>('POST', `/personal/citas/${id}/cancelar`),
  resumenBarbero: (desde: string, hasta: string) =>
    pedir<ResumenBarbero>('GET', '/personal/resumen', { query: { desde, hasta } }),
  /** «Mis citas»: las de un estado, agrupadas por día (de a 5 días; `saltar` = días ya mostrados). */
  resumenCitas: (p: { desde: string; hasta: string; estado: string; saltar: number }) =>
    pedir<ResumenCitas>('GET', '/personal/resumen/citas', { query: p }),
  avisosPersonal: () => pedir<AvisosPersonal>('GET', '/personal/avisos'),
  leerAvisosPersonal: () => pedir<null>('POST', '/personal/avisos/leer'),
  registrarDispositivo: (token: string) => pedir<null>('POST', '/personal/dispositivo', { cuerpo: { token } }),
  quitarDispositivo: (token: string) =>
    pedir<null>('POST', '/personal/dispositivo/quitar', { cuerpo: { token }, esperaMs: 4000 }),

  // Zona del jefe
  hoy: () => pedir<{ hoy: string }>('GET', '/jefe/hoy'),
  /** Agenda de un día de todos los barberos. */
  agendaJefe: (fecha?: string) => pedir<AgendaJefe>('GET', '/jefe/agenda', { query: { fecha } }),
  agendarCatalogo: () => pedir<AgendarCatalogo>('GET', '/jefe/agendar/catalogo'),
  agendarDisponibilidad: (p: { id_empleado: string; ids_servicio: string[]; fecha: string }) =>
    pedir<Disponibilidad>('GET', '/jefe/agendar/disponibilidad', { query: p }),
  agendarCita: (d: JefeCitaDatos) => pedir<CitaPersonal>('POST', '/jefe/citas', { cuerpo: d }),
  reporte: (desde?: string, hasta?: string, idEmpleado?: string | null) =>
    pedir<Reporte>('GET', '/jefe/reportes', { query: { desde, hasta, id_empleado: idEmpleado } }),
  reporteCitas: (desde: string, hasta: string, idEmpleado?: string | null) =>
    pedir<ReporteCita[]>('GET', '/jefe/reportes/citas', { query: { desde, hasta, id_empleado: idEmpleado } }),

  serviciosAdmin: () => pedir<ServicioAdmin[]>('GET', '/jefe/servicios'),
  crearServicio: (d: Required<Pick<ServicioDatos, 'nombre' | 'precio_min' | 'precio_max'>> & ServicioDatos) =>
    pedir<ServicioAdmin>('POST', '/jefe/servicios', { cuerpo: d }),
  editarServicio: (id: string, d: ServicioDatos) => pedir<ServicioAdmin>('PATCH', `/jefe/servicios/${id}`, { cuerpo: d }),

  estilosAdmin: () => pedir<EstiloAdmin[]>('GET', '/jefe/estilos'),
  crearEstilo: (nombre: string, zona: 'CABELLO' | 'BARBA') =>
    pedir<EstiloAdmin>('POST', '/jefe/estilos', { cuerpo: { nombre, zona } }),
  editarEstilo: (id: string, d: { nombre?: string; zona?: 'CABELLO' | 'BARBA'; activo?: boolean }) =>
    pedir<EstiloAdmin>('PATCH', `/jefe/estilos/${id}`, { cuerpo: d }),
  subirImagenEstilo: (id: string, tipo: 'image/jpeg' | 'image/png' | 'image/webp', datosBase64: string) =>
    pedir<EstiloAdmin>('PUT', `/jefe/estilos/${id}/imagen`, { cuerpo: { tipo, datos_base64: datosBase64 } }),
  quitarImagenEstilo: (id: string) => pedir<EstiloAdmin>('DELETE', `/jefe/estilos/${id}/imagen`),

  equipo: () => pedir<BarberoAdmin[]>('GET', '/jefe/equipo'),
  crearBarbero: (d: Required<Pick<BarberoDatos, 'nombres' | 'apellidos' | 'correo'>> & BarberoDatos) =>
    pedir<BarberoAdmin>('POST', '/jefe/equipo', { cuerpo: d }),
  editarBarbero: (id: string, d: BarberoDatos) => pedir<BarberoAdmin>('PATCH', `/jefe/equipo/${id}`, { cuerpo: d }),
  citasPendientesDe: (id: string) => pedir<CitaAfectada[]>('GET', `/jefe/equipo/${id}/pendientes`),
  desactivarBarbero: (id: string, cancelarCitas: boolean) =>
    pedir<{ canceladas: number }>('POST', `/jefe/equipo/${id}/desactivar`, { cuerpo: { cancelar_citas: cancelarCitas } }),
  quitarBarbero: (id: string, cancelarCitas: boolean) =>
    pedir<{ canceladas: number }>('POST', `/jefe/equipo/${id}/quitar`, { cuerpo: { cancelar_citas: cancelarCitas } }),
  reactivarBarbero: (id: string) => pedir<BarberoAdmin>('POST', `/jefe/equipo/${id}/reactivar`),

  horarioBarbero: (id: string) => pedir<HorarioSemana>('GET', `/jefe/equipo/${id}/horario`),
  horarioAfectadas: (id: string, dias: BloqueHorario[]) =>
    pedir<CitaAfectada[]>('POST', `/jefe/equipo/${id}/horario/afectadas`, { cuerpo: { dias } }),
  guardarHorario: (id: string, dias: BloqueHorario[], cancelarAfectadas: boolean) =>
    pedir<{ canceladas: number }>('PUT', `/jefe/equipo/${id}/horario`, {
      cuerpo: { dias, cancelar_afectadas: cancelarAfectadas },
    }),
  diaLibreAfectadas: (id: string, fecha: string) =>
    pedir<CitaAfectada[]>('GET', `/jefe/equipo/${id}/dias-libres/afectadas`, { query: { fecha } }),
  agregarDiaLibre: (id: string, fecha: string, motivo: string | null, cancelarAfectadas: boolean) =>
    pedir<{ canceladas: number }>('POST', `/jefe/equipo/${id}/dias-libres`, {
      cuerpo: { fecha, motivo, cancelar_afectadas: cancelarAfectadas },
    }),
  quitarDiaLibre: (id: string, fecha: string) => pedir<null>('DELETE', `/jefe/equipo/${id}/dias-libres/${fecha}`),
  agregarHoraExtra: (id: string, fecha: string, minutos: number, posicion: 'FINAL' | 'INICIO') =>
    pedir<HoraExtra>('POST', `/jefe/equipo/${id}/horas-extra`, { cuerpo: { fecha, minutos, posicion } }),
  horaExtraQuitarAfectadas: (id: string, idHoraExtra: string) =>
    pedir<CitaAfectada[]>('GET', `/jefe/equipo/${id}/horas-extra/${idHoraExtra}/afectadas`),
  quitarHoraExtra: (id: string, idHoraExtra: string, cancelarAfectadas: boolean) =>
    pedir<{ canceladas: number }>('DELETE', `/jefe/equipo/${id}/horas-extra/${idHoraExtra}`, {
      query: { cancelar_afectadas: cancelarAfectadas ? 'true' : 'false' },
    }),

  diasCerrados: () => pedir<DiaEspecial[]>('GET', '/jefe/dias-cerrados'),
  cierreAfectadas: (fecha: string) => pedir<CitaAfectada[]>('GET', '/jefe/dias-cerrados/afectadas', { query: { fecha } }),
  cerrarDia: (fecha: string, motivo: string | null, cancelarAfectadas: boolean) =>
    pedir<{ canceladas: number }>('POST', '/jefe/dias-cerrados', {
      cuerpo: { fecha, motivo, cancelar_afectadas: cancelarAfectadas },
    }),
  abrirDia: (fecha: string) => pedir<null>('DELETE', `/jefe/dias-cerrados/${fecha}`),

  diasLibresTodos: () => pedir<DescansoBarbero[]>('GET', '/jefe/dias-libres'),
  horariosEspeciales: () => pedir<HorarioEspecial[]>('GET', '/jefe/horarios-especiales'),
  especialAfectadas: (d: HorarioEspecialDatos) =>
    pedir<CitaAfectada[]>('POST', '/jefe/horarios-especiales/afectadas', { cuerpo: d }),
  crearEspecial: (d: HorarioEspecialDatos, cancelarAfectadas: boolean) =>
    pedir<{ canceladas: number }>('POST', '/jefe/horarios-especiales', {
      cuerpo: { ...d, cancelar_afectadas: cancelarAfectadas },
    }),
  quitarEspecialAfectadas: (id: string) =>
    pedir<CitaAfectada[]>('GET', `/jefe/horarios-especiales/${id}/afectadas`),
  quitarEspecial: (id: string, cancelarAfectadas: boolean) =>
    pedir<{ canceladas: number }>('DELETE', `/jefe/horarios-especiales/${id}`, {
      query: { cancelar_afectadas: cancelarAfectadas ? 'true' : 'false' },
    }),
};

/** Las fotos de estilos vienen como ruta relativa; aquí se completa con la dirección del servidor. */
export function urlImagen(ruta: string | null | undefined): string | null {
  return ruta ? `${API_URL}${ruta}` : null;
}
