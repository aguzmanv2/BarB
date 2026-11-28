import { Ionicons } from '@expo/vector-icons';
import { Redirect, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Image, Modal, Pressable, StyleSheet, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { api, ErrorApi } from '@/api/cliente';
import type { CitaPersonal, DatosIA, FormaRostro, IaAnalisis, IaBarbero, IaEstado, Recomendacion, TexturaCabello, TipoCabello } from '@/api/tipos';
import { useSesion } from '@/auth/Sesion';
import { FotoGrande } from '@/components/Foto';
import { Hoja } from '@/components/Hoja';
import { CABELLOS, GenerandoIA, Grupo, OpcionIA, QuitarFoto, ROSTROS, SelectorCabello } from '@/components/IaComunes';
import { Aviso, Boton, Cargando, Chip, ErrorReintentar, Etiqueta, FilaBotones, Pantalla, Tarjeta, Texto, Titulo, Vacio } from '@/components/ui';
import { useCarga } from '@/hooks/useCarga';
import { MINUTOS_FOTO, useFotoEfimera } from '@/hooks/useFotoEfimera';
import { rangoPrecio } from '@/lib/fechas';
import { esperarGeneracion, mensajeIA } from '@/lib/ia';
import { fotoRostro } from '@/lib/imagen';
import { colores, fuentes, radios } from '@/theme';

type Ventana = 'personalizar' | 'opciones' | null;

export default function EstiloIABarbero() {
  const { rol } = useSesion();
  if (rol !== 'barbero') return <Redirect href="/reportes" />;
  return <Contenido />;
}

/** Estilo IA del barbero: elige a un cliente con cita hoy, genera 3 opciones y se las muestra o las guarda en su cita. */
function Contenido() {
  const agenda = useCarga(() => api.agenda(), []);
  const info = useCarga(() => api.iaInfo(), []);
  const [idCita, setIdCita] = useState<string | null>(null);
  const [consiente, setConsiente] = useState(false);
  const [foto, setFoto] = useState<string | null>(null);
  const [analisis, setAnalisis] = useState<IaAnalisis | null>(null); // lo que midió el modelo en la foto
  const [analizando, setAnalizando] = useState(false);
  const [rostro, setRostro] = useState<FormaRostro | null>(null); // la detectada (el barbero puede corregirla)
  const [cabello, setCabello] = useState<TipoCabello | null>(null);
  const [textura, setTextura] = useState<TexturaCabello | null>(null);
  const [progreso, setProgreso] = useState<IaEstado | null>(null);
  const vivo = useRef(true);
  const [ventana, setVentana] = useState<Ventana>(null);
  const [generando, setGenerando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultado, setResultado] = useState<IaBarbero | null>(null);
  const [elegida, setElegida] = useState<string | null>(null);
  const [guardada, setGuardada] = useState<string | null>(null); // id de la propuesta ya guardada en la cita
  const [mostrando, setMostrando] = useState<number | null>(null); // índice en pantalla completa
  const [quitando, setQuitando] = useState(false);
  const [fotoBorrada, setFotoBorrada] = useState(false); // la foto se borró sola por tiempo: se avisa hasta la próxima foto

  useEffect(() => {
    vivo.current = true;
    return () => {
      vivo.current = false;
    };
  }, []);

  useFocusEffect(
    useCallback(() => {
      void agenda.recargar();
      void info.recargar();
    }, [agenda.recargar, info.recargar]), // eslint-disable-line react-hooks/exhaustive-deps
  );

  const citas = (agenda.datos?.citas ?? []).filter((c) => c.estado === 'POR_ATENDER');
  const cita = citas.find((c) => c.id_cita === idCita) ?? null;
  const costo = info.datos?.costo ?? null;
  const completo = !!(rostro && cabello && textura);
  const listo = !!cita && consiente && !!analisis && !analizando && completo;

  function elegirCita(c: CitaPersonal) {
    if (c.id_cita === idCita) return;
    if (idCita && foto) void api.quitarFotoIABarbero(idCita).catch(() => {}); // la foto del cliente anterior se borra
    setIdCita(c.id_cita);
    // Otro cliente: se empieza de cero (el consentimiento y la foto son de cada persona).
    setConsiente(false);
    setFotoBorrada(false);
    setFoto(null);
    setAnalisis(null);
    setRostro(null);
    setResultado(null);
    setElegida(null);
    setGuardada(null);
    setError(null);
  }

  /** Toma o elige la foto del cliente y de inmediato la analiza: el modelo mide la forma del rostro. */
  async function pedirFoto(origen: 'camara' | 'galeria') {
    if (!cita || !consiente) return;
    setError(null);
    setFotoBorrada(false);
    try {
      const f = await fotoRostro(origen);
      if (!f) return;
      setFoto(f.uri);
      setAnalisis(null);
      setRostro(null);
      setAnalizando(true);
      try {
        const a = await api.analizarIABarbero({ tipo: f.tipo, datos_base64: f.base64, id_cita: cita.id_cita, consentimiento: true });
        if (!vivo.current) return;
        setAnalisis(a);
        setRostro(a.forma_detectada);
      } catch (e) {
        if (!vivo.current) return;
        setFoto(null); // sin rostro o foto inválida: se vuelve a empezar
        setError(mensajeIA(e));
      } finally {
        if (vivo.current) setAnalizando(false);
      }
    } catch (e) {
      setError(mensajeIA(e));
    }
  }

  /** Quita la foto (y lo que se midió en ella) para tomar otra. También se borra del servidor. */
  function quitarFoto() {
    if (generando || analizando) return;
    setFoto(null);
    setAnalisis(null);
    setRostro(null);
    setError(null);
    if (idCita) void api.quitarFotoIABarbero(idCita).catch(() => {}); // si falla, el servidor la borra solo a los 30 minutos
  }

  /** Reinicia el flujo (la foto ya no existe: venció o el servidor la borró). Las imágenes ya generadas se quedan.
   *  El consentimiento era para esa foto: para tomar otra hay que confirmarlo de nuevo. */
  function reiniciarFlujo() {
    setFoto(null);
    setAnalisis(null);
    setRostro(null);
    setCabello(null);
    setTextura(null);
    setProgreso(null);
    setConsiente(false);
    setError(null);
    setFotoBorrada(true);
    if (idCita) void api.quitarFotoIABarbero(idCita).catch(() => {});
  }

  // Pasados 30 minutos sin actividad (con la app abierta o cerrada) la foto se borra y el flujo vuelve a empezar.
  useFotoEfimera(!!foto, generando || analizando, `${analisis?.id_analisis}|${progreso?.id_analisis}|${progreso?.estado}`, reiniciarFlujo);

  async function generar() {
    if (!listo || generando || !cita || !analisis || !cabello || !textura) return;
    setGenerando(true);
    setError(null);
    setProgreso(null);
    try {
      const datos: DatosIA = {
        id_analisis: analisis.id_analisis,
        tipo_cabello: cabello,
        textura_cabello: textura,
        ...(rostro && rostro !== analisis.forma_detectada ? { forma_rostro: rostro } : {}),
      };
      // Aquí se cobra la simulación (se suma sola a la cita), aunque luego alguna imagen falle.
      const r = await api.generarIABarbero({ ...datos, id_cita: cita.id_cita });
      setResultado(r);
      setProgreso(r.analisis);
      void agenda.recargar();
      const idNuevo = r.analisis.id_analisis;
      const fin =
        r.analisis.estado === 'PENDIENTE'
          ? await esperarGeneracion(
              () => api.estadoIABarbero(cita.id_cita, idNuevo),
              (e) => {
                setProgreso(e);
                setResultado((x) => (x ? { ...x, analisis: e } : x));
              },
              () => vivo.current,
            )
          : r.analisis;
      if (!fin || !vivo.current) return;
      setResultado((x) => (x ? { ...x, analisis: fin } : x));
      if (fin.estado === 'ERROR') {
        setError(fin.error ?? 'No pudimos generar las imágenes. Inténtalo de nuevo.');
        return;
      }
      setElegida(fin.recomendaciones[0]?.id_recomendacion ?? null);
      setGuardada(null);
      setVentana('opciones');
    } catch (e) {
      if (!vivo.current) return;
      if (e instanceof ErrorApi && e.estado === 410) reiniciarFlujo(); // el servidor ya había borrado la foto
      else setError(mensajeIA(e));
    } finally {
      if (vivo.current) setGenerando(false);
    }
  }

  async function guardar() {
    if (!cita || !elegida) return;
    setError(null);
    try {
      await api.guardarPropuesta(cita.id_cita, elegida);
      setGuardada(elegida);
      void agenda.recargar();
    } catch (e) {
      setError(mensajeIA(e));
    }
  }

  async function quitarSimulacion() {
    if (!cita || !resultado?.extra_ia) return;
    setQuitando(true);
    setError(null);
    try {
      const c = await api.quitarExtra(cita.id_cita, resultado.extra_ia.id_servicio);
      setResultado({ ...resultado, extra_ia: null, extra_ia_nuevo: false, cita: c });
      void agenda.recargar();
    } catch (e) {
      setError(mensajeIA(e));
    } finally {
      setQuitando(false);
    }
  }

  const opciones = resultado?.analisis.estado === 'COMPLETADO' ? resultado.analisis.recomendaciones : [];
  const textoCosto = costo ? `cuesta ${rangoPrecio(costo.precio_min, costo.precio_max)} y se suma a su cita` : null;

  return (
    <Pantalla>
      <View style={{ gap: 4, paddingTop: 12 }}>
        <Etiqueta>Barbero</Etiqueta>
        <Titulo>Estilo IA</Titulo>
        <Texto style={{ color: colores.suave }}>Muéstrale al cliente cómo le quedaría un corte.</Texto>
      </View>

      {!agenda.datos && agenda.cargando ? (
        <Cargando />
      ) : agenda.error && !agenda.datos ? (
        <ErrorReintentar mensaje={agenda.error} onReintentar={agenda.recargar} />
      ) : (
        <>
          <Etiqueta>1 · ¿Para quién?</Etiqueta>
          {citas.length === 0 ? (
            <Vacio titulo="Sin clientes por atender hoy" texto="Solo puedes generar para clientes con una cita de hoy." />
          ) : (
            <View style={{ gap: 8 }}>
              {citas.map((c) => (
                <Tarjeta key={c.id_cita} seleccionada={c.id_cita === idCita} onPress={() => elegirCita(c)} style={{ paddingVertical: 12 }}>
                  <View style={estilos.fila}>
                    <View style={{ flex: 1, gap: 2 }}>
                      <Texto style={{ fontFamily: fuentes.serif, fontSize: 17 }}>{c.cliente}</Texto>
                      <Texto style={{ color: colores.suave, fontSize: 12.5 }}>
                        Hoy {c.hora_inicio} · {c.servicio}
                      </Texto>
                    </View>
                    {c.id_cita === idCita ? <Ionicons name="checkmark-circle" size={22} color={colores.tinta} /> : null}
                  </View>
                </Tarjeta>
              ))}
              <Texto style={{ color: colores.suave, fontSize: 12.5 }}>Solo clientes con cita hoy.</Texto>
            </View>
          )}

          {cita ? (
            <>
              <Etiqueta>2 · Consentimiento</Etiqueta>
              <Pressable
                onPress={() => setConsiente(!consiente)}
                accessibilityRole="checkbox"
                accessibilityState={{ checked: consiente }}
                style={estilos.consentimiento}
              >
                <Ionicons name={consiente ? 'checkbox' : 'square-outline'} size={24} color={consiente ? colores.tinta : colores.suave} />
                <Texto style={{ flex: 1, fontSize: 14, lineHeight: 20 }}>
                  El cliente aceptó que le tome una foto para generar las propuestas
                  {textoCosto ? (
                    <>
                      , y sabe que la simulación con IA <Texto style={{ fontFamily: fuentes.textoSemi }}>{textoCosto}</Texto>
                    </>
                  ) : null}
                  .
                </Texto>
              </Pressable>

              <Etiqueta>3 · Foto</Etiqueta>
              <View style={estilos.marco}>
                {foto ? (
                  <>
                    <Image source={{ uri: foto }} style={{ width: '100%', height: '100%' }} resizeMode="cover" accessibilityLabel="Foto del cliente" />
                    {analizando ? (
                      <View style={estilos.analizando}>
                        <ActivityIndicator size="large" color={colores.tinta} />
                        <Texto style={{ fontFamily: fuentes.textoSemi }}>Analizando el rostro…</Texto>
                      </View>
                    ) : (
                      <QuitarFoto onPress={quitarFoto} />
                    )}
                  </>
                ) : (
                  <View style={{ alignItems: 'center', gap: 8, padding: 24 }}>
                    <Ionicons name="person-circle-outline" size={56} color={colores.tenue} />
                    <Texto style={{ color: colores.suave, textAlign: 'center' }}>
                      {consiente ? 'Una foto de frente, con buena luz y sin gorra ni lentes.' : 'Primero marca el consentimiento del cliente.'}
                    </Texto>
                  </View>
                )}
              </View>
              <View style={{ flexDirection: 'row', gap: 10 }}>
                <Boton
                  texto={foto ? 'Otra foto' : 'Tomar foto'}
                  variante="secundario"
                  icono={<Ionicons name="camera-outline" size={18} color={colores.tinta} />}
                  onPress={() => void pedirFoto('camara')}
                  deshabilitado={!consiente || analizando}
                  style={{ flex: 1 }}
                />
                <Boton
                  texto="Galería"
                  variante="secundario"
                  icono={<Ionicons name="images-outline" size={18} color={colores.tinta} />}
                  onPress={() => void pedirFoto('galeria')}
                  deshabilitado={!consiente || analizando}
                  style={{ flex: 1 }}
                />
              </View>

              <Tarjeta onPress={() => setVentana('personalizar')}>
                <View style={estilos.fila}>
                  <Ionicons name="options-outline" size={22} color={colores.tinta} />
                  <View style={{ flex: 1, gap: 6 }}>
                    <Texto style={{ fontFamily: fuentes.textoMedio }}>Personalizar</Texto>
                    {completo ? (
                      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
                        <Chip texto={`Rostro ${ROSTROS.find((x) => x[0] === rostro)![1]}`} color="celeste" />
                        <Chip texto={`Cabello ${CABELLOS.find((x) => x[0] === cabello)![1]} ${textura}`} color="celeste" />
                      </View>
                    ) : (
                      <Texto style={{ color: colores.suave, fontSize: 13 }}>Tipo y textura del cabello</Texto>
                    )}
                  </View>
                  <Ionicons name="chevron-forward" size={18} color={colores.suave} />
                </View>
              </Tarjeta>

              {analisis?.aviso ? <Aviso tono="ambar" texto={analisis.aviso} /> : null}
              {fotoBorrada && !foto ? (
                <Aviso tono="ambar" texto={`La foto del cliente se borró tras ${MINUTOS_FOTO} minutos sin usarla. Confirma el consentimiento y toma otra.`} />
              ) : null}
              {error ? <Aviso texto={error} /> : null}
              {resultado?.analisis.estado === 'ERROR' && resultado.extra_ia ? (
                <CobroSimulacion resultado={resultado} cita={cita} quitando={quitando} onQuitar={() => void quitarSimulacion()} />
              ) : null}
              <Boton
                texto={resultado ? 'Volver a generar' : 'Generar corte'}
                icono={<Ionicons name="sparkles" size={18} color="#fff" />}
                deshabilitado={!listo}
                cargando={generando}
                onPress={generar}
              />
              {!listo ? (
                <Texto style={{ color: colores.suave, fontSize: 13 }}>
                  {!consiente ? 'Falta el consentimiento del cliente. ' : ''}
                  {!foto ? 'Falta la foto. ' : analizando ? 'Analizando la foto… ' : ''}
                  {!cabello || !textura ? 'Falta personalizar: tipo y textura del cabello.' : ''}
                </Texto>
              ) : null}
              {opciones.length > 0 ? <Boton texto="Ver sus 3 opciones" variante="secundario" onPress={() => setVentana('opciones')} /> : null}
            </>
          ) : null}
        </>
      )}

      <Hoja visible={ventana === 'personalizar'} titulo="Personalizar" onCerrar={() => setVentana(null)}>
        <SelectorCabello
          tipo={cabello}
          textura={textura}
          onTipo={(t) => {
            setCabello(t);
            setTextura(null); // cada tipo tiene sus propias texturas
          }}
          onTextura={setTextura}
        />
        {analisis && rostro ? (
          <Grupo titulo="Forma de rostro (detectada, puedes corregirla)" opciones={ROSTROS} valor={rostro} onCambio={setRostro} />
        ) : (
          <Texto style={{ color: colores.suave, fontSize: 13 }}>La forma del rostro se detecta sola al tomar la foto.</Texto>
        )}
        <Boton texto="Listo" deshabilitado={!cabello || !textura} onPress={() => setVentana(null)} />
      </Hoja>

      <Hoja
        visible={ventana === 'opciones' && mostrando === null}
        titulo={cita ? `Sus 3 opciones · ${cita.cliente}` : 'Sus 3 opciones'}
        onCerrar={() => setVentana(null)}
        pie={
          <>
            <Boton
              texto="Mostrar al cliente"
              deshabilitado={!elegida}
              onPress={() => setMostrando(Math.max(0, opciones.findIndex((o) => o.id_recomendacion === elegida)))}
            />
            <Boton texto="Guardar en su cita de hoy" variante="secundario" deshabilitado={!elegida || guardada === elegida} onPress={() => void guardar()} />
            <Boton texto="Volver a generar" variante="texto" cargando={generando} onPress={generar} />
          </>
        }
      >
        {opciones[0]?.simulada ? (
          <View style={{ alignSelf: 'flex-start' }}>
            <Chip texto="Resultados de prueba" color="ambar" />
          </View>
        ) : null}
        {resultado?.extra_ia && cita ? (
          <CobroSimulacion resultado={resultado} cita={cita} quitando={quitando} onQuitar={() => void quitarSimulacion()} />
        ) : null}
        <Texto style={{ color: colores.suave, fontSize: 13 }}>Precio referencial; confirmas el valor al cobrar.</Texto>
        {opciones.map((x, i) => (
          <OpcionIA
            key={x.id_recomendacion}
            x={x}
            activa={elegida === x.id_recomendacion}
            onPress={() => setElegida(x.id_recomendacion)}
            onAmpliar={() => setMostrando(i)}
          />
        ))}
        {error ? <Aviso texto={error} /> : null}
        {guardada && guardada === elegida ? <Aviso tono="verde" texto={`Guardada en la cita de las ${cita?.hora_inicio ?? ''} de ${cita?.cliente ?? 'el cliente'}.`} /> : null}
      </Hoja>

      <PantallaCompleta
        opciones={opciones}
        indice={mostrando}
        onIndice={setMostrando}
        onCerrar={() => setMostrando(null)}
        onElegir={(id) => {
          setElegida(id);
          setMostrando(null);
        }}
      />

      <GenerandoIA visible={generando} listas={progreso?.listas ?? 0} total={progreso?.total ?? 0} quien={cita?.cliente} />
    </Pantalla>
  );
}

/** Aviso del cobro: la simulación con IA ya quedó sumada a la cita (el barbero la puede quitar). */
function CobroSimulacion({
  resultado,
  cita,
  quitando,
  onQuitar,
}: {
  resultado: IaBarbero;
  cita: CitaPersonal;
  quitando: boolean;
  onQuitar: () => void;
}) {
  const extra = resultado.extra_ia;
  if (!extra) return null;
  return (
    <View style={estilos.cobro}>
      <Texto style={{ flex: 1, fontSize: 13, color: colores.azul }}>
        {resultado.extra_ia_nuevo ? 'Se agregó' : 'Ya estaba agregada'} a la cita de las {cita.hora_inicio}:{' '}
        <Texto style={{ fontFamily: fuentes.textoSemi, color: colores.azul }}>{extra.nombre}</Texto> · {rangoPrecio(extra.precio_min, extra.precio_max)}
      </Texto>
      <Pressable onPress={onQuitar} disabled={quitando} accessibilityRole="button" accessibilityLabel="Quitar la simulación con IA de la cita" hitSlop={8}>
        <Texto style={{ color: colores.azul, fontFamily: fuentes.textoMedio }}>{quitando ? '…' : 'Quitar'}</Texto>
      </Pressable>
    </View>
  );
}

/** Vista grande y completa de cada opción (el barbero la revisa o se la muestra al cliente), sin botones de cobro. */
function PantallaCompleta({
  opciones,
  indice,
  onIndice,
  onCerrar,
  onElegir,
}: {
  opciones: Recomendacion[];
  indice: number | null;
  onIndice: (i: number) => void;
  onCerrar: () => void;
  onElegir: (id: string) => void;
}) {
  const insets = useSafeAreaInsets();
  const x = indice !== null ? opciones[indice] : undefined;
  return (
    <Modal visible={!!x} animationType="slide" onRequestClose={onCerrar} statusBarTranslucent>
      {x && indice !== null ? (
        <View style={[estilos.completa, { paddingTop: Math.max(insets.top, 24) + 8, paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
          <View style={estilos.fila}>
            <Pressable onPress={onCerrar} accessibilityRole="button" hitSlop={12} style={{ flex: 1 }}>
              <Texto style={{ color: '#bbb', fontSize: 15 }}>‹ Volver</Texto>
            </Pressable>
            <Texto style={{ color: '#bbb', fontSize: 15 }}>
              {indice + 1} de {opciones.length}
            </Texto>
          </View>
          <View style={estilos.imagenCompleta}>
            <FotoGrande ruta={x.imagen_url} />
          </View>
          <Texto style={{ fontFamily: fuentes.serif, fontSize: 32, lineHeight: 38, color: '#fff' }}>{x.nombre}</Texto>
          <View style={{ flexDirection: 'row' }}>
            <Chip texto="Recomendado por IA" color="celeste" />
          </View>
          {x.precio_min && x.precio_max ? (
            <Texto style={{ color: '#fff', fontFamily: fuentes.textoSemi, fontSize: 15 }}>
              Precio referencial: {rangoPrecio(x.precio_min, x.precio_max)}
            </Texto>
          ) : null}
          <Texto style={{ color: '#aaa', fontSize: 12.5, lineHeight: 18 }}>
            Imagen orientativa generada por IA. El resultado final lo define tu barbero.
          </Texto>
          <FilaBotones anchoMinimo={120}>
            <Boton texto="‹ Anterior" variante="secundario" deshabilitado={indice === 0} onPress={() => onIndice(indice - 1)} />
            <Boton texto="Siguiente ›" variante="secundario" deshabilitado={indice >= opciones.length - 1} onPress={() => onIndice(indice + 1)} />
          </FilaBotones>
          <Boton texto="Elegir este corte" onPress={() => onElegir(x.id_recomendacion)} />
        </View>
      ) : null}
    </Modal>
  );
}

const estilos = StyleSheet.create({
  fila: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  consentimiento: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
    padding: 12,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
  },
  marco: {
    height: 200,
    borderRadius: radios.l,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  cobro: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    padding: 12,
    borderRadius: radios.m,
    backgroundColor: colores.azulSuave,
  },
  analizando: {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
    backgroundColor: 'rgba(250,250,248,0.85)',
  },
  completa: { flex: 1, backgroundColor: '#111', paddingHorizontal: 20, gap: 12 },
  imagenCompleta: {
    flex: 1,
    minHeight: 200,
    borderRadius: radios.l + 2,
    backgroundColor: '#2a2a28',
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
});
