import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Pressable, ScrollView, type ScrollViewInstance, StyleSheet, View } from 'react-native';
import { api } from '@/api/cliente';
import type { BarberoAdmin, BloqueHorario, CitaAfectada } from '@/api/tipos';
import { FranjaDias } from '@/components/Agenda';
import { HojaAfectadas } from '@/components/Afectadas';
import { Hoja } from '@/components/Hoja';
import { HorasAdicionales, type Confirmar } from '@/components/HorasAdicionales';
import { SoloJefe } from '@/components/SoloJefe';
import { Avatar, Aviso, Boton, Campo, Cargando, Chip, ErrorReintentar, Etiqueta, Pantalla, Tarjeta, Texto, Titulo } from '@/components/ui';
import { mensajeError, useCarga } from '@/hooks/useCarga';
import { esCorreoValido, fechaLarga, NOMBRES_DIA, rangoDias } from '@/lib/fechas';
import { volver } from '@/lib/navegacion';
import { colores, fuentes, MARGEN, radios } from '@/theme';

export default function DetalleBarbero() {
  return (
    <SoloJefe>
      <Contenido />
    </SoloJefe>
  );
}

type Fila = { activo: boolean; ini: string; fin: string };
type Filas = Record<number, Fila>;

const HORA = /^([01]?\d|2[0-3]):[0-5]\d$/;
const normalizar = (t: string) => (HORA.test(t.trim()) ? t.trim().padStart(5, '0') : null);

function aFilas(dias: BloqueHorario[]): Filas {
  const f: Filas = {};
  for (let d = 1; d <= 7; d++) {
    const b = dias.find((x) => x.dia_semana === d);
    f[d] = { activo: !!b, ini: b?.hora_inicio ?? '09:00', fin: b?.hora_fin ?? '18:00' };
  }
  return f;
}

function aBloques(f: Filas): BloqueHorario[] | null {
  const salida: BloqueHorario[] = [];
  for (let d = 1; d <= 7; d++) {
    if (!f[d].activo) continue;
    const ini = normalizar(f[d].ini);
    const fin = normalizar(f[d].fin);
    if (!ini || !fin || fin <= ini) return null;
    salida.push({ dia_semana: d, hora_inicio: ini, hora_fin: fin });
  }
  return salida;
}

type Pendiente = Confirmar & { citas: CitaAfectada[] };

type Seccion = 'horario' | 'extra' | 'libres' | 'datos';
const SECCIONES: { valor: Seccion; texto: string }[] = [
  { valor: 'horario', texto: 'Horario semanal' },
  { valor: 'extra', texto: 'Horas adicionales' },
  { valor: 'libres', texto: 'Días libres' },
  { valor: 'datos', texto: 'Datos y estado' },
];

function Contenido() {
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const equipo = useCarga(() => api.equipo(), []);
  const horario = useCarga(() => api.horarioBarbero(id), [id]);
  const hoyCarga = useCarga(() => api.hoy(), []);
  const cerradosCarga = useCarga(() => api.diasCerrados(), []);
  const cerrados = useMemo(() => new Set((cerradosCarga.datos ?? []).map((c) => c.fecha)), [cerradosCarga.datos]);
  const barbero: BarberoAdmin | undefined = equipo.datos?.find((b) => b.id_empleado === id);

  const [seccion, setSeccion] = useState<Seccion>('horario');
  const [filas, setFilas] = useState<Filas | null>(null);
  const [original, setOriginal] = useState('');
  const [editar, setEditar] = useState(false);
  const [pendiente, setPendiente] = useState<Pendiente | null>(null);
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  useEffect(() => {
    if (horario.datos) {
      const f = aFilas(horario.datos.dias);
      setFilas(f);
      setOriginal(JSON.stringify(f));
    }
  }, [horario.datos]);

  async function recargarTodo() {
    await Promise.all([equipo.recargar(), horario.recargar()]);
  }

  /** Muestra las citas afectadas (si hay) y pide confirmar; si no hay, ejecuta directo. */
  async function conConfirmacion(p: Omit<Pendiente, 'citas'>, citas: CitaAfectada[], siempre = false) {
    if (citas.length === 0 && !siempre) {
      await correr(p.ejecutar, false);
      return;
    }
    setError(null);
    setPendiente({ ...p, citas });
  }

  async function correr(ejecutar: (c: boolean) => Promise<unknown>, cancelar: boolean) {
    setTrabajando(true);
    setError(null);
    try {
      const r = (await ejecutar(cancelar)) as { canceladas?: number } | undefined;
      setPendiente(null);
      setAviso(r?.canceladas ? `Listo. Se cancelaron ${r.canceladas} cita(s) y se avisó a los clientes.` : 'Listo, cambios guardados.');
      await recargarTodo();
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  async function preparar(accion: () => Promise<void>) {
    setTrabajando(true);
    setError(null);
    setAviso(null);
    try {
      await accion();
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  if (!barbero && equipo.cargando) return <Pantalla><Cargando /></Pantalla>;
  if (!barbero) {
    return (
      <Pantalla>
        <ErrorReintentar mensaje={equipo.error ?? 'No encontramos a ese barbero.'} onReintentar={equipo.recargar} />
        <Boton texto="Volver" variante="secundario" onPress={() => volver(router, '/equipo')} />
      </Pantalla>
    );
  }

  const bloques = filas ? aBloques(filas) : null;
  const cambio = filas ? JSON.stringify(filas) !== original : false;
  // Un barbero retirado solo muestra su estado: ya no tiene horario ni días libres que manejar.
  const vista: Seccion = barbero.retirado ? 'datos' : seccion;

  return (
    <Pantalla>
      <Pressable onPress={() => volver(router, '/equipo')} accessibilityRole="button" accessibilityLabel="Volver" style={estilos.volver}>
        <Ionicons name="chevron-back" size={20} color={colores.suave} />
        <Texto style={{ color: colores.suave }}>Equipo</Texto>
      </Pressable>

      <View style={estilos.cabecera}>
        <Avatar iniciales={(barbero.nombres[0] + barbero.apellidos[0]).toUpperCase()} tamano={56} />
        <View style={{ flex: 1, gap: 2 }}>
          <Titulo style={{ fontSize: 24, lineHeight: 30 }}>
            {barbero.nombres} {barbero.apellidos}
          </Titulo>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>{barbero.correo}</Texto>
        </View>
        {barbero.retirado ? <Chip texto="Retirado" color="gris" /> : !barbero.activo ? <Chip texto="Inactivo" color="gris" /> : null}
      </View>

      {aviso ? <Aviso tono="verde" texto={aviso} /> : null}
      {error && !pendiente ? <Aviso texto={error} /> : null}

      {barbero.retirado ? null : (
        <Carrusel valor={seccion} onCambio={setSeccion} puntos={{ extra: (horario.datos?.horas_extra.length ?? 0) > 0 }} />
      )}

      {/* Horario semanal */}
      {vista === 'horario' ? (
      <View style={{ gap: 10 }}>
        <Etiqueta>Horario de la semana</Etiqueta>
        {!filas ? (
          horario.error ? <ErrorReintentar mensaje={horario.error} onReintentar={horario.recargar} /> : <Cargando />
        ) : (
          <Tarjeta style={{ gap: 12 }}>
            {[1, 2, 3, 4, 5, 6, 7].map((d) => (
              <View key={d} style={estilos.diaFila}>
                <Pressable
                  onPress={() => setFilas({ ...filas, [d]: { ...filas[d], activo: !filas[d].activo } })}
                  accessibilityRole="checkbox"
                  accessibilityLabel={`Trabaja ${NOMBRES_DIA[d]}`}
                  accessibilityState={{ checked: filas[d].activo }}
                  style={estilos.diaNombre}
                >
                  <Ionicons name={filas[d].activo ? 'checkbox' : 'square-outline'} size={24} color={filas[d].activo ? colores.tinta : colores.suave} />
                  <Texto style={{ fontFamily: fuentes.textoMedio, width: 34 }}>{NOMBRES_DIA[d]}</Texto>
                </Pressable>
                {filas[d].activo ? (
                  <View style={estilos.horas}>
                    <TextoHora valor={filas[d].ini} onCambio={(t) => setFilas({ ...filas, [d]: { ...filas[d], ini: t } })} etiqueta={`Entrada ${NOMBRES_DIA[d]}`} />
                    <Texto style={{ color: colores.suave }}>a</Texto>
                    <TextoHora valor={filas[d].fin} onCambio={(t) => setFilas({ ...filas, [d]: { ...filas[d], fin: t } })} etiqueta={`Salida ${NOMBRES_DIA[d]}`} />
                  </View>
                ) : (
                  <Texto style={{ color: colores.tenue }}>Descansa</Texto>
                )}
              </View>
            ))}
            {filas && bloques === null ? (
              <Texto style={{ color: colores.rojo, fontSize: 13 }}>Usa formato 09:00. La salida debe ser después de la entrada.</Texto>
            ) : null}
            {bloques && bloques.length === 0 ? (
              <Texto style={{ color: colores.ambar, fontSize: 13 }}>Sin días de trabajo, no tendrá horarios para reservar.</Texto>
            ) : null}
            <Boton
              texto="Guardar horario"
              deshabilitado={!cambio || bloques === null || trabajando}
              cargando={trabajando && !pendiente}
              onPress={() =>
                preparar(async () => {
                  const nuevos = bloques!;
                  const citas = await api.horarioAfectadas(barbero.id_empleado, nuevos);
                  await conConfirmacion(
                    {
                      titulo: 'Cambio de horario',
                      mensaje: 'Quedarían fuera del nuevo horario.',
                      textoConfirmar: 'Guardar y cancelar esas citas',
                      ejecutar: (c) => api.guardarHorario(barbero.id_empleado, nuevos, c),
                    },
                    citas,
                  );
                })
              }
            />
          </Tarjeta>
        )}
      </View>
      ) : null}

      {/* Horas adicionales (un solo día) */}
      {vista === 'extra' ? (
        <HorasAdicionales
          barbero={barbero}
          hoy={hoyCarga.datos?.hoy ?? null}
          horario={horario.datos}
          cerrados={cerrados}
          trabajando={trabajando}
          preparar={preparar}
          conConfirmacion={conConfirmacion}
          onAgregado={async (mensaje) => {
            setAviso(mensaje);
            await recargarTodo();
          }}
        />
      ) : null}

      {/* Días libres */}
      {vista === 'libres' ? (
      <DiasLibres
        barbero={barbero}
        hoy={hoyCarga.datos?.hoy ?? null}
        libres={horario.datos?.dias_libres ?? []}
        trabajando={trabajando}
        preparar={preparar}
        conConfirmacion={conConfirmacion}
        onQuitar={(fecha) => preparar(async () => {
          await api.quitarDiaLibre(barbero.id_empleado, fecha);
          setAviso('Listo, ese día vuelve a estar disponible.');
          await recargarTodo();
        })}
      />
      ) : null}

      {/* Datos y estado */}
      {vista === 'datos' ? (
      <View style={{ gap: 10 }}>
        <Etiqueta>Datos</Etiqueta>
        <Tarjeta style={{ gap: 14 }}>
          <FilaDato etiqueta="Nombre" valor={`${barbero.nombres} ${barbero.apellidos}`} />
          <FilaDato etiqueta="Correo" valor={barbero.correo ?? '—'} />
          <View style={estilos.dato}>
            <Texto style={{ color: colores.suave }}>Estado</Texto>
            <Chip texto={barbero.retirado ? 'Retirado' : barbero.activo ? 'Activo' : 'Inactivo'} color={barbero.activo ? 'verde' : 'gris'} />
          </View>
          {barbero.retirado ? null : <Boton texto="Editar datos" variante="secundario" onPress={() => setEditar(true)} />}
        </Tarjeta>
      </View>
      ) : null}

      {/* Activar / desactivar */}
      {vista === 'datos' ? (
      <View style={{ gap: 10 }}>
        <Etiqueta>Estado</Etiqueta>
        {barbero.retirado ? (
          <Texto style={{ color: colores.suave, fontSize: 13.5, lineHeight: 19 }}>
            Ya no es barbero. Entra a la app como cliente. Su historial se conserva.
          </Texto>
        ) : barbero.activo ? (
          <Texto style={{ color: colores.suave, fontSize: 13.5, lineHeight: 19 }}>
            Queda oculto para los clientes y sin acceso a la app. Se puede reactivar.
          </Texto>
        ) : null}
        {barbero.retirado ? null : barbero.activo ? (
          <Boton
            texto="Desactivar barbero"
            variante="peligro"
            deshabilitado={trabajando}
            onPress={() =>
              preparar(async () => {
                const citas = await api.citasPendientesDe(barbero.id_empleado);
                await conConfirmacion(
                  {
                    titulo: `¿Desactivar a ${barbero.nombres}?`,
                    mensaje: 'Los clientes deberán elegir otro barbero y otro horario.',
                    sinCitas: 'Quedará oculto para los clientes y sin acceso a la app. Se puede reactivar.',
                    textoConfirmar: citas.length ? 'Desactivar y cancelar citas' : 'Desactivar',
                    ejecutar: (c) => api.desactivarBarbero(barbero.id_empleado, c),
                  },
                  citas,
                  true,
                );
              })
            }
          />
        ) : (
          <Boton
            texto="Reactivar barbero"
            deshabilitado={trabajando}
            onPress={() => preparar(async () => {
              await api.reactivarBarbero(barbero.id_empleado);
              setAviso('Listo, el barbero está activo otra vez.');
              await recargarTodo();
            })}
          />
        )}
        {barbero.retirado ? (
          <Boton
            texto="Volver a agregar"
            deshabilitado={trabajando}
            onPress={() => preparar(async () => {
              await api.reactivarBarbero(barbero.id_empleado);
              setAviso('Listo, el barbero volvió al equipo.');
              await recargarTodo();
            })}
          />
        ) : (
          <>
            <Texto style={{ color: colores.suave, fontSize: 13.5, lineHeight: 19 }}>
              Pasa a ser cliente. Su historial se conserva.
            </Texto>
            <Boton
              texto="Quitar como barbero"
              variante="peligro"
              deshabilitado={trabajando}
              onPress={() =>
                preparar(async () => {
                  const citas = await api.citasPendientesDe(barbero.id_empleado);
                  await conConfirmacion(
                    {
                      titulo: `¿Quitar a ${barbero.nombres} del equipo?`,
                      mensaje: 'Los clientes deberán elegir otro barbero y otro horario.',
                      sinCitas: 'Pasará a ser cliente. Su historial se conserva.',
                      textoConfirmar: citas.length ? 'Quitar y cancelar citas' : 'Quitar',
                      ejecutar: (c) => api.quitarBarbero(barbero.id_empleado, c),
                    },
                    citas,
                    true,
                  );
                })
              }
            />
          </>
        )}
      </View>
      ) : null}

      {barbero.retirado ? null : <Puntos valor={seccion} />}

      <HojaAfectadas
        citas={pendiente?.citas ?? null}
        titulo={pendiente?.titulo ?? ''}
        mensaje={pendiente?.mensaje ?? ''}
        sinCitas={pendiente?.sinCitas}
        textoConfirmar={pendiente?.textoConfirmar ?? ''}
        trabajando={trabajando}
        error={error}
        onConfirmar={() => pendiente && void correr(pendiente.ejecutar, pendiente.citas.length > 0)}
        onCerrar={() => setPendiente(null)}
      />

      <FormEditar
        barbero={editar ? barbero : null}
        onCerrar={() => setEditar(false)}
        onGuardado={async () => {
          setEditar(false);
          setAviso('Listo, datos guardados.');
          await equipo.recargar();
        }}
      />
    </Pantalla>
  );
}

/** Opciones del barbero en una fila que se desliza; la activa va en negro y un punto azul avisa que hay algo programado. */
function Carrusel({ valor, onCambio, puntos }: { valor: Seccion; onCambio: (s: Seccion) => void; puntos: Partial<Record<Seccion, boolean>> }) {
  const ref = useRef<ScrollViewInstance>(null);
  const posiciones = useRef<Partial<Record<Seccion, number>>>({});

  function elegir(s: Seccion) {
    onCambio(s);
    const x = posiciones.current[s];
    if (x !== undefined) ref.current?.scrollTo({ x: Math.max(0, x - 28), animated: true });
  }

  return (
    <ScrollView
      ref={ref}
      horizontal
      showsHorizontalScrollIndicator={false}
      style={{ marginHorizontal: -MARGEN, flexGrow: 0 }}
      contentContainerStyle={{ paddingHorizontal: MARGEN, gap: 8 }}
      accessibilityRole="tablist"
    >
      {SECCIONES.map((s) => {
        const activa = s.valor === valor;
        return (
          <Pressable
            key={s.valor}
            onLayout={(e) => {
              posiciones.current[s.valor] = e.nativeEvent.layout.x;
            }}
            onPress={() => elegir(s.valor)}
            accessibilityRole="tab"
            accessibilityState={{ selected: activa }}
            style={[estilos.pildora, activa && estilos.pildoraActiva]}
          >
            <Texto style={[estilos.pildoraTexto, activa && { color: '#fff', fontFamily: fuentes.textoSemi }]}>{s.texto}</Texto>
            {puntos[s.valor] ? <View style={[estilos.punto, activa && { backgroundColor: '#fff' }]} /> : null}
          </Pressable>
        );
      })}
    </ScrollView>
  );
}

function Puntos({ valor }: { valor: Seccion }) {
  return (
    <View style={estilos.puntos} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      {SECCIONES.map((s) => (
        <View key={s.valor} style={[estilos.puntoPagina, s.valor === valor && estilos.puntoPaginaActivo]} />
      ))}
    </View>
  );
}

function FilaDato({ etiqueta, valor }: { etiqueta: string; valor: string }) {
  return (
    <View style={estilos.dato}>
      <Texto style={{ color: colores.suave }}>{etiqueta}</Texto>
      <Texto style={{ fontFamily: fuentes.textoMedio, flexShrink: 1, textAlign: 'right' }}>{valor}</Texto>
    </View>
  );
}

function TextoHora({ valor, onCambio, etiqueta }: { valor: string; onCambio: (t: string) => void; etiqueta: string }) {
  return (
    <Campo
      value={valor}
      onChangeText={(t) => onCambio(t.replace(/[^\d:]/g, '').slice(0, 5))}
      keyboardType="numbers-and-punctuation"
      maxLength={5}
      accessibilityLabel={etiqueta}
      style={{ width: 78, textAlign: 'center', fontFamily: fuentes.monoMedio, minHeight: 44, paddingVertical: 8 }}
    />
  );
}

// Días libres
function DiasLibres({
  barbero,
  hoy,
  libres,
  trabajando,
  preparar,
  conConfirmacion,
  onQuitar,
}: {
  barbero: BarberoAdmin;
  hoy: string | null;
  libres: { fecha: string; motivo: string | null }[];
  trabajando: boolean;
  preparar: (a: () => Promise<void>) => Promise<void>;
  conConfirmacion: (p: Omit<Pendiente, 'citas'>, citas: CitaAfectada[]) => Promise<void>;
  onQuitar: (fecha: string) => void;
}) {
  const [fecha, setFecha] = useState<string | null>(null);
  const [motivo, setMotivo] = useState('');
  const dias = useMemo(() => (hoy ? rangoDias(hoy, 60) : []), [hoy]);
  const bloqueados = useMemo(() => new Set(libres.map((l) => l.fecha)), [libres]);

  return (
    <View style={{ gap: 10 }}>
      <Etiqueta>Días libres (descanso o vacaciones)</Etiqueta>
      <Tarjeta style={{ gap: 12 }}>
        {libres.length === 0 ? (
          <Texto style={{ color: colores.suave }}>No tiene días libres marcados.</Texto>
        ) : (
          libres.map((l) => (
            <View key={l.fecha} style={estilos.libre}>
              <View style={{ flex: 1 }}>
                <Texto style={{ fontFamily: fuentes.textoMedio }}>{fechaLarga(l.fecha)}</Texto>
                {l.motivo ? <Texto style={{ color: colores.suave, fontSize: 13 }}>{l.motivo}</Texto> : null}
              </View>
              <Boton texto="Quitar" variante="secundario" onPress={() => onQuitar(l.fecha)} deshabilitado={trabajando} style={{ minHeight: 40, paddingHorizontal: 14 }} />
            </View>
          ))
        )}
      </Tarjeta>
      {hoy ? (
        <>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>Elige el día que no atenderá:</Texto>
          <FranjaDias dias={dias} valor={fecha ?? ''} onCambio={setFecha} bloqueados={bloqueados} />
          <Campo etiqueta="Motivo (opcional)" value={motivo} onChangeText={setMotivo} maxLength={100} placeholder="Ej. Vacaciones" />
          <Boton
            texto={fecha ? `Marcar ${fechaLarga(fecha)} como libre` : 'Marcar día libre'}
            variante="secundario"
            deshabilitado={!fecha || trabajando}
            onPress={() =>
              preparar(async () => {
                const f = fecha!;
                const m = motivo.trim() || null;
                const citas = await api.diaLibreAfectadas(barbero.id_empleado, f);
                await conConfirmacion(
                  {
                    titulo: `${barbero.nombres} no atenderá ese día`,
                    mensaje: 'Los clientes deberán elegir otro barbero u otro horario.',
                    textoConfirmar: 'Marcar libre y cancelar citas',
                    ejecutar: async (c) => {
                      const r = await api.agregarDiaLibre(barbero.id_empleado, f, m, c);
                      setFecha(null);
                      setMotivo('');
                      return r;
                    },
                  },
                  citas,
                );
              })
            }
          />
        </>
      ) : null}
    </View>
  );
}

// Editar datos
function FormEditar({ barbero, onCerrar, onGuardado }: { barbero: BarberoAdmin | null; onCerrar: () => void; onGuardado: () => Promise<void> }) {
  const [nombres, setNombres] = useState('');
  const [apellidos, setApellidos] = useState('');
  const [correo, setCorreo] = useState('');
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setNombres(barbero?.nombres ?? '');
    setApellidos(barbero?.apellidos ?? '');
    setCorreo(barbero?.correo ?? '');
    setError(null);
  }, [barbero]);

  const valido = nombres.trim().length >= 2 && apellidos.trim().length >= 2 && esCorreoValido(correo);

  async function guardar() {
    if (!barbero) return;
    setTrabajando(true);
    setError(null);
    try {
      await api.editarBarbero(barbero.id_empleado, { nombres: nombres.trim(), apellidos: apellidos.trim(), correo: correo.trim() });
      await onGuardado();
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  return (
    <Hoja visible={!!barbero} titulo="Editar datos" onCerrar={() => !trabajando && onCerrar()}>
      <Campo etiqueta="Nombres" value={nombres} onChangeText={setNombres} maxLength={60} />
      <Campo etiqueta="Apellidos" value={apellidos} onChangeText={setApellidos} maxLength={60} />
      <Campo etiqueta="Correo de Google" value={correo} onChangeText={setCorreo} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} maxLength={254}
        error={correo.length > 0 && !esCorreoValido(correo) ? 'Escribe un correo válido.' : null} />
      {error ? <Aviso texto={error} /> : null}
      <Boton texto="Guardar" cargando={trabajando} deshabilitado={!valido} onPress={guardar} />
      <Boton texto="Cancelar" variante="texto" onPress={onCerrar} deshabilitado={trabajando} />
    </Hoja>
  );
}

const estilos = StyleSheet.create({
  volver: { flexDirection: 'row', alignItems: 'center', gap: 2, minHeight: 44, alignSelf: 'flex-start' },
  cabecera: { flexDirection: 'row', alignItems: 'center', gap: 14 },
  diaFila: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 48 },
  diaNombre: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  horas: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  libre: { flexDirection: 'row', alignItems: 'center', gap: 10, borderRadius: radios.m },
  pildora: {
    minHeight: 44,
    paddingHorizontal: 16,
    borderRadius: radios.pill,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  pildoraActiva: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  pildoraTexto: { fontFamily: fuentes.textoMedio, fontSize: 14 },
  punto: { width: 7, height: 7, borderRadius: 4, backgroundColor: colores.azul },
  puntos: { flexDirection: 'row', justifyContent: 'center', alignItems: 'center', gap: 6, paddingVertical: 4 },
  puntoPagina: { width: 6, height: 6, borderRadius: 3, backgroundColor: colores.lineaFuerte },
  puntoPaginaActivo: { width: 20, backgroundColor: colores.tinta },
  dato: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 12 },
});
