import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Image, Pressable, StyleSheet, View } from 'react-native';
import { api, ErrorApi } from '@/api/cliente';
import { useCatalogo } from '@/api/CatalogoContext';
import type { DatosIA, FormaRostro, IaAnalisis, IaEstado, Recomendacion, TexturaCabello, TipoCabello } from '@/api/tipos';
import { DetalleEstilo } from '@/components/DetalleEstilo';
import { FotoEstilo } from '@/components/Foto';
import { Hoja } from '@/components/Hoja';
import { CABELLOS, GenerandoIA, Grupo, QuitarFoto, ROSTROS, SelectorCabello } from '@/components/IaComunes';
import { PrecioReferencial } from '@/components/PrecioReferencial';
import { Aviso, Boton, Chip, Etiqueta, Pantalla, Segmentado, Tarjeta, Texto, Titulo } from '@/components/ui';
import { useCarga } from '@/hooks/useCarga';
import { MINUTOS_FOTO, useFotoEfimera } from '@/hooks/useFotoEfimera';
import { esperarGeneracion, mensajeIA } from '@/lib/ia';
import { fotoRostro } from '@/lib/imagen';
import { alternarServicio, incluyeCabello, motivoBloqueo, useReserva } from '@/reserva/ReservaContext';
import { colores, fuentes, radios } from '@/theme';

type Ventana = 'personalizar' | 'opciones' | null;

/** Día (YYYY-MM-DD) de una fecha con hora, en la zona de la barbería. */
function diaLocal(iso: string, zona: string): string {
  try {
    return new Date(iso).toLocaleDateString('en-CA', { timeZone: zona });
  } catch {
    return iso.slice(0, 10);
  }
}

function diasEntre(a: string, b: string): number {
  return Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / 86400000);
}

function etiquetaDia(dia: string, hoy: string): string {
  const n = diasEntre(dia, hoy);
  if (n <= 0) return 'HOY';
  if (n === 1) return 'AYER';
  return `HACE ${n} DÍAS`;
}

export default function EstiloIA() {
  const router = useRouter();
  const { catalogo } = useCatalogo();
  const { r, cambiar, cambiarYLimpiarHora } = useReserva();
  const [foto, setFoto] = useState<string | null>(null);
  const [analisis, setAnalisis] = useState<IaAnalisis | null>(null); // lo que midió el modelo en la foto
  const [analizando, setAnalizando] = useState(false);
  const [rostro, setRostro] = useState<FormaRostro | null>(null); // la detectada (la persona puede corregirla)
  const [cabello, setCabello] = useState<TipoCabello | null>(null);
  const [textura, setTextura] = useState<TexturaCabello | null>(null);
  const [progreso, setProgreso] = useState<IaEstado | null>(null);
  const [ventana, setVentana] = useState<Ventana>(null);
  const [pestana, setPestana] = useState<'ultimas' | 'anteriores'>('ultimas');
  const [detalle, setDetalle] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [generando, setGenerando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [generado, setGenerado] = useState(false);
  const [fotoBorrada, setFotoBorrada] = useState(false); // la foto se borró sola por tiempo: se avisa hasta la próxima foto
  const [lista, setLista] = useState<Recomendacion[]>([]);
  const previas = useCarga(() => api.recomendaciones(), []);
  const temporizador = useRef<ReturnType<typeof setTimeout> | null>(null);
  const vivo = useRef(true);

  useFocusEffect(
    useCallback(() => {
      void previas.recargar();
    }, [previas.recargar]), // eslint-disable-line react-hooks/exhaustive-deps
  );
  useEffect(() => {
    if (previas.datos) setLista(previas.datos);
  }, [previas.datos]);
  useEffect(() => {
    vivo.current = true;
    return () => {
      vivo.current = false;
      if (temporizador.current) clearTimeout(temporizador.current);
    };
  }, []);

  const completo = !!(rostro && cabello && textura);
  const listo = !!analisis && !analizando && completo;
  const hoy = catalogo.barberia.hoy;
  const zona = catalogo.barberia.zona_horaria;

  // La lista viene de la más nueva a la más vieja; la primera generación son «Últimas 3».
  const idUltima = lista[0]?.id_analisis ?? null;
  const ultimas = useMemo(() => lista.filter((x) => (idUltima ? x.id_analisis === idUltima : false)), [lista, idUltima]);
  const favoritas = useMemo(() => lista.filter((x) => x.favorita), [lista]);
  const anteriores = useMemo(() => {
    const grupos: { dia: string; items: Recomendacion[] }[] = [];
    for (const x of lista) {
      if (x.favorita || (idUltima && x.id_analisis === idUltima)) continue;
      const dia = diaLocal(x.fecha, zona);
      const g = grupos.find((y) => y.dia === dia);
      if (g) g.items.push(x);
      else grupos.push({ dia, items: [x] });
    }
    return grupos;
  }, [lista, idUltima, zona]);
  const hayAnteriores = favoritas.length > 0 || anteriores.length > 0;
  const actual = detalle ? (lista.find((x) => x.id_recomendacion === detalle) ?? null) : null;

  /** Toma o elige la foto y de inmediato la analiza: el modelo mide la forma del rostro. */
  async function pedirFoto(origen: 'camara' | 'galeria') {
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
        const a = await api.analizarIA({ tipo: f.tipo, datos_base64: f.base64 });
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

  /** Quita la foto (y lo que se midió en ella) para empezar de nuevo; tus opciones ya generadas se conservan.
   *  También se borra del servidor: la selfie no se guarda más de lo que dura el flujo. */
  function quitarFoto() {
    if (generando || analizando) return;
    setFoto(null);
    setAnalisis(null);
    setRostro(null);
    setError(null);
    void api.quitarFotoIA().catch(() => {}); // si falla, el servidor la borra solo a los 30 minutos
  }

  /** Reinicia el flujo de Estilo IA (la foto ya no existe: venció o el servidor la borró). Las opciones generadas se quedan. */
  function reiniciarFlujo() {
    setFoto(null);
    setAnalisis(null);
    setRostro(null);
    setCabello(null);
    setTextura(null);
    setProgreso(null);
    setGenerado(false);
    setError(null);
    setFotoBorrada(true);
    void api.quitarFotoIA().catch(() => {});
  }

  // Pasados 30 minutos sin actividad (con la app abierta o cerrada) la foto se borra y el flujo vuelve a empezar.
  useFotoEfimera(!!foto, generando || analizando, `${analisis?.id_analisis}|${progreso?.id_analisis}|${progreso?.estado}`, reiniciarFlujo);

  async function generar() {
    if (!listo || generando || !analisis || !cabello || !textura) return;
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
      const inicial = await api.generarIA(datos);
      setProgreso(inicial);
      const fin =
        inicial.estado === 'PENDIENTE'
          ? await esperarGeneracion(() => api.estadoIA(inicial.id_analisis), setProgreso, () => vivo.current)
          : inicial;
      if (!fin || !vivo.current) return;
      if (fin.estado === 'ERROR') {
        setError(fin.error ?? 'No pudimos generar las imágenes. Inténtalo de nuevo.');
        return;
      }
      setGenerado(true);
      setPestana('ultimas');
      await previas.recargar();
      setVentana('opciones');
    } catch (e) {
      if (!vivo.current) return;
      if (e instanceof ErrorApi && e.estado === 410) reiniciarFlujo(); // el servidor ya había borrado la foto
      else setError(mensajeIA(e));
    } finally {
      if (vivo.current) setGenerando(false);
    }
  }

  async function alternarFavorita(x: Recomendacion) {
    const nueva = !x.favorita;
    setLista((l) => l.map((y) => (y.id_recomendacion === x.id_recomendacion ? { ...y, favorita: nueva } : y)));
    try {
      await api.marcarFavorita(x.id_recomendacion, nueva);
      if (nueva) {
        setAviso('★ Guardado en favoritos');
        if (temporizador.current) clearTimeout(temporizador.current);
        temporizador.current = setTimeout(() => setAviso(null), 2200);
      } else {
        setAviso(null);
      }
    } catch (e) {
      setLista((l) => l.map((y) => (y.id_recomendacion === x.id_recomendacion ? { ...y, favorita: x.favorita } : y)));
      setError(mensajeIA(e));
    }
  }

  /** Va directo a Agendar con el estilo y el servicio de corte ya elegidos. */
  function usarEnCita(id: string) {
    const { servicios } = catalogo;
    const tieneCorte = incluyeCabello(servicios, r.idsServicio);
    const cortes = servicios.filter((s) => !s.combo && !s.personalizado && s.incluye_cabello);
    const corte = cortes.find((s) => /corte de cabello/i.test(s.nombre)) ?? cortes.find((s) => !s.incluye_barba) ?? cortes[0];
    // Mismo bloqueo que en la reserva: si el corte no entra (por ejemplo, ya hay 6 servicios), no se aplica a medias.
    const motivo = !tieneCorte && corte ? motivoBloqueo(servicios, r.idsServicio, corte) : null;
    if (motivo) {
      setDetalle(null);
      setVentana(null);
      setError(`No se agregó el corte a tu cita: ${motivo}. Ajusta tus servicios en Agendar.`);
      return;
    }
    setDetalle(null);
    setVentana(null);
    if (tieneCorte) {
      cambiar({ idRecomendacion: id, idEstilo: null });
    } else {
      cambiarYLimpiarHora({
        idRecomendacion: id,
        idEstilo: null,
        ...(corte ? { idsServicio: alternarServicio(servicios, r.idsServicio, corte.id_servicio) } : {}),
      });
    }
    router.navigate('/inicio');
  }

  const ancho = lista.length > 0 || generado ? 196 : 220;
  const alto = Math.round((ancho * 4) / 3);

  function Fila({ x }: { x: Recomendacion }) {
    return (
      <Tarjeta onPress={() => setDetalle(x.id_recomendacion)} etiquetaAccesible={`Ver ${x.nombre} en grande`}>
        <View style={estilos.fila}>
          <FotoEstilo ruta={x.imagen_url} tamano={60} retrato />
          <View style={{ flex: 1, gap: 2 }}>
            <Texto style={{ fontFamily: fuentes.textoSemi, fontSize: 15 }}>{x.nombre}</Texto>
            <Texto style={{ color: colores.suave, fontSize: 13 }} numberOfLines={2}>
              {x.descripcion}
            </Texto>
            <PrecioReferencial x={x} />
          </View>
          <Pressable
            onPress={() => void alternarFavorita(x)}
            hitSlop={8}
            accessibilityRole="button"
            accessibilityLabel={x.favorita ? 'Quitar de favoritos' : 'Guardar como favorito'}
            style={[estilos.estrella, x.favorita && { backgroundColor: colores.ambarSuave, borderColor: colores.ambar }]}
          >
            <Ionicons name={x.favorita ? 'star' : 'star-outline'} size={18} color={x.favorita ? colores.ambar : colores.suave} />
          </Pressable>
        </View>
      </Tarjeta>
    );
  }

  return (
    <Pantalla>
      <View style={{ gap: 4, paddingTop: 4 }}>
        <Titulo>Estilo IA</Titulo>
        <Texto style={{ color: colores.suave }}>Sube tu foto y descubre qué corte te va mejor.</Texto>
      </View>

      <View style={{ alignItems: 'center' }}>
        <View style={[estilos.marco, { width: ancho, height: alto }]}>
          {foto ? (
            <>
              <Image source={{ uri: foto }} style={estilos.foto} resizeMode="cover" accessibilityLabel="Tu foto" />
              {analizando ? (
                <View style={estilos.analizando}>
                  <ActivityIndicator size="large" color={colores.tinta} />
                  <Texto style={{ fontFamily: fuentes.textoSemi }}>Analizando tu rostro…</Texto>
                </View>
              ) : (
                <QuitarFoto onPress={quitarFoto} />
              )}
            </>
          ) : (
            <View style={{ alignItems: 'center', gap: 12, padding: 16 }}>
              <View style={estilos.ovalo} />
              <Texto style={{ color: colores.suave, textAlign: 'center', fontSize: 13 }}>Foto de frente, con todo el cabello</Texto>
            </View>
          )}
        </View>
      </View>
      <View style={{ flexDirection: 'row', gap: 10 }}>
        <Boton
          texto={foto ? 'Otra foto' : 'Tomar foto'}
          variante="secundario"
          icono={<Ionicons name="camera-outline" size={18} color={colores.tinta} />}
          onPress={() => void pedirFoto('camara')}
          style={{ flex: 1 }}
        />
        <Boton
          texto="Galería"
          variante="secundario"
          icono={<Ionicons name="images-outline" size={18} color={colores.tinta} />}
          onPress={() => void pedirFoto('galeria')}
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
              <Texto style={{ color: colores.suave, fontSize: 13 }}>Tipo y textura de tu cabello</Texto>
            )}
          </View>
          <Ionicons name="chevron-forward" size={18} color={colores.suave} />
        </View>
      </Tarjeta>

      {analisis?.aviso ? <Aviso tono="ambar" texto={analisis.aviso} /> : null}
      {fotoBorrada && !foto ? (
        <Aviso tono="ambar" texto={`Por privacidad, borramos tu foto tras ${MINUTOS_FOTO} minutos sin usarla. Toma otra.`} />
      ) : null}
      {error ? <Aviso texto={error} /> : null}
      <Boton
        texto={generado ? 'Volver a generar' : 'Generar corte'}
        icono={<Ionicons name="sparkles" size={18} color="#fff" />}
        deshabilitado={!listo}
        cargando={generando}
        onPress={generar}
      />
      {!listo ? (
        <Texto style={{ color: colores.suave, fontSize: 13 }}>
          {!foto ? 'Falta tu foto. ' : analizando ? 'Analizando tu foto… ' : ''}
          {!cabello || !textura ? 'Falta personalizar: tipo y textura de tu cabello.' : ''}
        </Texto>
      ) : null}

      {lista.length > 0 ? (
        <Tarjeta onPress={() => setVentana('opciones')} etiquetaAccesible="Tus opciones">
          <View style={estilos.fila}>
            <View style={{ flexDirection: 'row', gap: 4 }}>
              {(ultimas.length > 0 ? ultimas : lista).slice(0, 3).map((x) => (
                <FotoEstilo key={x.id_recomendacion} ruta={x.imagen_url} tamano={36} retrato />
              ))}
            </View>
            <View style={{ flex: 1 }}>
              <Texto style={{ fontFamily: fuentes.textoSemi }}>Tus opciones</Texto>
              <Texto style={{ color: colores.suave, fontSize: 13 }}>
                {Math.min(3, (ultimas.length > 0 ? ultimas : lista).length)} cortes ·{' '}
                {etiquetaDia(diaLocal(lista[0].fecha, zona), hoy).toLowerCase()}
              </Texto>
            </View>
            <Ionicons name="chevron-forward" size={18} color={colores.suave} />
          </View>
        </Tarjeta>
      ) : null}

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
          <Texto style={{ color: colores.suave, fontSize: 13 }}>La forma de tu rostro se detecta sola al subir tu foto.</Texto>
        )}
        <Boton texto="Listo" deshabilitado={!cabello || !textura} onPress={() => setVentana(null)} />
      </Hoja>

      <Hoja visible={ventana === 'opciones' && !actual} titulo="Tus opciones" onCerrar={() => setVentana(null)}>
        <Segmentado
          valor={pestana}
          onCambio={setPestana}
          opciones={[
            { valor: 'ultimas', texto: 'Últimas 3' },
            { valor: 'anteriores', texto: 'Anteriores', deshabilitada: !hayAnteriores },
          ]}
        />
        {pestana === 'ultimas' ? (
          <>
            {ultimas[0]?.simulada ? (
              <View style={{ alignSelf: 'flex-start' }}>
                <Chip texto="Resultados de prueba" color="ambar" />
              </View>
            ) : null}
            <Texto style={{ color: colores.suave, fontSize: 13 }}>
              Toca una para verla en grande. El precio es referencial; tu barbero confirma el valor final.
            </Texto>
            {ultimas.map((x) => (
              <Fila key={x.id_recomendacion} x={x} />
            ))}
            <Boton texto="Volver a generar" variante="texto" cargando={generando} onPress={generar} deshabilitado={!listo} />
          </>
        ) : (
          <>
            {favoritas.length > 0 ? <Etiqueta>★ Favoritos</Etiqueta> : null}
            {favoritas.map((x) => (
              <Fila key={x.id_recomendacion} x={x} />
            ))}
            {anteriores.map((g) => (
              <View key={g.dia} style={{ gap: 10 }}>
                <Etiqueta>{etiquetaDia(g.dia, hoy)}</Etiqueta>
                {g.items.map((x) => (
                  <Fila key={x.id_recomendacion} x={x} />
                ))}
              </View>
            ))}
          </>
        )}
      </Hoja>

      <DetalleEstilo
        visible={!!actual}
        onCerrar={() => {
          setDetalle(null);
          setAviso(null);
        }}
        nombre={actual?.nombre ?? ''}
        imagen={actual?.imagen_url}
        descripcion={actual?.descripcion}
        ia
        precio={actual ? <PrecioReferencial x={actual} /> : null}
      >
        <Boton texto="Elegir para mi cita" onPress={() => actual && usarEnCita(actual.id_recomendacion)} />
        <Boton
          texto={actual?.favorita ? '★ En favoritos · Quitar' : '☆ Guardar como favorito'}
          variante="secundario"
          onPress={() => actual && void alternarFavorita(actual)}
        />
        {aviso ? <Aviso tono="verde" texto={aviso} /> : null}
      </DetalleEstilo>

      <GenerandoIA visible={generando} listas={progreso?.listas ?? 0} total={progreso?.total ?? 0} />
    </Pantalla>
  );
}

const estilos = StyleSheet.create({
  marco: {
    borderRadius: radios.l,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  foto: { width: '100%', height: '100%' },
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
  ovalo: {
    width: 96,
    height: 128,
    borderRadius: 64,
    borderWidth: 2,
    borderStyle: 'dashed',
    borderColor: colores.tenue,
  },
  fila: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  estrella: {
    width: 36,
    height: 36,
    borderRadius: 18,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colores.superficie,
  },
});
