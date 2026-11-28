import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Platform, StyleSheet, View } from 'react-native';
import { api } from '@/api/cliente';
import type { EstiloAdmin, ServicioAdmin } from '@/api/tipos';
import { FotoEstilo } from '@/components/Foto';
import { Hoja } from '@/components/Hoja';
import { FilaHoja } from '@/components/FilaHoja';
import { SoloJefe } from '@/components/SoloJefe';
import {
  Aviso,
  Boton,
  Campo,
  Casilla,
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
  Vacio,
} from '@/components/ui';
import { mensajeError, useCarga } from '@/hooks/useCarga';
import { dinero, duracion, rangoPrecio } from '@/lib/fechas';
import { elegirFoto } from '@/lib/imagen';
import { colores, fuentes } from '@/theme';

/** En el celular, una ventana inferior no puede abrirse mientras otra se está cerrando: se espera un instante. */
function despues(fn: () => void) {
  if (Platform.OS === 'web') fn();
  else setTimeout(fn, 350);
}

type Lista = 'servicios' | 'combos' | null;

export default function Servicios() {
  return (
    <SoloJefe>
      <Contenido />
    </SoloJefe>
  );
}

function Contenido() {
  const [parte, setParte] = useState<'servicios' | 'estilos'>('servicios');
  return (
    <Pantalla>
      <View style={{ gap: 4, paddingTop: 12 }}>
        <Etiqueta>Panel del jefe</Etiqueta>
        <Titulo>Servicios</Titulo>
      </View>
      <Segmentado
        valor={parte}
        onCambio={setParte}
        opciones={[
          { valor: 'servicios', texto: 'Servicios y precios' },
          { valor: 'estilos', texto: 'Estilos y fotos' },
        ]}
      />
      {parte === 'servicios' ? <ListaServicios /> : <ListaEstilos />}
    </Pantalla>
  );
}

// Servicios
function ListaServicios() {
  const { datos, error, cargando, recargar } = useCarga(() => api.serviciosAdmin(), []);
  const [editando, setEditando] = useState<ServicioAdmin | 'nuevo' | 'combo' | null>(null);
  const [lista, setLista] = useState<Lista>(null); // ventana con la lista completa
  const [volverA, setVolverA] = useState<Lista>(null); // al cerrar el formulario se regresa a esa lista

  useFocusEffect(
    useCallback(() => {
      void recargar();
    }, [recargar]),
  );

  if (!datos && cargando) return <Cargando />;
  if (error && !datos) return <ErrorReintentar mensaje={error} onReintentar={recargar} />;
  const sueltosLista = (datos ?? []).filter((x) => !x.combo);
  const combosLista = (datos ?? []).filter((x) => x.combo);
  return (
    <>
      <Texto style={{ color: colores.suave }}>
        Precios referenciales: el barbero cobra dentro del rango y los reportes usan lo cobrado. Los servicios activos
        también sirven como extras. Un combo es un paquete con su propio rango.
      </Texto>
      <FilaBotones anchoMinimo={150} gap={8}>
        <Boton texto="Agregar servicio" onPress={() => { setVolverA(null); setEditando('nuevo'); }} />
        <Boton texto="Crear combo" variante="secundario" onPress={() => { setVolverA(null); setEditando('combo'); }} />
      </FilaBotones>
      <View style={{ gap: 10 }}>
        <FilaHoja
          titulo="Servicios"
          cantidad={sueltosLista.length}
          resumen={resumenNombres(sueltosLista)}
          vacio="Aún no hay servicios."
          onPress={() => setLista('servicios')}
        />
        <FilaHoja
          titulo="Combos"
          cantidad={combosLista.length}
          resumen={resumenNombres(combosLista)}
          vacio="Aún no hay combos."
          onPress={() => setLista('combos')}
        />
      </View>
      <Hoja
        visible={lista !== null}
        titulo={lista === 'combos' ? 'Combos' : 'Servicios'}
        onCerrar={() => setLista(null)}
        pie={<Boton texto="Cerrar" variante="texto" onPress={() => setLista(null)} />}
      >
        <Texto style={{ color: colores.suave, fontSize: 13 }}>Toca uno para editar su rango de precio o desactivarlo.</Texto>
        {(lista === 'combos' ? combosLista : sueltosLista).map((s) => (
          <TarjetaServicio
            key={s.id_servicio}
            s={s}
            todos={datos ?? []}
            onPress={() => {
              const origen = lista;
              setLista(null);
              setVolverA(origen);
              despues(() => setEditando(s));
            }}
          />
        ))}
      </Hoja>
      <FormServicio
        servicio={editando}
        todos={datos ?? []}
        onCerrar={() => {
          setEditando(null);
          const v = volverA;
          setVolverA(null);
          if (v) despues(() => setLista(v));
        }}
        onGuardado={async () => {
          setEditando(null);
          await recargar();
          const v = volverA;
          setVolverA(null);
          if (v) despues(() => setLista(v));
        }}
      />
    </>
  );
}

/** "Corte de cabello, Barba, Otro…" para la fila compacta (una sola línea). */
function resumenNombres(l: ServicioAdmin[]): string {
  return l.map((x) => x.nombre).join(', ');
}

function TarjetaServicio({ s, todos, onPress }: { s: ServicioAdmin; todos: ServicioAdmin[]; onPress: () => void }) {
  return (
    <Tarjeta onPress={onPress} style={{ gap: 6, opacity: s.activo ? 1 : 0.6 }}>
      <View style={estilos.fila}>
        <Texto style={{ fontFamily: fuentes.serif, fontSize: 19, flex: 1 }}>{s.nombre}</Texto>
        {s.combo ? <Chip texto="Combo" color="celeste" /> : null}
        {s.simulacion_ia ? <Chip texto="Simulación IA" color="celeste" /> : null}
        {!s.activo ? <Chip texto="Inactivo" color="gris" /> : null}
      </View>
      <Texto style={{ color: colores.suave }}>
        {duracion(s.duracion_minutos)} · {s.personalizado ? 'Precio lo define el barbero' : rangoPrecio(s.precio_min, s.precio_max)}
      </Texto>
      {s.combo ? (
        <Texto style={{ color: colores.suave, fontSize: 13 }}>
          Incluye: {s.incluye.map((id) => todos.find((x) => x.id_servicio === id)?.nombre ?? '—').join(' + ')}
        </Texto>
      ) : null}
    </Tarjeta>
  );
}

function leerPrecio(t: string): number | null {
  const v = t.trim().replace(',', '.');
  if (!/^\d{1,4}(\.\d{1,2})?$/.test(v)) return null;
  return Number(v);
}

function FormServicio({
  servicio,
  todos,
  onCerrar,
  onGuardado,
}: {
  servicio: ServicioAdmin | 'nuevo' | 'combo' | null;
  todos: ServicioAdmin[];
  onCerrar: () => void;
  onGuardado: () => Promise<void>;
}) {
  const existente = servicio && servicio !== 'nuevo' && servicio !== 'combo' ? servicio : null;
  const esCombo = servicio === 'combo' || !!existente?.combo;
  const [nombre, setNombre] = useState('');
  const [min, setMin] = useState('');
  const [pMin, setPMin] = useState('');
  const [pMax, setPMax] = useState('');
  const [elegidos, setElegidos] = useState<string[]>([]);
  const [esIa, setEsIa] = useState(false);
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setEsIa(existente?.simulacion_ia ?? false);
    setNombre(existente?.nombre ?? '');
    setMin(existente ? String(existente.duracion_minutos) : '30');
    setPMin(existente ? String(Number(existente.precio_min)) : '');
    setPMax(existente ? String(Number(existente.precio_max)) : '');
    setElegidos(existente?.incluye ?? []);
    setError(null);
  }, [servicio]);

  const personalizado = !!existente?.personalizado;
  const minutos = Number(min);
  // La simulación con IA es la única que puede durar 0 minutos (no ocupa agenda).
  const minutosOk = esCombo || (/^\d{1,3}$/.test(min) && minutos >= (esIa ? 0 : 5) && minutos <= 480);
  const minNum = leerPrecio(pMin);
  const maxNum = leerPrecio(pMax);
  const rangoOk = minNum !== null && maxNum !== null && maxNum >= minNum;
  const precioOk = personalizado || rangoOk;
  const nombreOk = personalizado || nombre.trim().length >= 2;
  const sueltos = todos.filter((x) => !x.combo && !x.personalizado && !x.simulacion_ia && (x.activo || elegidos.includes(x.id_servicio)));
  const comps = sueltos.filter((x) => elegidos.includes(x.id_servicio));
  const sumaMin = comps.reduce((t, x) => t + x.duracion_minutos, 0);
  const sumaPrecio = comps.reduce((t, x) => t + Number(x.precio), 0);
  const sumaMinP = comps.reduce((t, x) => t + Number(x.precio_min), 0);
  const sumaMaxP = comps.reduce((t, x) => t + Number(x.precio_max), 0);
  const compsOk = !esCombo || comps.length >= 2;
  const valido = nombreOk && minutosOk && precioOk && compsOk;
  const promedio = rangoOk ? (minNum! + maxNum!) / 2 : null;

  async function ejecutar(accion: () => Promise<unknown>) {
    setTrabajando(true);
    setError(null);
    try {
      await accion();
      await onGuardado();
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  function guardar() {
    if (!existente) {
      return ejecutar(() =>
        api.crearServicio(
          esCombo
            ? { nombre: nombre.trim(), precio_min: minNum!, precio_max: maxNum!, combo_de: elegidos }
            : { nombre: nombre.trim(), duracion_minutos: minutos, precio_min: minNum!, precio_max: maxNum!, ...(esIa ? { simulacion_ia: true } : {}) },
        ),
      );
    }
    return ejecutar(() =>
      api.editarServicio(
        existente.id_servicio,
        personalizado
          ? { duracion_minutos: minutos }
          : esCombo
            ? { nombre: nombre.trim(), precio_min: minNum!, precio_max: maxNum!, combo_de: elegidos }
            : {
                nombre: nombre.trim(),
                duracion_minutos: minutos,
                precio_min: minNum!,
                precio_max: maxNum!,
                ...(esIa !== existente.simulacion_ia ? { simulacion_ia: esIa } : {}),
              },
      ),
    );
  }

  const titulo = esCombo ? (existente ? 'Editar combo' : 'Nuevo combo') : existente ? 'Editar servicio' : 'Nuevo servicio';
  return (
    <Hoja visible={!!servicio} titulo={titulo} onCerrar={() => !trabajando && onCerrar()}>
      {personalizado ? (
        <Aviso tono="ambar" texto="Su precio lo define el barbero en cada cita. Aquí solo cambias la duración." />
      ) : null}
      {!personalizado ? (
        <Campo etiqueta="Nombre" value={nombre} onChangeText={setNombre} maxLength={60} placeholder={esCombo ? 'Ej. Corte + barba' : 'Ej. Perfilado de cejas'} />
      ) : null}
      {esCombo ? (
        <>
          <Etiqueta>Qué incluye (elige al menos 2)</Etiqueta>
          <View style={{ gap: 4 }}>
            {sueltos.map((x) => (
              <Casilla
                key={x.id_servicio}
                texto={`${x.nombre} · ${duracion(x.duracion_minutos)} · ${rangoPrecio(x.precio_min, x.precio_max)}`}
                activa={elegidos.includes(x.id_servicio)}
                onPress={() =>
                  setElegidos(elegidos.includes(x.id_servicio) ? elegidos.filter((i) => i !== x.id_servicio) : [...elegidos, x.id_servicio])
                }
              />
            ))}
          </View>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>
            {comps.length >= 2
              ? `Duración del combo: ${duracion(sumaMin)} (suma de sus servicios). Sueltos suman ${rangoPrecio(String(sumaMinP), String(sumaMaxP))}.`
              : 'La duración del combo es la suma de sus servicios.'}
          </Texto>
        </>
      ) : (
        <Campo etiqueta="Duración (minutos)" value={min} onChangeText={(t) => setMin(t.replace(/\D/g, ''))} keyboardType="number-pad" maxLength={3}
          error={min.length > 0 && !minutosOk ? (esIa ? 'Entre 0 y 480 minutos.' : 'Entre 5 y 480 minutos.') : null} />
      )}
      {!esCombo && !personalizado && !(existente && (existente.incluye_cabello || existente.incluye_barba)) ? (
        <>
          <Casilla texto="Es la simulación con IA" activa={esIa} onPress={() => setEsIa(!esIa)} />
          {esIa ? (
            <Texto style={{ color: colores.suave, fontSize: 13 }}>
              Se suma sola a la cita cuando el barbero genera cortes con IA. Con 0 minutos no ocupa agenda; con rango $0 a $0
              no se cobra. Solo un servicio puede ser este y no se ofrece al reservar.
            </Texto>
          ) : null}
        </>
      ) : null}
      {!personalizado ? (
        <>
          <Etiqueta>{esCombo ? 'Rango de precio del combo ($)' : 'Rango de precio ($)'}</Etiqueta>
          <View style={{ flexDirection: 'row', gap: 10 }}>
            <View style={{ flex: 1 }}>
              <Campo etiqueta="Mínimo" value={pMin} onChangeText={setPMin} keyboardType="decimal-pad" maxLength={7} placeholder="Ej. 5"
                error={pMin.length > 0 && minNum === null ? 'Precio no válido.' : null} />
            </View>
            <View style={{ flex: 1 }}>
              <Campo etiqueta="Máximo" value={pMax} onChangeText={setPMax} keyboardType="decimal-pad" maxLength={7} placeholder="Ej. 7"
                error={pMax.length > 0 && maxNum === null ? 'Precio no válido.' : null} />
            </View>
          </View>
          {minNum !== null && maxNum !== null && maxNum < minNum ? (
            <Aviso texto="El máximo no puede ser menor que el mínimo." />
          ) : null}
          {rangoOk ? (
            <Texto style={{ color: colores.suave, fontSize: 13 }}>
              El cliente verá {rangoPrecio(String(minNum), String(maxNum))}. El barbero cobrará un valor dentro de ese rango; si suma
              extras, los rangos se suman. Promedio: {dinero(String(promedio))}.
            </Texto>
          ) : null}
          {esCombo && rangoOk && comps.length >= 2 ? (
            promedio! < sumaPrecio ? (
              <Aviso tono="verde" texto={`Ahorro aproximado: ${dinero(String(sumaPrecio - promedio!))} frente a pedirlos sueltos (promedios).`} />
            ) : (
              <Aviso tono="ambar" texto="Sin ahorro: cuesta igual o más que pedirlos sueltos." />
            )
          ) : null}
        </>
      ) : null}
      {error ? <Aviso texto={error} /> : null}
      <Boton texto="Guardar" cargando={trabajando} deshabilitado={!valido} onPress={guardar} />
      {existente ? (
        <Boton
          texto={existente.activo ? 'Desactivar (ya no se podrá reservar)' : 'Volver a activar'}
          variante={existente.activo ? 'peligro' : 'secundario'}
          deshabilitado={trabajando}
          onPress={() => ejecutar(() => api.editarServicio(existente.id_servicio, { activo: !existente.activo }))}
        />
      ) : null}
      <Boton texto="Cancelar" variante="texto" onPress={onCerrar} deshabilitado={trabajando} />
    </Hoja>
  );
}

// Estilos y fotos
function ListaEstilos() {
  const { datos, error, cargando, recargar } = useCarga(() => api.estilosAdmin(), []);
  const [elegido, setElegido] = useState<EstiloAdmin | 'nuevo' | null>(null);
  const [verLista, setVerLista] = useState(false);
  const [volver, setVolver] = useState(false);

  useFocusEffect(
    useCallback(() => {
      void recargar();
    }, [recargar]),
  );

  if (!datos && cargando) return <Cargando />;
  if (error && !datos) return <ErrorReintentar mensaje={error} onReintentar={recargar} />;
  return (
    <>
      <Texto style={{ color: colores.suave }}>
        Las ven los clientes al elegir su corte y el barbero en la cita.
      </Texto>
      <Boton texto="Agregar estilo" onPress={() => { setVolver(false); setElegido('nuevo'); }} />
      {datos?.length === 0 ? (
        <Vacio titulo="Aún no hay estilos" texto="Agrega el primero para que los clientes puedan elegirlo." />
      ) : (
        <FilaHoja
          titulo="Estilos de corte"
          cantidad={datos?.length ?? 0}
          resumen={(datos ?? []).map((e) => e.nombre).join(', ')}
          onPress={() => setVerLista(true)}
        />
      )}
      <Hoja
        visible={verLista}
        titulo="Estilos de corte"
        onCerrar={() => setVerLista(false)}
        pie={<Boton texto="Cerrar" variante="texto" onPress={() => setVerLista(false)} />}
      >
        <Texto style={{ color: colores.suave, fontSize: 13 }}>Toca uno para cambiar su foto o desactivarlo.</Texto>
        {datos?.map((e) => (
          <Tarjeta
            key={e.id_estilo}
            onPress={() => {
              setVerLista(false);
              setVolver(true);
              despues(() => setElegido(e));
            }}
            style={{ opacity: e.activo ? 1 : 0.6 }}
          >
            <View style={estilos.filaFoto}>
              <FotoEstilo ruta={e.imagen_url} />
              <View style={{ flex: 1, gap: 4 }}>
                <Texto style={{ fontFamily: fuentes.serif, fontSize: 19 }}>{e.nombre}</Texto>
                <View style={{ flexDirection: 'row', gap: 6 }}>
                  <Chip texto={e.zona === 'CABELLO' ? 'Cabello' : 'Barba'} color="celeste" />
                  {!e.tiene_imagen ? <Chip texto="Sin foto" color="ambar" /> : null}
                  {!e.activo ? <Chip texto="Inactivo" color="gris" /> : null}
                </View>
              </View>
            </View>
          </Tarjeta>
        ))}
      </Hoja>
      <FormEstilo
        estilo={elegido}
        onCerrar={() => {
          setElegido(null);
          if (volver) despues(() => setVerLista(true));
          setVolver(false);
        }}
        onCambio={async (cerrar) => {
          if (cerrar) {
            setElegido(null);
            if (volver) despues(() => setVerLista(true));
            setVolver(false);
          }
          await recargar();
        }}
      />
    </>
  );
}

function FormEstilo({
  estilo,
  onCerrar,
  onCambio,
}: {
  estilo: EstiloAdmin | 'nuevo' | null;
  onCerrar: () => void;
  onCambio: (cerrar: boolean) => Promise<void>;
}) {
  const [actual, setActual] = useState<EstiloAdmin | null>(null);
  const [nombre, setNombre] = useState('');
  const [zona, setZona] = useState<'CABELLO' | 'BARBA'>('CABELLO');
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nuevo = estilo === 'nuevo';

  useEffect(() => {
    const e = estilo && estilo !== 'nuevo' ? estilo : null;
    setActual(e);
    setNombre(e?.nombre ?? '');
    setZona(e?.zona ?? 'CABELLO');
    setError(null);
  }, [estilo]);

  async function ejecutar(accion: () => Promise<EstiloAdmin | void>, cerrar: boolean) {
    setTrabajando(true);
    setError(null);
    try {
      const r = await accion();
      if (r) setActual(r);
      await onCambio(cerrar);
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  async function cambiarFoto() {
    if (!actual) return;
    setError(null);
    let foto;
    try {
      foto = await elegirFoto();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No pudimos abrir la foto.');
      return;
    }
    if (!foto) return;
    await ejecutar(() => api.subirImagenEstilo(actual.id_estilo, foto.tipo, foto.base64), false);
  }

  const nombreOk = nombre.trim().length >= 2;
  return (
    <Hoja visible={!!estilo} titulo={nuevo ? 'Nuevo estilo' : 'Editar estilo'} onCerrar={() => !trabajando && onCerrar()}>
      {actual ? (
        <View style={{ alignItems: 'center', gap: 10 }}>
          <FotoEstilo ruta={actual.imagen_url} tamano={160} />
          <FilaBotones anchoMinimo={140} gap={8} style={{ alignSelf: 'stretch' }}>
            <Boton texto={actual.tiene_imagen ? 'Cambiar foto' : 'Subir foto'} variante="secundario" cargando={trabajando} onPress={cambiarFoto} />
            {actual.tiene_imagen ? (
              <Boton texto="Quitar foto" variante="peligro" deshabilitado={trabajando} onPress={() => ejecutar(() => api.quitarImagenEstilo(actual.id_estilo), false)} />
            ) : null}
          </FilaBotones>
        </View>
      ) : (
        <Texto style={{ color: colores.suave, fontSize: 13 }}>Primero crea el estilo; después podrás subirle una foto.</Texto>
      )}
      <Campo etiqueta="Nombre" value={nombre} onChangeText={setNombre} maxLength={60} placeholder="Ej. Degradado alto" />
      <Etiqueta>Zona</Etiqueta>
      <Segmentado
        valor={zona}
        onCambio={setZona}
        opciones={[
          { valor: 'CABELLO', texto: 'Cabello' },
          { valor: 'BARBA', texto: 'Barba' },
        ]}
      />
      {error ? <Aviso texto={error} /> : null}
      <Boton
        texto="Guardar"
        cargando={trabajando}
        deshabilitado={!nombreOk}
        onPress={() =>
          nuevo
            ? ejecutar(() => api.crearEstilo(nombre.trim(), zona), true)
            : ejecutar(() => api.editarEstilo(actual!.id_estilo, { nombre: nombre.trim(), zona }), true)
        }
      />
      {actual ? (
        <Boton
          texto={actual.activo ? 'Desactivar (los clientes ya no lo ven)' : 'Volver a activar'}
          variante={actual.activo ? 'peligro' : 'secundario'}
          deshabilitado={trabajando}
          onPress={() => ejecutar(() => api.editarEstilo(actual.id_estilo, { activo: !actual.activo }), true)}
        />
      ) : null}
      <Boton texto="Cerrar" variante="texto" onPress={onCerrar} deshabilitado={trabajando} />
    </Hoja>
  );
}

const estilos = StyleSheet.create({
  fila: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  filaFoto: { flexDirection: 'row', alignItems: 'center', gap: 14 },
});
