import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { Text } from '@/components/Text';
import { ErrorApi, api } from '@/api/cliente';
import { useCatalogo } from '@/api/CatalogoContext';
import type { Cita, Estilo, Recomendacion, Servicio } from '@/api/tipos';
import { AvisoQuitarCorte, AvisoQuitarIA } from '@/components/AvisoQuitarIA';
import { DetalleEstilo } from '@/components/DetalleEstilo';
import { FotoEstilo } from '@/components/Foto';
import { PrecioReferencial } from '@/components/PrecioReferencial';
import { Hoja } from '@/components/Hoja';
import { FilaHoja } from '@/components/FilaHoja';
import { SelectorHorario, type CambioHorario } from '@/components/SelectorHorario';
import {
  Aviso,
  Boton,
  Campo,
  Cargando,
  Chip,
  ErrorReintentar,
  Etiqueta,
  FilaBotones,
  Pantalla,
  Segmentado,
  Tarjeta,
  Texto,
  Titulo,
} from '@/components/ui';
import { mensajeError, useCarga } from '@/hooks/useCarga';
import { dinero, duracion, fechaCorta, fechaLarga, rangoPrecio } from '@/lib/fechas';
import { alternarServicio, incluyeCabello, motivoBloqueo, nombresServicios, totales, useReserva, type Reserva } from '@/reserva/ReservaContext';
import { colores, fuentes, radios } from '@/theme';

type Ventana = 'servicios' | 'combos' | 'horario' | 'estilo' | 'avisoIA' | 'ia' | 'confirmar' | null;

export default function Agendar() {
  const router = useRouter();
  const { catalogo, recargar: recargarCatalogo } = useCatalogo();
  const { r, cambiar, cambiarYLimpiarHora, reiniciar } = useReserva();
  const [ventana, setVentana] = useState<Ventana>(null);
  const [creada, setCreada] = useState<Cita | null>(null);
  const [verEstilo, setVerEstilo] = useState(false);

  const { servicios, estilos, barberos } = catalogo;

  // El equipo, los precios y las fotos pueden cambiar mientras la app está abierta.
  useFocusEffect(
    useCallback(() => {
      recargarCatalogo();
    }, [recargarCatalogo]),
  );
  // Si el barbero elegido ya no está en el catálogo (lo desactivaron), se pide elegir otro.
  useEffect(() => {
    if (r.idEmpleado && !barberos.some((b) => b.id_empleado === r.idEmpleado)) cambiarYLimpiarHora({ idEmpleado: null });
  }, [barberos, r.idEmpleado, cambiarYLimpiarHora]);
  // Si un servicio elegido ya no existe (lo desactivaron), se quita de la selección.
  useEffect(() => {
    if (r.idsServicio.some((i) => !servicios.some((s) => s.id_servicio === i))) {
      cambiarYLimpiarHora({ idsServicio: r.idsServicio.filter((i) => servicios.some((s) => s.id_servicio === i)) });
    }
  }, [servicios, r.idsServicio, cambiarYLimpiarHora]);

  const tot = totales(servicios, r.idsServicio);
  const sueltos = servicios.filter((s) => !s.combo);
  const combos = servicios.filter((s) => s.combo);
  const elegidos = r.idsServicio.map((i) => servicios.find((s) => s.id_servicio === i)).filter((s): s is Servicio => !!s);
  const elegidosSueltos = elegidos.filter((s) => !s.combo);
  const elegidosCombos = elegidos.filter((s) => s.combo);
  const personalizado = elegidos.some((s) => s.personalizado);
  const conCabello = elegidos.some((s) => !s.personalizado && s.incluye_cabello);
  const barbero = barberos.find((b) => b.id_empleado === r.idEmpleado) ?? null;
  const estilo = estilos.find((e) => e.id_estilo === r.idEstilo) ?? null;
  const [recomendada, setRecomendada] = useState<Recomendacion | null>(null);

  // La recomendación elegida se muestra en la vista previa; si ya no aplica se limpia.
  useEffect(() => {
    if (!r.idRecomendacion) {
      setRecomendada(null);
      return;
    }
    if (recomendada?.id_recomendacion === r.idRecomendacion) return;
    let vivo = true;
    api
      .recomendaciones()
      .then((l) => vivo && setRecomendada(l.find((x) => x.id_recomendacion === r.idRecomendacion) ?? null))
      .catch(() => undefined);
    return () => {
      vivo = false;
    };
  }, [r.idRecomendacion, recomendada]);

  // Quitar el último servicio con corte descarta el estilo elegido: antes se pide confirmar.
  const [avisoCorte, setAvisoCorte] = useState(false);
  const [idQuitar, setIdQuitar] = useState<string | null>(null);

  function aplicarServicio(id: string) {
    cambiarYLimpiarHora({ idsServicio: alternarServicio(servicios, r.idsServicio, id) });
  }

  function tocarServicio(id: string) {
    const quitaElUltimoCorte =
      r.idsServicio.includes(id) &&
      (!!r.idEstilo || !!r.idRecomendacion) &&
      incluyeCabello(servicios, r.idsServicio) &&
      !incluyeCabello(servicios, r.idsServicio.filter((x) => x !== id));
    if (quitaElUltimoCorte) {
      setIdQuitar(id);
      setAvisoCorte(true);
      return;
    }
    aplicarServicio(id);
  }

  // El estilo elegido se descarta al cerrar la hoja, no al desmarcar el corte: así se puede
  // cambiar «Corte de cabello» por un combo sin perder la imagen.
  function cerrarServicios() {
    setVentana(null);
    if (!incluyeCabello(servicios, r.idsServicio) && (r.idEstilo || r.idRecomendacion)) {
      cambiar({ idEstilo: null, idRecomendacion: null });
    }
  }

  const horarioTexto =
    barbero && r.fecha && r.hora ? `${barbero.nombres} · ${fechaCorta(r.fecha)} · ${r.hora}` : 'Elige barbero, día y hora';
  const listo = tot.cantidad > 0 && !!r.idEmpleado && !!r.inicio && !(r.paraOtro && r.alias.trim().length === 0);

  function cerrarConfirmar() {
    const fin = creada !== null;
    setVentana(null);
    if (fin) {
      reiniciar();
      setCreada(null);
    }
  }

  return (
    <Pantalla
      pie={
        <>
          <View style={st.totalFila}>
            <View>
              <Etiqueta>Total estimado</Etiqueta>
              {tot.cantidad > 0 ? (
                <Texto style={{ color: colores.suave, fontSize: 13 }}>
                  {tot.cantidad} {tot.cantidad === 1 ? 'servicio' : 'servicios'} · {duracion(tot.minutos)}
                </Texto>
              ) : null}
            </View>
            <Text style={st.total}>
              {tot.cantidad === 0 ? '—' : rangoPrecio(tot.precioMin, tot.precioMax, tot.porConfirmar)}
            </Text>
          </View>
          <Boton texto="Confirmar reserva" deshabilitado={!listo} onPress={() => setVentana('confirmar')} />
        </>
      }
    >
      <View style={{ gap: 2 }}>
        <Titulo>Agenda tu cita</Titulo>
        <Texto style={{ color: colores.suave, fontSize: 13 }}>Puedes elegir varios servicios. Los precios son referenciales.</Texto>
      </View>

      {conCabello && (estilo || recomendada) ? (
        <Tarjeta onPress={() => setVerEstilo(true)} style={{ gap: 10 }} etiquetaAccesible="Ver tu estilo en grande">
          <Etiqueta>Tu estilo</Etiqueta>
          <View style={st.fila}>
            <FotoEstilo ruta={estilo?.imagen_url ?? recomendada?.imagen_url} tamano={72} retrato />
            <View style={{ flex: 1, gap: 4 }}>
              <Texto style={{ fontFamily: fuentes.serif, fontSize: 19 }}>{estilo?.nombre ?? recomendada?.nombre}</Texto>
              {recomendada && !estilo ? <Chip texto="Recomendado por IA" color="celeste" /> : null}
              {recomendada && !estilo ? <PrecioReferencial x={recomendada} /> : null}
              <Texto style={{ color: colores.suave, fontSize: 12 }}>Toca para ver en grande</Texto>
            </View>
          </View>
          <Boton
            texto="Quitar"
            variante="texto"
            onPress={() => {
              cambiar({ idEstilo: null, idRecomendacion: null });
              setRecomendada(null);
            }}
            style={{ minHeight: 40 }}
          />
        </Tarjeta>
      ) : null}

      <View style={{ gap: 10 }}>
        <FilaHoja
          titulo="Servicios"
          cantidad={sueltos.length}
          elegidos={elegidosSueltos.length}
          insignia={r.idRecomendacion && conCabello && elegidosSueltos.length === 1 ? 'Ya elegido' : undefined}
          resumen={elegidosSueltos.length > 0 ? elegidosSueltos.map((x) => x.nombre).join(' + ') : 'Elige uno o varios'}
          vacio="Por ahora no hay servicios disponibles."
          onPress={() => setVentana('servicios')}
        />
        {combos.length > 0 ? (
          <FilaHoja
            titulo="Combos"
            cantidad={combos.length}
            elegidos={elegidosCombos.length}
            resumen={elegidosCombos.length > 0 ? elegidosCombos.map((x) => x.nombre).join(' + ') : 'Paquetes con precio especial'}
            onPress={() => setVentana('combos')}
          />
        ) : null}
        {personalizado ? (
          <Texto style={{ color: colores.suave, fontSize: 13 }}>
            Cuéntanos qué quieres al confirmar. Dura 1 hora; el precio lo confirma el barbero.
          </Texto>
        ) : null}
      </View>

      <View style={{ gap: 10 }}>
        <Etiqueta>¿Para quién?</Etiqueta>
        <Segmentado
          valor={r.paraOtro ? 'otro' : 'yo'}
          onCambio={(v) => cambiarYLimpiarHora({ paraOtro: v === 'otro', alias: v === 'otro' ? r.alias : '' })}
          opciones={[
            { valor: 'yo', texto: 'Para mí' },
            { valor: 'otro', texto: 'Para otra persona' },
          ]}
        />
        {r.paraOtro ? (
          <Campo
            etiqueta="Nombre de quien se atiende"
            value={r.alias}
            onChangeText={(t) => cambiar({ alias: t })}
            placeholder="Ej. Sofía, mi hijo"
            maxLength={60}
            autoCapitalize="words"
          />
        ) : null}
      </View>

      <View style={{ gap: 10 }}>
        <Etiqueta>Horario</Etiqueta>
        <Tarjeta onPress={() => setVentana('horario')} deshabilitada={tot.cantidad === 0}>
          <View style={st.fila}>
            <Ionicons name="calendar-outline" size={22} color={tot.cantidad === 0 ? colores.tenue : colores.tinta} />
            <View style={{ flex: 1 }}>
              <Texto style={{ fontFamily: fuentes.textoMedio, color: tot.cantidad === 0 ? colores.tenue : colores.tinta }}>
                {tot.cantidad === 0 ? 'Primero elige un servicio' : horarioTexto}
              </Texto>
            </View>
            <Ionicons name="chevron-forward" size={18} color={colores.suave} />
          </View>
        </Tarjeta>
      </View>

      {r.idRecomendacion && !conCabello ? (
        <Aviso tono="ambar" texto="Elige un servicio con corte para usar tu recomendación IA." />
      ) : null}
      {conCabello ? (
        <View style={{ gap: 10 }}>
          <Etiqueta>Estilo de corte (opcional)</Etiqueta>
          <FilaBotones anchoMinimo={150}>
            {/* Con una recomendación IA elegida, elegir un tipo de corte la quita: primero se avisa. */}
            <BotonVentana
              icono="cut-outline"
              texto="Tipo de corte"
              onPress={() => setVentana(r.idRecomendacion ? 'avisoIA' : 'estilo')}
            />
            <BotonVentana icono="sparkles-outline" texto="Recomendación IA" onPress={() => setVentana('ia')} />
          </FilaBotones>
        </View>
      ) : null}

      <Hoja
        visible={ventana === 'servicios'}
        titulo="Servicios"
        onCerrar={cerrarServicios}
        pie={<Boton texto={elegidosSueltos.length > 0 ? `Listo (${elegidosSueltos.length})` : 'Listo'} onPress={cerrarServicios} />}
      >
        <Texto style={{ color: colores.suave, fontSize: 13 }}>Elige uno o varios. Los precios son referenciales.</Texto>
        {sueltos.map((s) => (
          <FilaServicio
            key={s.id_servicio}
            s={s}
            activo={r.idsServicio.includes(s.id_servicio)}
            motivo={motivoBloqueo(servicios, r.idsServicio, s)}
            onPress={() => tocarServicio(s.id_servicio)}
          />
        ))}
      </Hoja>
      <Hoja
        visible={ventana === 'combos'}
        titulo="Combos"
        onCerrar={cerrarServicios}
        pie={<Boton texto="Listo" onPress={cerrarServicios} />}
      >
        <Texto style={{ color: colores.suave, fontSize: 13 }}>
          Un combo agrupa servicios con precio especial. Quita los que ya elegiste para usarlo.
        </Texto>
        {combos.map((s) => (
          <FilaServicio
            key={s.id_servicio}
            s={s}
            activo={r.idsServicio.includes(s.id_servicio)}
            motivo={motivoBloqueo(servicios, r.idsServicio, s)}
            onPress={() => tocarServicio(s.id_servicio)}
          />
        ))}
      </Hoja>
      <AvisoQuitarCorte
        visible={avisoCorte}
        servicio={servicios.find((s) => s.id_servicio === idQuitar)?.nombre ?? 'Corte de cabello'}
        esIA={!!r.idRecomendacion}
        nombre={estilo?.nombre ?? recomendada?.nombre ?? 'Tu estilo'}
        imagen={estilo?.imagen_url ?? recomendada?.imagen_url}
        onMantener={() => setAvisoCorte(false)}
        onContinuar={() => {
          setAvisoCorte(false);
          if (idQuitar) aplicarServicio(idQuitar);
        }}
      />
      <DetalleEstilo
        visible={verEstilo && !!(estilo || recomendada)}
        onCerrar={() => setVerEstilo(false)}
        nombre={estilo?.nombre ?? recomendada?.nombre ?? ''}
        imagen={estilo?.imagen_url ?? recomendada?.imagen_url}
        descripcion={recomendada && !estilo ? recomendada.descripcion : null}
        ia={!!recomendada && !estilo}
        precio={recomendada && !estilo ? <PrecioReferencial x={recomendada} /> : null}
      >
        <Boton texto="Listo" onPress={() => setVerEstilo(false)} />
        <Boton
          texto="Quitar"
          variante="texto"
          onPress={() => {
            setVerEstilo(false);
            cambiar({ idEstilo: null, idRecomendacion: null });
            setRecomendada(null);
          }}
        />
      </DetalleEstilo>
      <VentanaHorario
        visible={ventana === 'horario'}
        onCerrar={() => setVentana(null)}
        idsServicio={r.idsServicio}
        para={r.paraOtro ? r.alias : null}
      />
      <AvisoQuitarIA
        visible={ventana === 'avisoIA'}
        nombre={recomendada?.nombre ?? 'Tu recomendación IA'}
        imagen={recomendada?.imagen_url}
        onMantener={() => setVentana(null)}
        onContinuar={() => {
          // Una ventana no puede abrirse mientras otra se está cerrando (mismo criterio que en servicios.tsx).
          setVentana(null);
          setTimeout(() => setVentana('estilo'), 350);
        }}
      />
      <VentanaEstilo visible={ventana === 'estilo'} onCerrar={() => setVentana(null)} />
      <VentanaIA
        visible={ventana === 'ia'}
        onCerrar={() => setVentana(null)}
        onElegida={(rec) => {
          setRecomendada(rec);
          cambiar({ idRecomendacion: rec.id_recomendacion, idEstilo: null });
          setVentana(null);
        }}
        onGenerar={() => {
          setVentana(null);
          router.navigate('/estilo-ia');
        }}
      />
      <VentanaConfirmar
        visible={ventana === 'confirmar'}
        onCerrar={cerrarConfirmar}
        creada={creada}
        onCreada={setCreada}
        onOtroHorario={() => setVentana('horario')}
        onVerCitas={() => {
          cerrarConfirmar();
          router.navigate('/citas');
        }}
        recomendada={recomendada}
      />
    </Pantalla>
  );
}

// Servicios
function FilaServicio({ s, activo, motivo, onPress }: { s: Servicio; activo: boolean; motivo: string | null; onPress: () => void }) {
  const ahorro = Number(s.ahorro ?? 0);
  return (
    <Tarjeta
      onPress={onPress}
      seleccionada={activo}
      deshabilitada={!!motivo}
      rol="checkbox"
      etiquetaAccesible={motivo ? `${s.nombre}. No disponible: ${motivo}` : s.nombre}
    >
      <View style={st.fila}>
        <Ionicons name={activo ? 'checkbox' : 'square-outline'} size={22} color={activo ? colores.tinta : colores.tenue} />
        <View style={{ flex: 1, gap: 2 }}>
          <Texto style={{ fontFamily: fuentes.textoSemi, fontSize: 15 }}>{s.nombre}</Texto>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>
            {duracion(s.duracion_minutos)}
            {s.combo ? ` · ${s.incluye.join(' + ')}` : ''}
          </Texto>
          {motivo ? <Texto style={{ color: colores.rojo, fontSize: 12.5 }}>{motivo}</Texto> : null}
          {s.combo && ahorro > 0 && !motivo ? (
            <View style={{ alignSelf: 'flex-start', marginTop: 2 }}>
              <Chip texto={`Combo · ahorras ~${dinero(ahorro)}`} color="verde" />
            </View>
          ) : null}
        </View>
        <Text style={st.precio}>{rangoPrecio(s.precio_min, s.precio_max, s.personalizado)}</Text>
      </View>
    </Tarjeta>
  );
}

/** Botón que abre una ventana: icono arriba y texto debajo; si queda a todo el ancho (la `FilaBotones` los apiló), el icono va junto al texto. */
function BotonVentana({
  icono,
  texto,
  onPress,
  style,
}: {
  icono: keyof typeof Ionicons.glyphMap;
  texto: string;
  onPress: () => void;
  style?: StyleProp<ViewStyle>;
}) {
  const [ancho, setAncho] = useState(0);
  return (
    <Pressable
      onPress={onPress}
      onLayout={(e) => setAncho(e.nativeEvent.layout.width)}
      accessibilityRole="button"
      style={[st.botonVentana, ancho >= 240 && st.botonVentanaFila, style]}
    >
      <Ionicons name={icono} size={20} color={colores.tinta} />
      <Text style={st.botonVentanaTexto}>{texto}</Text>
    </Pressable>
  );
}

// Fecha y hora
function VentanaHorario({
  visible,
  onCerrar,
  idsServicio,
  para,
}: {
  visible: boolean;
  onCerrar: () => void;
  idsServicio: string[];
  para: string | null;
}) {
  const { r, cambiar } = useReserva();
  const alCambiar = useCallback((c: CambioHorario) => cambiar(c as Partial<Reserva>), [cambiar]);
  return (
    <Hoja visible={visible} titulo="Fecha y hora" onCerrar={onCerrar}>
      <SelectorHorario
        activo={visible}
        idsServicio={idsServicio}
        idEmpleado={r.idEmpleado}
        fecha={r.fecha}
        inicio={r.inicio}
        onCambio={alCambiar}
        para={para}
      />
      <Boton texto="Listo" deshabilitado={!r.inicio} onPress={onCerrar} />
    </Hoja>
  );
}

// Tipo de corte
function VentanaEstilo({ visible, onCerrar }: { visible: boolean; onCerrar: () => void }) {
  const { catalogo } = useCatalogo();
  const { r, cambiar } = useReserva();
  const [ver, setVer] = useState<Estilo | null>(null);
  const lista = catalogo.estilos.filter((e) => e.zona === 'CABELLO');
  function elegir(idEstilo: string | null) {
    cambiar({ idEstilo, idRecomendacion: null });
    setVer(null);
    onCerrar();
  }
  return (
    <>
      <Hoja visible={visible && !ver} titulo="Tipo de corte" onCerrar={onCerrar}>
        <Tarjeta seleccionada={r.idEstilo === null && r.idRecomendacion === null} onPress={() => elegir(null)}>
          <Texto style={{ fontFamily: fuentes.textoMedio }}>Sin preferencia</Texto>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>Lo conversas con tu barbero en la silla.</Texto>
        </Tarjeta>
        {lista.map((e) => (
          <Tarjeta key={e.id_estilo} seleccionada={r.idEstilo === e.id_estilo} onPress={() => setVer(e)}>
            <View style={st.fila}>
              <FotoEstilo ruta={e.imagen_url} tamano={60} retrato />
              <Texto style={{ fontFamily: fuentes.textoMedio, flex: 1 }}>{e.nombre}</Texto>
              <Texto style={{ color: colores.suave, fontSize: 13 }}>Ver ›</Texto>
            </View>
          </Tarjeta>
        ))}
      </Hoja>
      <DetalleEstilo visible={visible && !!ver} onCerrar={() => setVer(null)} nombre={ver?.nombre ?? ''} imagen={ver?.imagen_url}>
        <Boton texto="Elegir este corte" onPress={() => ver && elegir(ver.id_estilo)} />
        <Boton texto="Ver otros" variante="texto" onPress={() => setVer(null)} />
      </DetalleEstilo>
    </>
  );
}

// Recomendación IA
function VentanaIA({
  visible,
  onCerrar,
  onElegida,
  onGenerar,
}: {
  visible: boolean;
  onCerrar: () => void;
  onElegida: (r: Recomendacion) => void;
  onGenerar: () => void;
}) {
  const { r } = useReserva();
  const { datos, error, cargando, recargar } = useCarga(visible ? () => api.recomendaciones() : null, [visible]);
  // Primero las favoritas; luego la última generación (las anteriores se ven en Estilo IA).
  const favoritas = (datos ?? []).filter((x) => x.favorita);
  const ultimaGen = datos && datos.length > 0 ? datos[0].id_analisis : null;
  const ultimas = (datos ?? []).filter((x) => !x.favorita && x.id_analisis === ultimaGen);
  function FilaRec({ x }: { x: Recomendacion }) {
    return (
      <Tarjeta seleccionada={r.idRecomendacion === x.id_recomendacion} onPress={() => onElegida(x)}>
        <View style={st.fila}>
          <FotoEstilo ruta={x.imagen_url} tamano={60} retrato />
          <View style={{ flex: 1, gap: 2 }}>
            <Texto style={{ fontFamily: fuentes.textoMedio }}>
              {x.favorita ? '★ ' : ''}
              {x.nombre}
            </Texto>
            <Texto style={{ color: colores.suave, fontSize: 13 }} numberOfLines={2}>
              {x.descripcion}
            </Texto>
            <PrecioReferencial x={x} />
          </View>
        </View>
      </Tarjeta>
    );
  }
  return (
    <Hoja visible={visible} titulo="Recomendación de corte IA" onCerrar={onCerrar}>
      {cargando && !datos ? (
        <View style={{ height: 100 }}>
          <Cargando />
        </View>
      ) : error && !datos ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : datos && datos.length > 0 ? (
        <>
          {favoritas.length > 0 ? <Etiqueta>★ Favoritos</Etiqueta> : null}
          {favoritas.map((x) => (
            <FilaRec key={x.id_recomendacion} x={x} />
          ))}
          {ultimas.length > 0 ? <Etiqueta>Últimas</Etiqueta> : null}
          {ultimas.map((x) => (
            <FilaRec key={x.id_recomendacion} x={x} />
          ))}
        </>
      ) : (
        <Texto style={{ color: colores.suave }}>Aún no has generado ninguna recomendación.</Texto>
      )}
      <Boton texto="Generar uno nuevo" variante="secundario" icono={<Ionicons name="sparkles-outline" size={18} color={colores.tinta} />} onPress={onGenerar} />
    </Hoja>
  );
}

// Confirmar
function VentanaConfirmar({
  visible,
  onCerrar,
  creada,
  onCreada,
  onOtroHorario,
  onVerCitas,
  recomendada,
}: {
  visible: boolean;
  onCerrar: () => void;
  creada: Cita | null;
  onCreada: (c: Cita) => void;
  onOtroHorario: () => void;
  onVerCitas: () => void;
  recomendada: Recomendacion | null;
}) {
  const { catalogo } = useCatalogo();
  const { r, cambiar, cambiarYLimpiarHora } = useReserva();
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { servicios } = catalogo;
  const tot = totales(servicios, r.idsServicio);
  const personalizado = tot.porConfirmar;
  const barbero = catalogo.barberos.find((b) => b.id_empleado === r.idEmpleado);
  const estilo = catalogo.estilos.find((e) => e.id_estilo === r.idEstilo);
  const faltaNota = personalizado && r.nota.trim().length === 0;

  useEffect(() => {
    if (visible) setError(null);
  }, [visible]);

  async function confirmar() {
    if (!barbero || !r.inicio || enviando) return;
    setEnviando(true);
    setError(null);
    try {
      const cita = await api.crearCita({
        ids_servicio: r.idsServicio,
        id_empleado: barbero.id_empleado,
        inicio: r.inicio,
        alias_cliente: r.paraOtro ? r.alias.trim() || null : null,
        id_estilo: r.idEstilo,
        id_recomendacion_ia: r.idRecomendacion,
        nota: r.nota.trim() || null,
      });
      onCreada(cita);
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : mensajeError(e));
    } finally {
      setEnviando(false);
    }
  }

  if (creada) {
    return (
      <Hoja visible={visible} titulo="¡Cita confirmada!" onCerrar={onCerrar}>
        <View style={{ alignItems: 'center', gap: 8 }}>
          <Ionicons name="checkmark-circle" size={56} color={colores.verde} />
          <Texto style={{ color: colores.suave, textAlign: 'center' }}>
            Te esperamos. Puedes cambiarla o cancelarla desde Mis citas.
          </Texto>
        </View>
        <Tarjeta style={{ gap: 6 }}>
          <Texto style={{ fontFamily: fuentes.serif, fontSize: 20 }}>{creada.servicio}</Texto>
          <Texto>
            {fechaLarga(creada.fecha_local)} · {creada.hora_inicio}
          </Texto>
          <Texto style={{ color: colores.suave }}>
            Con {creada.barbero}
            {creada.para ? ` · Para ${creada.para}` : ''}
          </Texto>
          <Texto style={{ fontFamily: fuentes.textoSemi }}>{rangoPrecio(creada.precio_min, creada.precio_max, creada.precio_por_confirmar)}</Texto>
        </Tarjeta>
        <Boton texto="Ver mis citas" onPress={onVerCitas} />
        <Boton texto="Listo" variante="texto" onPress={onCerrar} />
      </Hoja>
    );
  }

  const choqueYo = error !== null && /reservaste para ti/i.test(error);
  const tope = error !== null && /Máximo 3 citas/i.test(error);
  const choque = error !== null && (choqueYo || tope || /Ya reservaste para/i.test(error) || /horario ya no está disponible/i.test(error));
  return (
    <Hoja visible={visible} titulo="Confirmar reserva" onCerrar={() => !enviando && onCerrar()}>
      <Tarjeta style={{ gap: 12 }}>
        <Fila etiqueta={tot.cantidad === 1 ? 'Servicio' : 'Servicios'} valor={nombresServicios(servicios, r.idsServicio)} />
        {estilo || recomendada ? (
          <View style={{ gap: 4 }}>
            <Etiqueta>Estilo de corte</Etiqueta>
            <View style={st.fila}>
              <FotoEstilo ruta={estilo?.imagen_url ?? recomendada?.imagen_url} tamano={48} retrato />
              <Texto style={{ fontFamily: fuentes.textoMedio, flex: 1 }}>
                {estilo?.nombre ?? recomendada?.nombre}
                {recomendada && !estilo ? ' (IA)' : ''}
              </Texto>
            </View>
          </View>
        ) : null}
        <Fila etiqueta="Para" valor={r.paraOtro ? r.alias.trim() || '—' : 'Para mí'} />
        <Fila etiqueta="Barbero" valor={barbero ? `${barbero.nombres} ${barbero.apellidos}` : '—'} />
        <Fila etiqueta="Fecha y hora" valor={r.fecha && r.hora ? `${fechaLarga(r.fecha)} · ${r.hora} · ${duracion(tot.minutos)}` : '—'} />
        <View style={{ height: 1, backgroundColor: colores.linea }} />
        <View style={st.totalFila}>
          <Etiqueta>Precio referencial</Etiqueta>
          <Text style={st.total}>{rangoPrecio(tot.precioMin, tot.precioMax, personalizado)}</Text>
        </View>
        <Texto style={{ color: colores.suave, fontSize: 13 }}>
          El valor final puede variar. Se paga en la barbería.
        </Texto>
        {tot.ahorro > 0 ? <Texto style={{ color: colores.verde, fontSize: 13 }}>Con el combo ahorras ~{dinero(tot.ahorro)}.</Texto> : null}
      </Tarjeta>

      <Campo
        etiqueta={personalizado ? 'Cuéntanos qué quieres' : 'Nota para el barbero (opcional)'}
        value={r.nota}
        onChangeText={(t) => cambiar({ nota: t })}
        placeholder={personalizado ? 'Ej. Corte para una boda, barba larga y diseño' : 'Ej. Lados bajos, déjalo largo arriba'}
        maxLength={300}
        multiline
        style={{ minHeight: 80, paddingTop: 14, textAlignVertical: 'top' }}
      />
      {error ? <Aviso texto={error} tono={choque ? 'ambar' : 'rojo'} /> : null}
      {choque ? (
        <>
          <Boton
            texto="Elegir otro horario"
            onPress={() => {
              onCerrar();
              onOtroHorario();
            }}
          />
          {choqueYo ? (
            <Boton
              texto="Reservar para otra persona"
              variante="secundario"
              onPress={() => {
                cambiarYLimpiarHora({ paraOtro: true, alias: '' });
                onCerrar();
              }}
            />
          ) : null}
        </>
      ) : (
        <Boton texto="Confirmar" onPress={confirmar} cargando={enviando} deshabilitado={faltaNota || tope} />
      )}
      <Boton texto="Volver" variante="texto" onPress={onCerrar} deshabilitado={enviando} />
    </Hoja>
  );
}

function Fila({ etiqueta, valor }: { etiqueta: string; valor: string }) {
  return (
    <View style={{ gap: 2 }}>
      <Etiqueta>{etiqueta}</Etiqueta>
      <Texto style={{ fontFamily: fuentes.textoMedio }}>{valor}</Texto>
    </View>
  );
}

const st = StyleSheet.create({
  fila: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  totalFila: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  total: { fontFamily: fuentes.serif, fontSize: 21, color: colores.tinta },
  precio: { fontFamily: fuentes.serif, fontSize: 16, color: colores.tinta },
  botonVentana: {
    minHeight: 76,
    paddingVertical: 12,
    paddingHorizontal: 8,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  botonVentanaFila: { minHeight: 52, flexDirection: 'row', paddingVertical: 10, paddingHorizontal: 16, gap: 10 },
  botonVentanaTexto: { fontFamily: fuentes.textoSemi, fontSize: 14, lineHeight: 18, color: colores.tinta, textAlign: 'center' },
  pildoras: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  pildora: {
    minHeight: 38,
    paddingHorizontal: 16,
    borderRadius: radios.pill,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pildoraActiva: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  pildoraTexto: { fontFamily: fuentes.textoSemi, fontSize: 14, color: colores.tinta },
});
