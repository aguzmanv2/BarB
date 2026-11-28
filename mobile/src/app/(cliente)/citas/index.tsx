import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { Ionicons } from '@expo/vector-icons';
import { Pressable, StyleSheet, View } from 'react-native';
import { api } from '@/api/cliente';
import { useCatalogo } from '@/api/CatalogoContext';
import type { Cita, EstadoCita } from '@/api/tipos';
import { DetalleEstilo } from '@/components/DetalleEstilo';
import { FotoEstilo } from '@/components/Foto';
import { Hoja } from '@/components/Hoja';
import { ListaServicios } from '@/components/ListaServicios';
import { SelectorHorario, type CambioHorario } from '@/components/SelectorHorario';
import { Aviso, Boton, Campo, Cargando, Chip, ErrorReintentar, Etiqueta, FilaBotones, Pantalla, Segmentado, Tarjeta, Texto, Titulo, Vacio } from '@/components/ui';
import { mensajeError, useCarga } from '@/hooks/useCarga';
import { fechaLarga, fechaRelativa, rangoPrecio } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

const ESTADOS: Record<EstadoCita, { texto: string; color: 'ambar' | 'verde' | 'rojo' | 'gris' }> = {
  POR_ATENDER: { texto: 'Por atender', color: 'ambar' },
  ATENDIDO: { texto: 'Atendido', color: 'verde' },
  NO_ASISTIO: { texto: 'No asististe', color: 'rojo' },
  CANCELADA: { texto: 'Cancelada', color: 'gris' },
};

export default function MisCitas() {
  const router = useRouter();
  const { catalogo } = useCatalogo();
  const [tab, setTab] = useState<'proximas' | 'historial'>('proximas');
  const { datos, error, cargando, recargar } = useCarga(() => api.misCitas(tab), [tab]);
  const [aCancelar, setACancelar] = useState<Cita | null>(null);
  const [motivo, setMotivo] = useState('');
  const [cancelando, setCancelando] = useState(false);
  const [errorCancelar, setErrorCancelar] = useState<string | null>(null);
  const [aReprogramar, setAReprogramar] = useState<Cita | null>(null);
  // Cita cuyo estilo (tipo de corte o imagen IA) se ve en grande.
  const [verEstilo, setVerEstilo] = useState<Cita | null>(null);

  // Al volver de reprogramar o de reservar, la lista se refresca.
  useFocusEffect(
    useCallback(() => {
      void recargar();
    }, [recargar]),
  );

  async function cancelar() {
    if (!aCancelar) return;
    setCancelando(true);
    setErrorCancelar(null);
    try {
      await api.cancelar(aCancelar.id_cita, motivo.trim() || null);
      setACancelar(null);
      setMotivo('');
      await recargar();
    } catch (e) {
      setErrorCancelar(mensajeError(e));
    } finally {
      setCancelando(false);
    }
  }

  return (
    <Pantalla>
      <View style={{ gap: 12, paddingTop: 12 }}>
        <Titulo>Mis citas</Titulo>
        <Segmentado
          valor={tab}
          onCambio={setTab}
          opciones={[
            { valor: 'proximas', texto: 'Próximas' },
            { valor: 'historial', texto: 'Historial' },
          ]}
        />
      </View>

      {!datos && cargando ? (
        <Cargando />
      ) : error && !datos ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : datos && datos.length === 0 ? (
        <Vacio
          titulo={tab === 'proximas' ? 'No tienes citas próximas' : 'Aún no tienes historial'}
          texto={tab === 'proximas' ? 'Reserva tu próximo corte en un par de toques.' : 'Aquí verás tus citas pasadas.'}
          accion={tab === 'proximas' ? <Boton texto="Reservar" onPress={() => router.navigate('/inicio')} /> : undefined}
        />
      ) : (
        <View style={{ gap: 12 }}>
          {(datos ?? []).map((c) => (
            <TarjetaCita
              key={c.id_cita}
              cita={c}
              hoy={catalogo.barberia.hoy}
              onVerEstilo={() => setVerEstilo(c)}
              onReprogramar={() => setAReprogramar(c)}
              onCancelar={() => {
                setErrorCancelar(null);
                setACancelar(c);
              }}
            />
          ))}
        </View>
      )}

      <DetalleEstilo
        visible={!!verEstilo}
        onCerrar={() => setVerEstilo(null)}
        nombre={verEstilo?.estilo ?? verEstilo?.ia_estilo ?? ''}
        imagen={verEstilo?.estilo_imagen_url}
        descripcion={verEstilo && !verEstilo.estilo ? verEstilo.ia_descripcion : null}
        ia={!!verEstilo && !verEstilo.estilo && !!verEstilo.ia_estilo}
      >
        <Boton texto="Cerrar" onPress={() => setVerEstilo(null)} />
      </DetalleEstilo>

      <VentanaReprogramar
        cita={aReprogramar}
        onCerrar={() => setAReprogramar(null)}
        onGuardada={async () => {
          setAReprogramar(null);
          await recargar();
        }}
      />

      <Hoja visible={!!aCancelar} titulo="¿Cancelar esta cita?" onCerrar={() => !cancelando && setACancelar(null)}>
        {aCancelar ? (
          <Texto style={{ color: colores.suave }}>
            {aCancelar.servicio} · {fechaRelativa(aCancelar.fecha_local, catalogo.barberia.hoy)} {aCancelar.hora_inicio} con{' '}
            {aCancelar.barbero}
          </Texto>
        ) : null}
        <Campo
          etiqueta="Motivo (opcional)"
          value={motivo}
          onChangeText={setMotivo}
          placeholder="Ej. Me surgió un imprevisto"
          maxLength={200}
        />
        {errorCancelar ? <Aviso texto={errorCancelar} /> : null}
        <Boton texto="Sí, cancelar cita" variante="peligro" onPress={cancelar} cargando={cancelando} />
        <Boton texto="Mantener cita" variante="secundario" onPress={() => setACancelar(null)} deshabilitado={cancelando} />
      </Hoja>
    </Pantalla>
  );
}

function VentanaReprogramar({
  cita,
  onCerrar,
  onGuardada,
}: {
  cita: Cita | null;
  onCerrar: () => void;
  onGuardada: () => Promise<void>;
}) {
  const { catalogo } = useCatalogo();
  const [idEmpleado, setIdEmpleado] = useState<string | null>(null);
  const [fecha, setFecha] = useState<string | null>(null);
  const [inicio, setInicio] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Arranca con los datos actuales de la cita (si su barbero sigue activo; si no, se elige otro).
  useEffect(() => {
    if (!cita) return;
    setIdEmpleado(catalogo.barberos.some((b) => b.id_empleado === cita.id_empleado) ? cita.id_empleado : null);
    setFecha(cita.fecha_local >= catalogo.barberia.hoy && !catalogo.dias_no_laborables.includes(cita.fecha_local) ? cita.fecha_local : null);
    setInicio(null);
    setError(null);
  }, [cita?.id_cita]); // eslint-disable-line react-hooks/exhaustive-deps

  const alCambiar = useCallback((c: CambioHorario) => {
    if (c.idEmpleado !== undefined) setIdEmpleado(c.idEmpleado);
    if (c.fecha !== undefined) setFecha(c.fecha);
    if (c.inicio !== undefined) setInicio(c.inicio);
  }, []);

  async function guardar() {
    if (!cita || !inicio || guardando) return;
    setGuardando(true);
    setError(null);
    try {
      await api.reprogramar(cita.id_cita, { inicio, id_empleado: idEmpleado ?? undefined });
      await onGuardada();
    } catch (e) {
      setError(mensajeError(e));
      setInicio(null);
    } finally {
      setGuardando(false);
    }
  }

  return (
    <Hoja visible={!!cita} titulo="Reprogramar cita" onCerrar={() => !guardando && onCerrar()}>
      {cita ? (
        <>
          <Texto style={{ color: colores.suave }}>
            {cita.servicio} · ahora {fechaLarga(cita.fecha_local)} {cita.hora_inicio} con {cita.barbero}
          </Texto>
          <SelectorHorario
            activo
            idsServicio={cita.servicios.map((s) => s.id_servicio)}
            idEmpleado={idEmpleado}
            fecha={fecha}
            inicio={inicio}
            onCambio={alCambiar}
            excluirCita={cita.id_cita}
          />
          {error ? <Aviso texto={error} /> : null}
          <Boton texto="Confirmar cambio" deshabilitado={!inicio} cargando={guardando} onPress={guardar} />
          <Boton texto="Cancelar" variante="texto" onPress={onCerrar} deshabilitado={guardando} />
        </>
      ) : null}
    </Hoja>
  );
}

function TarjetaCita({
  cita,
  hoy,
  onVerEstilo,
  onReprogramar,
  onCancelar,
}: {
  cita: Cita;
  hoy: string;
  onVerEstilo: () => void;
  onReprogramar: () => void;
  onCancelar: () => void;
}) {
  const e = ESTADOS[cita.estado];
  const tachada = cita.estado === 'CANCELADA';
  return (
    <Tarjeta style={{ gap: 10 }}>
      <View style={estilos.fila}>
        <Etiqueta>
          {fechaRelativa(cita.fecha_local, hoy)} · {cita.hora_inicio}
        </Etiqueta>
        <Chip texto={e.texto} color={e.color} />
      </View>
      <Texto style={[estilos.servicio, tachada && { textDecorationLine: 'line-through', color: colores.suave }]}>
        {cita.servicio}
      </Texto>
      <ListaServicios lineas={cita.servicios} minutos={cita.duracion_minutos} />
      <Texto style={{ color: colores.suave }}>
        Con {cita.barbero}
        {cita.para ? ` · Para ${cita.para}` : ''}
      </Texto>
      {cita.estilo || cita.ia_estilo ? (
        <View style={estilos.estilo}>
          <Pressable
            onPress={onVerEstilo}
            disabled={!cita.estilo_imagen_url}
            accessibilityRole="button"
            accessibilityLabel={`Ver grande: ${cita.estilo ?? cita.ia_estilo}`}
            hitSlop={6}
          >
            <FotoEstilo ruta={cita.estilo_imagen_url} tamano={72} retrato />
            {cita.estilo_imagen_url ? (
              <View style={estilos.ampliar}>
                <Ionicons name="expand-outline" size={14} color="#fff" />
              </View>
            ) : null}
          </Pressable>
          <View style={{ flex: 1, gap: 4 }}>
            <Etiqueta>{cita.estilo ? 'Tipo de corte' : 'Recomendación IA'}</Etiqueta>
            <Texto style={{ fontFamily: fuentes.textoMedio }}>{cita.estilo ?? cita.ia_estilo}</Texto>
            {!cita.estilo ? (
              <View style={{ alignSelf: 'flex-start' }}>
                <Chip texto="Recomendado por IA" color="celeste" />
              </View>
            ) : null}
            {cita.estilo_imagen_url ? (
              <Texto style={{ color: colores.suave, fontSize: 12 }}>Toca la foto para verla en grande</Texto>
            ) : null}
          </View>
        </View>
      ) : null}
      {cita.personalizado && cita.nota ? (
        <Texto style={{ color: colores.suave, fontSize: 13 }}>“{cita.nota}”</Texto>
      ) : null}
      {cita.motivo_cancelacion ? (
        <Texto style={{ color: colores.suave, fontSize: 13 }}>Motivo: {cita.motivo_cancelacion}</Texto>
      ) : null}
      <View style={estilos.fila}>
        <Texto style={{ fontFamily: fuentes.textoSemi }}>{rangoPrecio(cita.precio_min, cita.precio_max, cita.precio_por_confirmar)}</Texto>
      </View>
      {cita.puede_modificar ? (
        <FilaBotones anchoMinimo={130} gap={8}>
          <Boton texto="Reprogramar" variante="secundario" onPress={onReprogramar} style={{ minHeight: 44 }} />
          <Boton texto="Cancelar" variante="peligro" onPress={onCancelar} style={{ minHeight: 44 }} />
        </FilaBotones>
      ) : null}
    </Tarjeta>
  );
}

const estilos = StyleSheet.create({
  fila: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  servicio: { fontFamily: fuentes.serif, fontSize: 20, lineHeight: 26 },
  estilo: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  ampliar: {
    position: 'absolute',
    right: 4,
    bottom: 4,
    width: 22,
    height: 22,
    borderRadius: 11,
    backgroundColor: 'rgba(0,0,0,0.55)',
    alignItems: 'center',
    justifyContent: 'center',
  },
});
