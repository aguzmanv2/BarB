import { useCallback, useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { api } from '@/api/cliente';
import type { ResumenDiaCitas } from '@/api/tipos';
import { useCarga } from '@/hooks/useCarga';
import { dinero, fechaCorta, fechaLarga, numeroDia, sumarDias } from '@/lib/fechas';
import { colores, fuentes, radios } from '@/theme';
import { Hoja } from './Hoja';
import { Boton, Cargando, Chip, ErrorReintentar, Segmentado, Tarjeta, Texto } from './ui';

type Rango = 'hoy' | 'semana' | 'mes' | 'pasado';
type Estado = 'ATENDIDO' | 'NO_ASISTIO' | 'CANCELADO';

/** Primer y último día del mes anterior a `hoy`. */
function mesPasado(hoy: string): { desde: string; hasta: string } {
  const inicioMes = `${hoy.slice(0, 8)}01`;
  const hasta = sumarDias(inicioMes, -1);
  return { desde: `${hasta.slice(0, 8)}01`, hasta };
}

function periodo(rango: Rango, hoy: string): { desde: string; hasta: string } {
  if (rango === 'hoy') return { desde: hoy, hasta: hoy };
  if (rango === 'semana') return { desde: sumarDias(hoy, -6), hasta: hoy };
  if (rango === 'pasado') return mesPasado(hoy);
  return { desde: `${hoy.slice(0, 8)}01`, hasta: hoy };
}

/** «Mi resumen»: cifras y una gráfica corta; las citas van aparte, en «Mis citas». El barbero solo ve lo suyo. */
export function ResumenBarbero({ visible, onCerrar, hoy }: { visible: boolean; onCerrar: () => void; hoy: string }) {
  const [rango, setRango] = useState<Rango>('mes');
  const [vista, setVista] = useState<'resumen' | 'citas'>('resumen');
  // El mes pasado solo se ve la primera semana del mes (para cuadrar el pago); luego queda para el jefe.
  const hayPasado = Number(hoy.slice(8, 10)) <= 7;
  const rangoActual: Rango = rango === 'pasado' && !hayPasado ? 'mes' : rango;
  const { desde, hasta } = periodo(rangoActual, hoy);

  useEffect(() => {
    if (!visible) setVista('resumen');
  }, [visible]);

  const { datos, error, cargando, recargar } = useCarga(visible ? () => api.resumenBarbero(desde, hasta) : null, [visible, desde, hasta]);

  const opciones: { valor: Rango; texto: string }[] = [
    { valor: 'hoy', texto: 'Hoy' },
    { valor: 'semana', texto: '7 días' },
    { valor: 'mes', texto: 'Este mes' },
    ...(hayPasado ? [{ valor: 'pasado' as Rango, texto: 'Mes pasado' }] : []),
  ];

  if (vista === 'citas') {
    return (
      <Hoja visible={visible} titulo="Mis citas" onCerrar={onCerrar}>
        <MisCitas desde={desde} hasta={hasta} onVolver={() => setVista('resumen')} />
      </Hoja>
    );
  }

  const maxDia = Math.max(1, ...(datos?.por_dia.map((d) => d.atendidas) ?? [1]));

  return (
    <Hoja visible={visible} titulo="Mi resumen" onCerrar={onCerrar}>
      <Segmentado valor={rangoActual} onCambio={setRango} opciones={opciones} />
      {cargando && !datos ? (
        <View style={{ height: 120 }}>
          <Cargando />
        </View>
      ) : error && !datos ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : datos ? (
        <>
          <View style={estilos.fila}>
            <Dato valor={String(datos.atendidas)} texto="Atendidas" />
            <Dato valor={String(datos.no_asistio)} texto="No asistió" />
            <Dato valor={dinero(datos.cobrado)} texto="Cobrado" />
          </View>

          {datos.por_dia.length > 1 ? (
            <Tarjeta style={{ gap: 8 }}>
              <Texto style={{ color: colores.suave, fontSize: 12 }}>Atendidas por día</Texto>
              <View style={estilos.barras}>
                {datos.por_dia.map((d) => (
                  <View key={d.fecha} style={estilos.columna}>
                    <View style={[estilos.barra, { height: Math.max(3, (d.atendidas / maxDia) * 56) }]} />
                    {datos.por_dia.length <= 8 || numeroDia(d.fecha) % 5 === 0 ? (
                      <Texto style={{ color: colores.suave, fontSize: 10 }}>{numeroDia(d.fecha)}</Texto>
                    ) : (
                      <Texto style={{ fontSize: 10 }}> </Texto>
                    )}
                  </View>
                ))}
              </View>
            </Tarjeta>
          ) : null}

          {datos.canceladas > 0 ? (
            <Texto style={{ color: colores.suave, fontSize: 13 }}>
              {datos.canceladas} {datos.canceladas === 1 ? 'cita cancelada' : 'citas canceladas'} en este periodo.
            </Texto>
          ) : null}

          <Boton texto="Ver mis citas" variante="secundario" onPress={() => setVista('citas')} />
          {!hayPasado ? (
            <Texto style={{ color: colores.suave, fontSize: 12 }}>
              Aquí ves tu mes en curso. Los anteriores los ve el jefe.
            </Texto>
          ) : null}
        </>
      ) : null}
      <Boton texto="Cerrar" variante="texto" onPress={onCerrar} />
    </Hoja>
  );
}

/** Citas del periodo agrupadas por día: de a 5 días, con filtro por estado. */
function MisCitas({ desde, hasta, onVolver }: { desde: string; hasta: string; onVolver: () => void }) {
  const [estado, setEstado] = useState<Estado>('ATENDIDO');
  const [dias, setDias] = useState<ResumenDiaCitas[]>([]);
  const [hayMas, setHayMas] = useState(false);
  const [cargando, setCargando] = useState(true);
  const [cargandoMas, setCargandoMas] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const cargar = useCallback(
    async (saltar: number) => {
      try {
        const r = await api.resumenCitas({ desde, hasta, estado, saltar });
        setDias((previos) => (saltar === 0 ? r.dias : [...previos, ...r.dias]));
        setHayMas(r.hay_mas);
        setError(null);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'No pudimos cargar tus citas.');
      }
    },
    [desde, hasta, estado],
  );

  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setDias([]);
    cargar(0).finally(() => vigente && setCargando(false));
    return () => {
      vigente = false;
    };
  }, [cargar]);

  const verMas = async () => {
    setCargandoMas(true);
    await cargar(dias.length);
    setCargandoMas(false);
  };

  return (
    <>
      <Segmentado
        valor={estado}
        onCambio={setEstado}
        opciones={[
          { valor: 'ATENDIDO', texto: 'Atendidas' },
          { valor: 'NO_ASISTIO', texto: 'No asistió' },
          { valor: 'CANCELADO', texto: 'Canceladas' },
        ]}
      />
      {cargando ? (
        <View style={{ height: 120 }}>
          <Cargando />
        </View>
      ) : error && dias.length === 0 ? (
        <ErrorReintentar mensaje={error} onReintentar={() => cargar(0)} />
      ) : dias.length === 0 ? (
        <Texto style={{ color: colores.suave }}>No hay citas con este estado en el periodo.</Texto>
      ) : (
        <>
          {dias.map((d) => (
            <View key={d.fecha} style={{ gap: 6 }}>
              <View style={estilos.filaEntre}>
                <Texto style={{ fontFamily: fuentes.textoSemi, flex: 1 }}>{fechaLarga(d.fecha)}</Texto>
                <Chip texto={`${d.total} · ${dinero(d.monto)}`} />
              </View>
              {d.citas.map((c) => (
                <Tarjeta key={c.id_cita} style={{ gap: 2 }}>
                  <View style={estilos.filaEntre}>
                    <Texto style={{ fontFamily: fuentes.textoMedio, flex: 1 }}>{c.cliente}</Texto>
                    <Texto style={{ fontFamily: fuentes.textoSemi }}>~{dinero(c.precio)}</Texto>
                  </View>
                  <Texto style={{ color: colores.suave, fontSize: 13 }}>
                    {fechaCorta(c.fecha_local)} · {c.hora_inicio} · {c.servicio}
                  </Texto>
                </Tarjeta>
              ))}
            </View>
          ))}
          {hayMas ? <Boton texto="Ver más días" variante="secundario" cargando={cargandoMas} onPress={verMas} /> : null}
        </>
      )}
      <Boton texto="‹ Volver al resumen" variante="texto" onPress={onVolver} />
    </>
  );
}

function Dato({ valor, texto }: { valor: string; texto: string }) {
  return (
    <View style={estilos.dato}>
      <Texto style={{ fontFamily: fuentes.serif, fontSize: 20 }}>{valor}</Texto>
      <Texto style={{ color: colores.suave, fontSize: 12 }}>{texto}</Texto>
    </View>
  );
}

const estilos = StyleSheet.create({
  fila: { flexDirection: 'row', gap: 8 },
  filaEntre: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  barras: { flexDirection: 'row', alignItems: 'flex-end', gap: 3, height: 74 },
  columna: { flex: 1, alignItems: 'center', justifyContent: 'flex-end', gap: 2 },
  barra: { width: '100%', maxWidth: 18, borderRadius: 3, backgroundColor: colores.tinta },
  dato: {
    flex: 1,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
    padding: 10,
    gap: 2,
  },
});
