export type Rol = 'cliente' | 'barbero' | 'jefe';

export type Cliente = {
  id_cliente: string;
  telefono: string | null;
  correo: string | null;
  nombres: string | null;
  apellidos: string | null;
  foto_url: string | null;
};

export type Empleado = {
  id_empleado: string;
  nombres: string;
  apellidos: string;
  correo: string | null;
  rol: 'BARBERO' | 'JEFE';
};

export type Sesion = {
  token: string;
  rol: Rol;
  cliente: Cliente | null;
  empleado: Empleado | null;
};

/** Formas de entrar que el servidor tiene activas. */
export type Metodos = { google: boolean; dev: boolean };

export type Servicio = {
  id_servicio: string;
  nombre: string;
  descripcion: string | null;
  duracion_minutos: number;
  precio: string; // promedio del rango (lo que cuentan los reportes)
  precio_min: string; // el precio al público es referencial: de precio_min a precio_max
  precio_max: string;
  incluye_cabello: boolean;
  incluye_barba: boolean;
  personalizado: boolean;
  combo: boolean;
  incluye: string[]; // combo: nombres de los servicios que agrupa
  incluye_ids: string[]; // combo: ids de esos servicios
  ahorro: string | null; // combo: lo que ahorra el cliente frente a pedirlos sueltos
};

export type Estilo = {
  id_estilo: string;
  nombre: string;
  zona: 'CABELLO' | 'BARBA';
  imagen_url: string | null; // ruta relativa a la API (ver urlImagen)
};

export type Barbero = {
  id_empleado: string;
  nombres: string;
  apellidos: string;
  iniciales: string;
  dias_libres: string[]; // YYYY-MM-DD: días en que este barbero no atiende
};

export type Catalogo = {
  barberia: {
    nombre: string;
    zona_horaria: string;
    hoy: string; // YYYY-MM-DD en la zona de la barbería
    paso_grilla_minutos: number;
    dias_reserva_max: number;
  };
  servicios: Servicio[];
  estilos: Estilo[];
  barberos: Barbero[];
  dias_no_laborables: string[];
};

export type Horario = { inicio: string; hora: string; disponible: boolean };
export type Disponibilidad = { fecha: string; horarios: Horario[] };

export type EstadoCita = 'POR_ATENDER' | 'ATENDIDO' | 'NO_ASISTIO' | 'CANCELADA';

export type LineaServicio = {
  id_servicio: string;
  nombre: string;
  duracion_minutos: number;
  precio: string;
  precio_min: string;
  precio_max: string;
  es_extra?: boolean; // lo agregó el barbero durante la atención
  incluye?: string[]; // si la línea es un combo: los servicios que agrupa
  agregado?: string | null; // HH:MM en que lo agregó
};

export type Cita = {
  id_cita: string;
  estado: EstadoCita;
  para: string | null; // null = "Para ti"
  nota: string | null;
  id_servicio: string;
  servicio: string; // nombres unidos: "Corte + Barba"
  servicios: LineaServicio[];
  id_empleado: string;
  barbero: string;
  estilo: string | null;
  ia_descripcion: string | null;
  ia_estilo: string | null;
  estilo_imagen_url: string | null;
  precio: string; // promedio (o el precio confirmado en un servicio personalizado)
  precio_min: string; // rango referencial de toda la cita
  precio_max: string;
  duracion_minutos: number;
  inicio: string;
  fin: string;
  fecha_local: string; // YYYY-MM-DD
  hora_inicio: string; // HH:MM
  hora_fin: string;
  motivo_cancelacion: string | null;
  puede_modificar: boolean;
  personalizado: boolean;
  precio_por_confirmar: boolean;
  cancelada_por: 'CLIENTE' | 'EMPLEADO' | 'SISTEMA' | null;
};

/** Aviso al cliente: la barbería canceló su cita. */
export type AvisoCita = {
  id_cita: string;
  servicio: string;
  barbero: string;
  fecha_local: string;
  hora_inicio: string;
  mensaje: string;
  // para "Reagendar": se vuelve a armar la reserva con lo mismo
  id_servicio: string;
  ids_servicio: string[];
  id_empleado: string;
  barbero_disponible: boolean;
  para: string | null;
  nota: string | null;
  id_estilo: string | null;
};

export type NuevaCita = {
  ids_servicio: string[];
  id_empleado: string;
  inicio: string;
  alias_cliente?: string | null;
  id_estilo?: string | null;
  id_recomendacion_ia?: string | null;
  nota?: string | null;
};

// Personal (barbero / jefe)
/** El cobro es solo en efectivo (la app no procesa pagos). */
export type MetodoPago = 'EFECTIVO';

export type CitaPersonal = {
  id_cita: string;
  estado: EstadoCita;
  cliente: string;
  es_para_otro: boolean;
  contacto: string | null;
  nota: string | null;
  id_servicio: string;
  servicio: string;
  id_empleado: string;
  barbero: string;
  estilo: string | null;
  estilo_imagen_url: string | null;
  servicios: LineaServicio[];
  ia_descripcion: string | null;
  ia_estilo: string | null;
  ia_imagen_url: string | null;
  precio: string;
  precio_min: string;
  precio_max: string;
  precio_por_confirmar: boolean;
  personalizado: boolean;
  metodo_pago: MetodoPago | null;
  duracion_minutos: number;
  inicio: string;
  fin: string;
  fecha_local: string;
  hora_inicio: string;
  hora_fin: string;
  motivo_cancelacion: string | null;
  cancelada_por: 'CLIENTE' | 'EMPLEADO' | 'SISTEMA' | null;
  puede_cancelar: boolean;
  puede_atender: boolean;
  puede_no_asistio: boolean;
  puede_extra: boolean; // se pueden agregar extras (por atender, de hoy o antes, no personalizado)
  libre_minutos: number | null; // tiempo libre hasta la próxima cita o el fin del horario
  libre_hasta: string | null; // HH:MM de ese límite
  libre_tipo: 'CITA' | 'JORNADA' | null;
};

export type ExtraOpcion = {
  id_servicio: string;
  nombre: string;
  duracion_minutos: number;
  precio_min: string;
  precio_max: string;
  cabe: boolean;
};

export type Extras = {
  libre_minutos: number;
  libre_hasta: string | null;
  libre_tipo: 'CITA' | 'JORNADA' | null;
  opciones: ExtraOpcion[];
};

/** Aviso al cliente: el barbero agregó (o quitó) un servicio extra de su cita. */
export type AvisoExtra = {
  id_aviso: string;
  id_cita: string;
  tipo: 'EXTRA_AGREGADO' | 'EXTRA_QUITADO';
  servicio: string;
  duracion_minutos: number;
  precio_min: string;
  precio_max: string;
  barbero: string;
  fecha_local: string;
  hora_inicio: string;
  hora_fin: string;
  precio_cita_min: string;
  precio_cita_max: string;
};

export type Agenda = {
  fecha: string;
  es_hoy: boolean;
  id_empleado: string;
  barbero: string;
  cerrado: string | null;
  resumen: {
    total: number;
    por_atender: number;
    atendidas: number;
    no_asistio: number;
    canceladas: number;
    ingresos: string;
  };
  citas: CitaPersonal[];
};

export type AvisoPersonal = {
  id_notificacion: string;
  id_cita: string | null;
  tipo: 'NUEVA_CITA' | 'CITA_REPROGRAMADA' | 'CITA_CANCELADA';
  titulo: string;
  detalle: string | null;
  leida: boolean;
  fecha_creacion: string;
};

export type AvisosPersonal = { no_leidos: number; avisos: AvisoPersonal[] };

/** Aviso al cliente: la barbería le canceló una cita. */
export type NotificacionCliente = Omit<AvisoPersonal, 'tipo'> & {
  tipo: 'CITA_CANCELADA' | 'BARBERIA_CERRADA' | 'BARBERO_AUSENTE';
};

export type NotificacionesCliente = { no_leidos: number; avisos: NotificacionCliente[] };

// Jefe
export type Reporte = {
  desde: string;
  hasta: string;
  ingresos: string;
  ticket_promedio: string;
  citas: { por_atender: number; atendidas: number; no_asistio: number; canceladas: number };
  por_barbero: PorBarbero[];
  por_servicio: { servicio: string; cantidad: number; ingresos: string }[];
  por_dia: { fecha: string; atendidas: number; ingresos: string; laborable: boolean }[];
  por_hora: { hora: number; citas: number; atendidas: number; pendientes: number; ingresos: string }[];
  /** Una fila por mes (solo si el periodo abarca más de un mes: la vista "Todo el año"). */
  por_mes: PorMes[];
  /** Mapa de calor: citas por día de la semana (1 = lunes … 7 = domingo) y hora, como promedio por día de atención. */
  por_dia_hora: { dia: number; hora: number; citas: number; dias: number; promedio: string }[];
  /** Periodo contra el que se compara (el mes anterior, o el rango de igual largo justo antes). */
  anterior: { desde: string; hasta: string; ingresos: string; variacion_pct: number | null; por_dia: string[] } | null;
  /** Si el reporte es de un solo barbero, quién es. */
  id_empleado: string | null;
  barbero: string | null;
};

export type PorBarbero = {
  id_empleado: string;
  barbero: string;
  atendidas: number;
  no_asistio: number;
  canceladas: number;
  ingresos: string;
  ticket_promedio: string;
  variacion_pct: number | null; // contra el periodo anterior; null = no hay con qué comparar
  tendencia: string[]; // ingresos de las últimas 7 semanas (la última termina en `hasta`)
};

export type PorMes = {
  mes: string; // primer día del mes, YYYY-MM-DD
  atendidas: number;
  ingresos: string;
  variacion_pct: number | null;
  en_curso: boolean;
};

export type ReporteCita = {
  id_cita: string;
  fecha: string;
  hora_inicio: string;
  cliente: string;
  servicio: string;
  estado: EstadoCita;
  precio: string;
  barbero: string;
};

/** Tramo del día en que el cliente no puede reservar (esa persona ya tiene cita, o ya hay 3 a la vez). */
export type HoraBloqueada = { inicio: string; fin: string; motivo: 'persona' | 'tope' };

export type ServicioAdmin = {
  id_servicio: string;
  nombre: string;
  descripcion: string | null;
  duracion_minutos: number;
  precio: string; // promedio del rango
  precio_min: string;
  precio_max: string;
  incluye_cabello: boolean;
  incluye_barba: boolean;
  personalizado: boolean;
  combo: boolean;
  simulacion_ia: boolean; // se suma a la cita cuando el barbero genera cortes con IA
  incluye: string[];
  activo: boolean;
};

export type ServicioDatos = {
  nombre?: string;
  descripcion?: string | null;
  duracion_minutos?: number;
  precio_min?: number;
  precio_max?: number;
  incluye_cabello?: boolean;
  incluye_barba?: boolean;
  combo_de?: string[];
  simulacion_ia?: boolean;
  activo?: boolean;
};

export type EstiloAdmin = {
  id_estilo: string;
  nombre: string;
  zona: 'CABELLO' | 'BARBA';
  activo: boolean;
  tiene_imagen: boolean;
  imagen_url: string | null;
};

export type BarberoAdmin = {
  id_empleado: string;
  nombres: string;
  apellidos: string;
  correo: string | null;
  telefono: string | null;
  activo: boolean;
  retirado: boolean; // lo quitaron del equipo: entra a la app como cliente
  citas_pendientes: number;
  dias_trabaja: number[]; // 1 = lunes … 7 = domingo
};

export type BarberoDatos = { nombres?: string; apellidos?: string; correo?: string; telefono?: string | null };

export type CitaAfectada = {
  id_cita: string;
  id_empleado: string;
  barbero: string;
  cliente: string;
  servicio: string;
  fecha_local: string;
  hora_inicio: string;
};

export type BloqueHorario = { dia_semana: number; hora_inicio: string; hora_fin: string };
export type DiaEspecial = { fecha: string; motivo: string | null };
export type HorarioEspecial = {
  id_horario_especial: string;
  fecha: string;
  hora_inicio: string;
  hora_fin: string;
  motivo: string | null;
  id_empleado: string | null; // null = toda la barbería
  barbero: string | null;
};
export type HorarioEspecialDatos = {
  fecha: string;
  hora_inicio: string;
  hora_fin: string;
  id_empleado: string | null;
  motivo: string | null;
};
export type DescansoBarbero = { fecha: string; motivo: string | null; id_empleado: string; barbero: string };
/** Horas adicionales de un barbero para un solo día; hora_inicio/hora_fin ya son el turno resultante. */
export type HoraExtra = {
  id_hora_extra: string;
  fecha: string;
  minutos: number;
  posicion: 'FINAL' | 'INICIO';
  hora_inicio: string;
  hora_fin: string;
};
export type HorarioSemana = { dias: BloqueHorario[]; dias_libres: DiaEspecial[]; horas_extra: HoraExtra[] };

// Estilo IA
export type FormaRostro = 'OVALADO' | 'REDONDO' | 'CUADRADO' | 'CORAZON' | 'ALARGADO';
export type TipoCabello = 'LISO' | 'ONDULADO' | 'RIZADO' | 'CRESPO';
/** Textura del cabello (clasificación 1A–4C): 1 = liso, 2 = ondulado, 3 = rizado, 4 = afro (CRESPO en el servidor). */
export type TexturaCabello = '1A' | '1B' | '1C' | '2A' | '2B' | '2C' | '3A' | '3B' | '3C' | '4A' | '4B' | '4C';

export type Recomendacion = {
  id_recomendacion: string;
  /** Todas las que salieron de una misma generación comparten este id (las «últimas 3»). */
  id_analisis: string | null;
  favorita: boolean;
  id_estilo: string | null;
  nombre: string;
  descripcion: string | null;
  imagen_url: string | null;
  forma_rostro: FormaRostro | null;
  tipo_cabello: TipoCabello | null;
  textura_cabello: TexturaCabello | null;
  fecha: string;
  simulada: boolean;
  /** El corte ya se eligió pero su imagen aún se está generando. */
  pendiente: boolean;
  /** Rango referencial del corte de cabello; null si la barbería no tiene un servicio de corte activo. */
  precio_min: string | null;
  precio_max: string | null;
};

/** Selfie para analizar: JPEG en base64 (la app la achica antes de enviarla). */
export type FotoIA = { tipo: 'image/jpeg'; datos_base64: string };

/** Paso 1: lo que midió el modelo en la selfie. */
export type IaAnalisis = {
  id_analisis: string;
  forma_detectada: FormaRostro;
  calvo: boolean;
  cabeza_cortada: boolean;
  aviso: string | null;
};

/** Paso 2: el cabello que elige la persona. `forma_rostro` solo si corrige la que detectó el modelo. */
export type DatosIA = { id_analisis: string; tipo_cabello: TipoCabello; textura_cabello: TexturaCabello; forma_rostro?: FormaRostro };

/** Avance de una generación: los 3 cortes salen enseguida y cada imagen llega cuando está lista (≈1 min en total). */
export type IaEstado = {
  id_analisis: string;
  estado: 'PENDIENTE' | 'COMPLETADO' | 'ERROR';
  forma_rostro: FormaRostro | null;
  tipo_cabello: TipoCabello | null;
  textura_cabello: TexturaCabello | null;
  error: string | null;
  total: number;
  listas: number;
  recomendaciones: Recomendacion[];
};

/** Cuánto se cobra la simulación con IA (null = sin cobro); el barbero se lo dice al cliente antes de generar. */
export type IaInfo = { costo: { nombre: string; precio_min: string; precio_max: string } | null };

/** Lo que devuelve Estilo IA cuando lo genera el barbero para un cliente con cita hoy. */
export type IaBarbero = {
  analisis: IaEstado;
  extra_ia: LineaServicio | null; // la «Simulación de corte con IA» ya sumada a la cita
  extra_ia_nuevo: boolean; // false si ya estaba (se generó otra vez)
  cita: CitaPersonal;
};

// Resumen del barbero
export type ResumenCita = {
  id_cita: string;
  fecha_local: string;
  hora_inicio: string;
  cliente: string;
  servicio: string;
  precio: string;
  estado: EstadoCita;
};
export type ResumenBarbero = {
  desde: string;
  hasta: string;
  atendidas: number;
  no_asistio: number;
  canceladas: number;
  cobrado: string;
  por_dia: { fecha: string; atendidas: number }[];
  /** El mes pasado se ve hasta este día (primera semana del mes); null = no se ve. */
  mes_pasado_hasta: string | null;
};
export type ResumenDiaCitas = { fecha: string; total: number; monto: string; citas: ResumenCita[] };
export type ResumenCitas = { dias: ResumenDiaCitas[]; hay_mas: boolean };

// Jefe: agenda de todos y agendar una cita
export type AgendaJefe = {
  fecha: string;
  es_hoy: boolean;
  cerrado: string | null;
  resumen: Agenda['resumen'];
  barberos: { id_empleado: string; nombres: string; citas: number }[];
  citas: CitaPersonal[];
};
export type ServicioAgendar = Servicio & { categoria: string | null };
export type AgendarCatalogo = {
  barberia: Catalogo['barberia'];
  categorias: string[];
  servicios: ServicioAgendar[];
  barberos: Barbero[];
  dias_no_laborables: string[];
  estilos: Estilo[];
};
export type JefeCitaDatos = {
  ids_servicio: string[];
  id_empleado: string;
  inicio: string;
  cliente: string;
  telefono: string;
  id_estilo?: string | null;
};
