import { Ionicons } from '@expo/vector-icons';
import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { api } from '@/api/cliente';
import type { CitaPersonal, ExtraOpcion, Extras } from '@/api/tipos';
import { DetalleEstilo } from '@/components/DetalleEstilo';
import { FotoEstilo } from '@/components/Foto';
import { Hoja } from '@/components/Hoja';
import { ListaServicios, hayLista } from '@/components/ListaServicios';
import { Aviso, Boton, Campo, Cargando, Chip, Etiqueta, FilaBotones, Texto } from '@/components/ui';
import { mensajeError } from '@/hooks/useCarga';
import { dinero, duracion, rangoPrecio } from '@/lib/fechas';
import { colores, fuentes, radios } from '@/theme';

const ESTADOS_TEXTO: Record<CitaPersonal['estado'], { texto: string; color: 'ambar' | 'verde' | 'rojo' | 'gris' }> = {
  POR_ATENDER: { texto: 'Por atender', color: 'ambar' },
  ATENDIDO: { texto: 'Atendido', color: 'verde' },
  NO_ASISTIO: { texto: 'No asistió', color: 'rojo' },
  CANCELADA: { texto: 'Cancelada', color: 'gris' },
};

const MSG_CANCELA = 'Tu barbero no está disponible. Elige otro barbero u otro horario.';
const MSG_CANCELA_JEFE = 'La barbería canceló tu cita. Elige otro barbero u otro horario.';

type Modo = 'detalle' | 'extras' | 'sin-tiempo' | 'mas' | 'cobro' | 'no-asistio' | 'cancelar';

/** Convierte "12,5" o "12.50" en número (0 o más, máx. 2 decimales); null si no es un monto válido. */
function leerMonto(texto: string): number | null {
  const t = texto.trim().replace(',', '.');
  if (!/^\d{1,4}(\.\d{1,2})?$/.test(t)) return null;
  return Number(t);
}

/** Texto de cuánto tiempo le queda al barbero para sumar servicios a esta cita. */
function textoLibre(c: Pick<CitaPersonal, 'libre_minutos' | 'libre_hasta' | 'libre_tipo'>): string | null {
  if (c.libre_minutos === null || !c.libre_hasta) return null;
  const hasta = c.libre_tipo === 'CITA' ? 'tu próxima cita' : 'el fin de tu horario';
  return `Libre hasta ${hasta} (${c.libre_hasta}): ${duracion(c.libre_minutos)}`;
}

/** Ventana de una cita del barbero: detalle, extras, cobro en efectivo (dentro del rango sumado), «no asistió» y cancelar, todo cambiando de modo. */
export function HojaCita({
  cita,
  onCerrar,
  onCambio,
  onActualizada,
  esJefe = false,
}: {
  cita: CitaPersonal | null;
  onCerrar: () => void;
  /** La cita cambió de estado (atendida, cancelada…): se cierra la ventana y se recarga la agenda. */
  onCambio: () => Promise<void>;
  /** La cita sigue abierta pero cambió (extra agregado o quitado): se actualiza lo que se ve. */
  onActualizada: (c: CitaPersonal) => void;
  /** El jefe ve todo el detalle y puede cancelar; atender, cobrar y agregar extras lo hace el barbero. */
  esJefe?: boolean;
}) {
  const [modo, setModo] = useState<Modo>('detalle');
  const [monto, setMonto] = useState('');
  const [extras, setExtras] = useState<Extras | null>(null);
  const [cargandoExtras, setCargandoExtras] = useState(false);
  const [elegido, setElegido] = useState<string | null>(null);
  const [sinTiempo, setSinTiempo] = useState<ExtraOpcion | null>(null);
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Foto del corte ampliada (el barbero la toca en el detalle para verla completa).
  const [ampliada, setAmpliada] = useState<{ nombre: string; imagen: string | null; descripcion?: string | null; ia: boolean } | null>(null);

  const id = cita?.id_cita;
  const necesitaDetalle = !esJefe && !!cita?.puede_extra && cita.libre_minutos === null;

  // Cada vez que se abre otra cita, se empieza de cero.
  useEffect(() => {
    setModo('detalle');
    setMonto('');
    setExtras(null);
    setElegido(null);
    setSinTiempo(null);
    setError(null);
    setAmpliada(null);
  }, [id]);

  // La agenda no trae el tiempo libre: se pide el detalle de la cita al abrirla.
  useEffect(() => {
    if (!id || !necesitaDetalle) return;
    let vivo = true;
    api
      .citaPersonal(id)
      .then((c) => vivo && onActualizada(c))
      .catch(() => undefined); // sin el dato, solo falta el aviso de tiempo libre
    return () => {
      vivo = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, necesitaDetalle]);

  async function ejecutar(accion: () => Promise<unknown>) {
    setTrabajando(true);
    setError(null);
    try {
      await accion();
      await onCambio();
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  async function abrirExtras() {
    if (!cita) return;
    setModo('extras');
    setElegido(null);
    setError(null);
    setCargandoExtras(true);
    try {
      setExtras(await api.extrasDisponibles(cita.id_cita));
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setCargandoExtras(false);
    }
  }

  async function agregar() {
    if (!cita || !elegido) return;
    setTrabajando(true);
    setError(null);
    try {
      onActualizada(await api.agregarExtra(cita.id_cita, elegido));
      setModo('detalle');
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  async function quitar(idServicio: string) {
    if (!cita) return;
    setTrabajando(true);
    setError(null);
    try {
      onActualizada(await api.quitarExtra(cita.id_cita, idServicio));
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  function tocarOpcion(o: ExtraOpcion) {
    if (!o.cabe) {
      setSinTiempo(o);
      setModo('sin-tiempo');
    } else {
      setElegido(o.id_servicio === elegido ? null : o.id_servicio);
    }
  }

  const montoNumero = leerMonto(monto);
  const min = cita ? Number(cita.precio_min) : 0;
  const max = cita ? Number(cita.precio_max) : 0;
  const personalizado = !!cita?.precio_por_confirmar;
  const fueraDeRango = !personalizado && montoNumero !== null && (montoNumero < min || montoNumero > max);
  const montoInvalido = personalizado ? montoNumero === null || montoNumero <= 0 : montoNumero === null || fueraDeRango;
  const errorMonto =
    monto.length === 0
      ? null
      : montoNumero === null
        ? 'Ingresa un monto válido, por ejemplo 8.50.'
        : fueraDeRango
          ? `El monto debe estar entre ${dinero(min)} y ${dinero(max)}.`
          : null;

  const titulo =
    modo === 'extras'
      ? 'Servicio extra'
      : modo === 'sin-tiempo'
        ? 'No alcanza el tiempo'
        : modo === 'mas'
          ? 'Opciones'
          : modo === 'cobro'
            ? 'Cobro en efectivo'
            : modo === 'cancelar'
              ? '¿Cancelar esta cita?'
              : modo === 'no-asistio'
                ? '¿No asistió?'
                : 'Detalle de la cita';

  const opcionElegida = extras?.opciones.find((o) => o.id_servicio === elegido);
  const pie =
    modo === 'extras' ? (
      <>
        {error ? <Aviso texto={error} /> : null}
        <Boton
          texto={
            opcionElegida
              ? `Agregar · +${duracion(opcionElegida.duracion_minutos)} · +${rangoPrecio(opcionElegida.precio_min, opcionElegida.precio_max)}`
              : 'Elige un servicio'
          }
          deshabilitado={!opcionElegida}
          cargando={trabajando}
          onPress={agregar}
        />
        <Boton texto="Volver" variante="texto" onPress={() => setModo('detalle')} deshabilitado={trabajando} />
      </>
    ) : undefined;

  const extrasDeLaCita = cita?.servicios.filter((s) => s.es_extra) ?? [];
  const libre = cita ? textoLibre(cita) : null;
  const detalleListo = !!cita && cita.estado === 'POR_ATENDER' && !esJefe;

  return (
    <>
    <Hoja visible={!!cita && !ampliada} titulo={titulo} onCerrar={() => !trabajando && onCerrar()} pie={pie}>
      {cita ? (
        <>
          {modo !== 'extras' && modo !== 'sin-tiempo' && modo !== 'mas' ? (
            <View style={{ gap: 2 }}>
              <Texto style={{ fontFamily: fuentes.serif, fontSize: 22 }}>{cita.cliente}</Texto>
              {/* En el detalle con lista, los servicios y el horario salen más abajo, dentro de la lista. */}
              {modo === 'detalle' && hayLista(cita.servicios) ? null : (
                <Texto style={{ color: colores.suave }}>
                  {cita.servicio} · {cita.hora_inicio} – {cita.hora_fin}
                </Texto>
              )}
              {esJefe ? (
                <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 }}>
                  <Etiqueta>Barbero</Etiqueta>
                  <Texto style={{ fontFamily: fuentes.textoSemi }}>{cita.barbero}</Texto>
                  <Chip texto={ESTADOS_TEXTO[cita.estado].texto} color={ESTADOS_TEXTO[cita.estado].color} />
                </View>
              ) : null}
            </View>
          ) : null}

          {modo === 'detalle' ? (
            <>
              {cita.es_para_otro ? <Chip texto="Para otra persona" color="celeste" /> : null}
              {cita.contacto ? <Fila titulo="Contacto" valor={cita.contacto} /> : null}
              <ListaServicios lineas={cita.servicios} minutos={cita.duracion_minutos} horario={`${cita.hora_inicio} – ${cita.hora_fin}`} />
              {cita.estilo ? (
                <View style={{ gap: 6 }}>
                  <Etiqueta>Tipo de corte</Etiqueta>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
                    <FotoAmpliable
                      ruta={cita.estilo_imagen_url}
                      nombre={cita.estilo}
                      onAmpliar={() => setAmpliada({ nombre: cita.estilo!, imagen: cita.estilo_imagen_url, ia: false })}
                    />
                    <Texto style={{ flex: 1, fontFamily: fuentes.textoMedio }}>{cita.estilo}</Texto>
                  </View>
                </View>
              ) : null}
              {cita.ia_estilo ? (
                <View style={{ gap: 6 }}>
                  <Etiqueta>Recomendación IA</Etiqueta>
                  <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
                    <FotoAmpliable
                      ruta={cita.ia_imagen_url}
                      nombre={cita.ia_estilo}
                      onAmpliar={() =>
                        setAmpliada({ nombre: cita.ia_estilo!, imagen: cita.ia_imagen_url, descripcion: cita.ia_descripcion, ia: true })
                      }
                    />
                    <View style={{ flex: 1, gap: 2 }}>
                      <Texto style={{ fontFamily: fuentes.textoMedio }}>{cita.ia_estilo}</Texto>
                      {cita.ia_descripcion ? <Texto style={{ color: colores.suave, fontSize: 13 }}>{cita.ia_descripcion}</Texto> : null}
                      {!cita.ia_imagen_url ? <Texto style={{ color: colores.tenue, fontSize: 12 }}>Este estilo aún no tiene foto.</Texto> : null}
                    </View>
                  </View>
                </View>
              ) : null}
              {cita.nota ? <Fila titulo={cita.personalizado ? 'Lo que quiere' : 'Nota'} valor={cita.nota} /> : null}
              {cita.estado === 'ATENDIDO' ? (
                <Fila titulo="Cobrado en efectivo" valor={dinero(cita.precio)} />
              ) : (
                <Fila titulo="Precio referencial" valor={rangoPrecio(cita.precio_min, cita.precio_max, cita.precio_por_confirmar)} />
              )}
              {cita.motivo_cancelacion ? <Fila titulo="Cancelada" valor={cita.motivo_cancelacion} /> : null}

              {extrasDeLaCita.length > 0 ? (
                <View style={{ gap: 8 }}>
                  <Etiqueta>Servicios extra</Etiqueta>
                  {extrasDeLaCita.map((s) => (
                    <View key={s.id_servicio} style={estilos.extra}>
                      <View style={{ flex: 1, gap: 2 }}>
                        <Texto style={{ fontFamily: fuentes.serif, fontSize: 16 }}>{s.nombre}</Texto>
                        <Texto style={{ color: colores.suave, fontSize: 12.5 }}>
                          {s.duracion_minutos > 0 ? `+${duracion(s.duracion_minutos)} · ` : ''}
                          {rangoPrecio(s.precio_min, s.precio_max)}
                          {s.agregado ? ` · agregado ${s.agregado}` : ''}
                        </Texto>
                      </View>
                      {detalleListo ? (
                        <Pressable
                          onPress={() => void quitar(s.id_servicio)}
                          disabled={trabajando}
                          accessibilityRole="button"
                          accessibilityLabel={`Quitar ${s.nombre}`}
                          hitSlop={8}
                        >
                          <Texto style={{ color: colores.azul, fontFamily: fuentes.textoMedio }}>Quitar</Texto>
                        </Pressable>
                      ) : null}
                    </View>
                  ))}
                </View>
              ) : null}

              {error ? <Aviso texto={error} /> : null}
              {!esJefe && cita.puede_atender ? <Boton texto="Marcar atendido" onPress={() => {
                setMonto(personalizado ? '' : Number(cita.precio).toFixed(2));
                setError(null);
                setModo('cobro');
              }} /> : null}
              {!esJefe && cita.puede_extra ? (
                <>
                  <Boton texto="+ Servicio extra" variante="secundario" onPress={() => void abrirExtras()} deshabilitado={trabajando} />
                  {libre ? <Texto style={estilos.nota}>{libre}</Texto> : null}
                </>
              ) : null}
              {!esJefe && !cita.puede_atender && detalleListo ? (
                <Texto style={{ color: colores.suave, fontSize: 13 }}>Podrás marcarla como atendida el día de la cita.</Texto>
              ) : null}
              {esJefe ? (
                <>
                  {cita.puede_cancelar ? (
                    <Boton texto="Cancelar cita" variante="peligro" onPress={() => { setError(null); setModo('cancelar'); }} />
                  ) : null}
                  <Boton texto="Cerrar" variante="texto" onPress={onCerrar} style={{ minHeight: 44 }} />
                </>
              ) : (
                <FilaBotones anchoMinimo={110}>
                  {cita.puede_no_asistio || cita.puede_cancelar ? (
                    <Boton texto="Opciones" variante="secundario" onPress={() => setModo('mas')} style={{ minHeight: 44 }} />
                  ) : null}
                  <Boton texto="Cerrar" variante="texto" onPress={onCerrar} style={{ minHeight: 44 }} />
                </FilaBotones>
              )}
            </>
          ) : null}

          {modo === 'extras' ? (
            <>
              {libre ? <Aviso tono="ambar" texto={libre} /> : null}
              {cargandoExtras ? <Cargando /> : null}
              {extras && extras.opciones.length === 0 ? (
                <Texto style={{ color: colores.suave }}>
                  No hay más servicios para agregar. El jefe puede crearlos en Servicios.
                </Texto>
              ) : null}
              {extras?.opciones.map((o) => (
                <FilaExtra key={o.id_servicio} o={o} elegido={o.id_servicio === elegido} onPress={() => tocarOpcion(o)} />
              ))}
              {extras && extras.opciones.length > 0 ? (
                <Texto style={estilos.nota}>Solo servicios del catálogo que aún no están en la cita.</Texto>
              ) : null}
              {!extras && !cargandoExtras && error ? <Aviso texto={error} /> : null}
            </>
          ) : null}

          {modo === 'sin-tiempo' && sinTiempo ? (
            <>
              <Aviso
                tono="ambar"
                texto={`${
                  cita.libre_tipo === 'CITA' ? `Tienes otra cita a las ${cita.libre_hasta}.` : `Tu horario termina a las ${cita.libre_hasta}.`
                } ${sinTiempo.nombre} dura ${duracion(sinTiempo.duracion_minutos)} y te quedan ${duracion(cita.libre_minutos ?? 0)}.\n\nPídele al cliente que agende ese servicio en otro horario.`}
              />
              <Boton texto="Entendido" onPress={() => setModo('extras')} />
            </>
          ) : null}

          {modo === 'mas' ? (
            <>
              <Texto style={{ color: colores.suave }}>
                {cita.cliente} · {cita.hora_inicio}
              </Texto>
              {cita.puede_no_asistio ? (
                <Boton texto={`No asistió (desde las ${cita.hora_inicio})`} variante="secundario" onPress={() => setModo('no-asistio')} />
              ) : null}
              {cita.puede_cancelar ? <Boton texto="Cancelar cita" variante="peligro" onPress={() => setModo('cancelar')} /> : null}
              <Boton texto="Volver" variante="texto" onPress={() => setModo('detalle')} />
            </>
          ) : null}

          {modo === 'cobro' ? (
            <>
              <View style={estilos.resumen}>
                {cita.servicios.map((s) => (
                  <View key={s.id_servicio} style={estilos.lineaResumen}>
                    <Texto style={{ flex: 1 }}>
                      {s.nombre} {s.es_extra ? <Chip texto="extra" color="celeste" /> : null}
                    </Texto>
                    <Texto style={{ color: colores.suave }}>{personalizado ? 'A confirmar' : rangoPrecio(s.precio_min, s.precio_max)}</Texto>
                  </View>
                ))}
                {!personalizado ? (
                  <>
                    <View style={estilos.separador} />
                    <View style={estilos.lineaResumen}>
                      <Texto style={{ fontFamily: fuentes.textoSemi }}>Rango de la cita</Texto>
                      <Texto style={{ fontFamily: fuentes.textoSemi }}>{rangoPrecio(cita.precio_min, cita.precio_max)}</Texto>
                    </View>
                  </>
                ) : null}
              </View>
              <Campo
                etiqueta={personalizado ? 'Precio final del servicio ($)' : 'Monto cobrado ($)'}
                value={monto}
                onChangeText={setMonto}
                placeholder="Ej. 8.50"
                keyboardType="decimal-pad"
                maxLength={7}
                error={errorMonto}
                accessibilityLabel="Monto cobrado"
              />
              {!personalizado ? (
                <>
                  {!errorMonto ? (
                    <Texto style={estilos.nota}>
                      Elige un valor entre {dinero(min)} y {dinero(max)} (el rango de esta cita).
                    </Texto>
                  ) : null}
                  <View style={estilos.atajos}>
                    {[
                      { t: `Mín ${dinero(min)}`, v: min },
                      { t: `Prom. ${dinero(cita.precio)}`, v: Number(cita.precio) },
                      { t: `Máx ${dinero(max)}`, v: max },
                    ].map((a) => (
                      <Pressable
                        key={a.t}
                        onPress={() => setMonto(a.v.toFixed(2))}
                        accessibilityRole="button"
                        style={[estilos.atajo, montoNumero === a.v && estilos.atajoOn]}
                      >
                        <Texto style={{ fontSize: 13.5, color: montoNumero === a.v ? '#fff' : colores.tinta }}>{a.t}</Texto>
                      </Pressable>
                    ))}
                  </View>
                </>
              ) : null}
              <View style={{ flexDirection: 'row' }}>
                <Chip texto="Pago solo en efectivo" color="verde" />
              </View>
              {error ? <Aviso texto={error} /> : null}
              <Boton
                texto="Confirmar atención"
                cargando={trabajando}
                deshabilitado={montoInvalido}
                onPress={() => ejecutar(() => api.atender(cita.id_cita, montoNumero ?? undefined))}
              />
              <Boton texto="Volver" variante="texto" onPress={() => setModo('detalle')} deshabilitado={trabajando} />
            </>
          ) : null}

          {modo === 'no-asistio' ? (
            <>
              <Texto style={{ color: colores.suave }}>Se registrará como “No asistió”.</Texto>
              {error ? <Aviso texto={error} /> : null}
              <Boton texto="Sí, no asistió" variante="peligro" cargando={trabajando} onPress={() => ejecutar(() => api.noAsistio(cita.id_cita))} />
              <Boton texto="Volver" variante="secundario" onPress={() => setModo('mas')} deshabilitado={trabajando} />
            </>
          ) : null}

          {modo === 'cancelar' ? (
            <>
              <Texto style={{ color: colores.suave }}>Se avisará al cliente con este mensaje:</Texto>
              <Aviso tono="ambar" texto={esJefe ? MSG_CANCELA_JEFE : MSG_CANCELA} />
              {error ? <Aviso texto={error} /> : null}
              <Boton texto="Sí, cancelar cita" variante="peligro" cargando={trabajando} onPress={() => ejecutar(() => api.cancelarComoPersonal(cita.id_cita))} />
              <Boton texto="Mantener cita" variante="secundario" onPress={() => setModo(esJefe ? 'detalle' : 'mas')} deshabilitado={trabajando} />
            </>
          ) : null}
        </>
      ) : null}
    </Hoja>
    <DetalleEstilo
      visible={!!cita && !!ampliada}
      onCerrar={() => setAmpliada(null)}
      nombre={ampliada?.nombre ?? ''}
      imagen={ampliada?.imagen}
      descripcion={ampliada?.descripcion}
      ia={ampliada?.ia}
      grande
    >
      <Boton texto="Volver a la cita" onPress={() => setAmpliada(null)} />
    </DetalleEstilo>
    </>
  );
}

/** Foto del corte en la ficha de la cita: vertical y completa; al tocarla se abre grande. */
function FotoAmpliable({ ruta, nombre, onAmpliar }: { ruta: string | null; nombre: string; onAmpliar: () => void }) {
  return (
    <Pressable onPress={onAmpliar} accessibilityRole="button" accessibilityLabel={`Ver grande: ${nombre}`} hitSlop={6}>
      <FotoEstilo ruta={ruta} tamano={96} retrato />
      {ruta ? (
        <View style={estilos.ampliar}>
          <Ionicons name="expand-outline" size={14} color="#fff" />
        </View>
      ) : null}
    </Pressable>
  );
}

function FilaExtra({ o, elegido, onPress }: { o: ExtraOpcion; elegido: boolean; onPress: () => void }) {
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityState={{ selected: elegido, disabled: !o.cabe }}
      accessibilityLabel={`${o.nombre}, ${duracion(o.duracion_minutos)}, ${rangoPrecio(o.precio_min, o.precio_max)}${o.cabe ? '' : ', no cabe en tu tiempo libre'}`}
      style={[estilos.opcion, elegido && estilos.opcionOn, !o.cabe && estilos.opcionOff]}
    >
      <View style={{ flex: 1, gap: 2 }}>
        <Texto style={{ fontFamily: fuentes.serif, fontSize: 17, color: o.cabe ? colores.tinta : colores.tenue }}>{o.nombre}</Texto>
        <Texto style={{ fontSize: 12.5, color: o.cabe ? colores.suave : colores.rojo }}>
          {duracion(o.duracion_minutos)} · {rangoPrecio(o.precio_min, o.precio_max)}
          {o.cabe ? '' : ' · No cabe en tu tiempo libre'}
        </Texto>
      </View>
      <View style={[estilos.marca, elegido && estilos.marcaOn]}>
        {elegido ? <Texto style={{ color: '#fff', fontSize: 13 }}>✓</Texto> : null}
      </View>
    </Pressable>
  );
}

function Fila({ titulo, valor }: { titulo: string; valor: string }) {
  return (
    <View style={{ gap: 2 }}>
      <Etiqueta>{titulo}</Etiqueta>
      <Texto>{valor}</Texto>
    </View>
  );
}

const estilos = StyleSheet.create({
  ampliar: {
    position: 'absolute',
    right: 4,
    bottom: 4,
    width: 24,
    height: 24,
    borderRadius: 12,
    backgroundColor: 'rgba(17,17,17,0.75)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  nota: { color: colores.suave, fontSize: 12.5, textAlign: 'center' },
  extra: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    padding: 12,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
  },
  opcion: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 60,
    paddingVertical: 12,
    paddingHorizontal: 14,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
  },
  opcionOn: { borderWidth: 2, borderColor: colores.tinta },
  opcionOff: { backgroundColor: '#F6F5F2' },
  marca: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 1.5,
    borderColor: colores.lineaFuerte,
    alignItems: 'center',
    justifyContent: 'center',
  },
  marcaOn: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  resumen: {
    gap: 6,
    padding: 12,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
  },
  lineaResumen: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  separador: { height: 1, backgroundColor: colores.linea, marginVertical: 4 },
  atajos: { flexDirection: 'row', gap: 8 },
  atajo: {
    flex: 1,
    alignItems: 'center',
    paddingVertical: 8,
    paddingHorizontal: 6,
    borderRadius: radios.pill,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
  },
  atajoOn: { backgroundColor: colores.tinta, borderColor: colores.tinta },
});
