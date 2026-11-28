import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { Text } from '@/components/Text';
import { api } from '@/api/cliente';
import type { EstadoCita, PorBarbero, Reporte } from '@/api/tipos';
import { Hoja } from '@/components/Hoja';
import {
  Comparar,
  Dona,
  GraficoHoras,
  GraficoLinea,
  GraficoMeses,
  MapaCalor,
  METRICAS,
  Sparkline,
  Variacion,
  type ClaveMetrica,
} from '@/components/ReportesPartes';
import { SoloJefe } from '@/components/SoloJefe';
import { Boton, Campo, Chip, Cargando, ErrorReintentar, Etiqueta, Pantalla, Segmentado, Tarjeta, Texto, Titulo, Vacio } from '@/components/ui';
import { mensajeError, useCarga } from '@/hooks/useCarga';
import { dinero, fechaCorta, mesAnio, sumarDias } from '@/lib/fechas';
import { colores, fuentes, radios } from '@/theme';

type Rango = 'hoy' | 'semana' | 'mes' | 'pasado' | 'mesElegido' | 'rango' | 'anio';
type Seleccion = { tipo: Rango; desde?: string; hasta?: string };
type Pestana = 'resumen' | 'barberos' | 'citas' | 'servicios';

const RANGOS: { valor: Rango; texto: string }[] = [
  { valor: 'hoy', texto: 'Hoy' },
  { valor: 'semana', texto: 'Últimos 7 días' },
  { valor: 'mes', texto: 'Este mes' },
  { valor: 'pasado', texto: 'Mes pasado' },
  { valor: 'anio', texto: 'Todo el año' },
];

const FECHA_OK = /^\d{4}-\d{2}-\d{2}$/;

/** Primer y último día del mes que empieza en `inicio` (YYYY-MM-01). */
function mesCompleto(inicio: string): [string, string] {
  const a = Number(inicio.slice(0, 4));
  const m = Number(inicio.slice(5, 7));
  return [inicio, new Date(Date.UTC(a, m, 0)).toISOString().slice(0, 10)];
}

/** Meses (primer día) de los últimos 12, del actual hacia atrás. */
function ultimosMeses(h: string): string[] {
  const a = Number(h.slice(0, 4));
  const m = Number(h.slice(5, 7));
  return Array.from({ length: 12 }, (_, i) => new Date(Date.UTC(a, m - 1 - i, 1)).toISOString().slice(0, 10));
}

function periodo(sel: Seleccion, h: string): [string, string] {
  const { tipo } = sel;
  if (tipo === 'hoy') return [h, h];
  if (tipo === 'semana') return [sumarDias(h, -6), h];
  if (tipo === 'mes') return [`${h.slice(0, 8)}01`, h];
  if (tipo === 'pasado') return mesCompleto(ultimosMeses(h)[1]);
  if (tipo === 'anio') return [`${h.slice(0, 4)}-01-01`, h];
  if (tipo === 'mesElegido' && sel.desde) return mesCompleto(sel.desde.slice(0, 8) + '01');
  return [sel.desde ?? h, sel.hasta ?? h];
}

function nombrePeriodo(sel: Seleccion): string {
  if (sel.tipo === 'mesElegido' && sel.desde) return mesAnio(sel.desde);
  if (sel.tipo === 'rango' && sel.desde && sel.hasta) return `${fechaCorta(sel.desde)} – ${fechaCorta(sel.hasta)}`;
  if (sel.tipo === 'semana') return '7 días';
  return RANGOS.find((x) => x.valor === sel.tipo)?.texto ?? 'Periodo';
}

export default function Reportes() {
  return (
    <SoloJefe>
      <Contenido />
    </SoloJefe>
  );
}

function Contenido() {
  const [sel, setSel] = useState<Seleccion>({ tipo: 'mes' });
  const rango = sel.tipo;
  const [idEmp, setIdEmp] = useState<string | null>(null);
  const [pestana, setPestana] = useState<Pestana>('resumen');
  const [hoja, setHoja] = useState<'barbero' | 'periodo' | 'mes' | 'rango' | null>(null);
  const [fDesde, setFDesde] = useState('');
  const [fHasta, setFHasta] = useState('');
  const [errorRango, setErrorRango] = useState<string | null>(null);
  const [hoy, setHoy] = useState<string | null>(null);
  // Los barberos se recuerdan aparte: al filtrar a uno, el selector sigue mostrando a todos.
  const [todos, setTodos] = useState<PorBarbero[]>([]);

  const { datos, error, cargando, recargar } = useCarga(async () => {
    const h = hoy ?? (await api.hoy()).hoy;
    if (!hoy) setHoy(h);
    const [desde, hasta] = periodo(sel, h);
    return api.reporte(desde, hasta, idEmp);
  }, [sel, idEmp]);

  useFocusEffect(
    useCallback(() => {
      void recargar();
    }, [recargar]),
  );
  useEffect(() => {
    if (datos) setTodos(datos.por_barbero);
  }, [datos]);

  const uno = idEmp !== null;
  const barberoActual = todos.find((b) => b.id_empleado === idEmp) ?? null;
  const pestanas: { valor: Pestana; texto: string }[] = uno
    ? [
        { valor: 'resumen', texto: 'Resumen' },
        { valor: 'citas', texto: 'Citas' },
        { valor: 'servicios', texto: 'Servicios' },
      ]
    : [
        { valor: 'resumen', texto: 'Resumen' },
        { valor: 'barberos', texto: 'Barberos' },
        { valor: 'servicios', texto: 'Servicios' },
      ];

  function elegirBarbero(id: string | null) {
    setIdEmp(id);
    setPestana('resumen');
    setHoja(null);
  }

  return (
    <Pantalla>
      <View style={{ paddingTop: 8 }}>
        <Titulo>Reportes</Titulo>
      </View>

      <View style={{ flexDirection: 'row', gap: 8 }}>
        <Pressable onPress={() => setHoja('barbero')} style={[estilos.selector, { flex: 1 }]} accessibilityRole="button">
          <Ionicons name="person-outline" size={16} color={colores.tinta} />
          <Text style={estilos.selectorTexto} numberOfLines={1}>
            {barberoActual ? barberoActual.barbero : `Todos (${todos.length || '…'})`}
          </Text>
          <Text style={estilos.selectorAccion}>Elegir ›</Text>
        </Pressable>
        <Pressable onPress={() => setHoja('periodo')} style={estilos.selector} accessibilityRole="button">
          <Text style={estilos.selectorTexto}>{nombrePeriodo(sel)}</Text>
          <Ionicons name="chevron-down" size={14} color={colores.suave} />
        </Pressable>
      </View>

      <Segmentado valor={pestana} onCambio={setPestana} opciones={pestanas} />

      {!datos && cargando ? (
        <Cargando />
      ) : error && !datos ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : datos && hoy ? (
        pestana === 'resumen' ? (
          <Resumen r={datos} rango={rango} />
        ) : pestana === 'barberos' ? (
          <Barberos barberos={datos.por_barbero} onAbrir={elegirBarbero} />
        ) : pestana === 'citas' && idEmp ? (
          <CitasDe desde={datos.desde} hasta={datos.hasta} idEmpleado={idEmp} />
        ) : (
          <Servicios r={datos} />
        )
      ) : null}

      <Hoja visible={hoja === 'barbero'} titulo="Barbero" onCerrar={() => setHoja(null)}>
        <Opcion texto={`Todos (${todos.length})`} activa={!uno} onPress={() => elegirBarbero(null)} />
        {todos.map((b) => (
          <Opcion key={b.id_empleado} texto={b.barbero} activa={idEmp === b.id_empleado} onPress={() => elegirBarbero(b.id_empleado)} />
        ))}
      </Hoja>
      <Hoja visible={hoja === 'periodo'} titulo="Periodo" onCerrar={() => setHoja(null)}>
        {RANGOS.map((x) => (
          <Opcion
            key={x.valor}
            texto={x.texto}
            activa={rango === x.valor}
            onPress={() => {
              setSel({ tipo: x.valor });
              setHoja(null);
            }}
          />
        ))}
        <Opcion texto={rango === 'mesElegido' ? `Elegir otro mes · ${nombrePeriodo(sel)} ›` : 'Elegir un mes ›'} activa={rango === 'mesElegido'} onPress={() => setHoja('mes')} />
        <Opcion texto={rango === 'rango' ? `Rango de fechas · ${nombrePeriodo(sel)} ›` : 'Rango de fechas ›'} activa={rango === 'rango'} onPress={() => setHoja('rango')} />
      </Hoja>
      <Hoja visible={hoja === 'mes'} titulo="Elegir un mes" onCerrar={() => setHoja('periodo')}>
        {hoy
          ? ultimosMeses(hoy).map((m) => (
              <Opcion
                key={m}
                texto={mesAnio(m)}
                activa={rango === 'mesElegido' && sel.desde === m}
                onPress={() => {
                  setSel({ tipo: 'mesElegido', desde: m });
                  setHoja(null);
                }}
              />
            ))
          : null}
        <Boton texto="‹ Volver" variante="texto" onPress={() => setHoja('periodo')} />
      </Hoja>
      <Hoja visible={hoja === 'rango'} titulo="Rango de fechas" onCerrar={() => setHoja('periodo')}>
        <Campo etiqueta="Desde (AAAA-MM-DD)" value={fDesde} onChangeText={setFDesde} placeholder="2026-10-01" keyboardType="numbers-and-punctuation" maxLength={10} />
        <Campo etiqueta="Hasta (AAAA-MM-DD)" value={fHasta} onChangeText={setFHasta} placeholder={hoy ?? '2026-10-31'} keyboardType="numbers-and-punctuation" maxLength={10} error={errorRango} />
        <Boton
          texto="Ver reporte"
          onPress={() => {
            if (!FECHA_OK.test(fDesde) || !FECHA_OK.test(fHasta)) return setErrorRango('Escribe las dos fechas como AAAA-MM-DD.');
            if (fDesde > fHasta) return setErrorRango('La fecha inicial no puede ser posterior a la final.');
            if (new Date(fHasta).getTime() - new Date(fDesde).getTime() > 365 * 86400000) return setErrorRango('El rango máximo es de un año.');
            setErrorRango(null);
            setSel({ tipo: 'rango', desde: fDesde, hasta: fHasta });
            setHoja(null);
          }}
        />
        <Boton texto="‹ Volver" variante="texto" onPress={() => setHoja('periodo')} />
      </Hoja>
    </Pantalla>
  );
}

function Opcion({ texto, activa, onPress }: { texto: string; activa: boolean; onPress: () => void }) {
  return (
    <Tarjeta seleccionada={activa} onPress={onPress}>
      <Texto style={{ fontFamily: fuentes.textoMedio }}>{texto}</Texto>
    </Tarjeta>
  );
}

// Resumen
function Resumen({ r, rango }: { r: Reporte; rango: Rango }) {
  const total = r.citas.atendidas + r.citas.no_asistio + r.citas.canceladas + r.citas.por_atender;
  const puesto = useMemo(() => {
    if (!r.id_empleado) return null;
    const orden = [...r.por_barbero].sort((a, b) => Number(b.ingresos) - Number(a.ingresos));
    const i = orden.findIndex((b) => b.id_empleado === r.id_empleado);
    return i >= 0 ? { n: i + 1, de: orden.length } : null;
  }, [r]);
  return (
    <>
      <Tarjeta style={{ gap: 6 }}>
        <Etiqueta>
          {fechaCorta(r.desde)}
          {r.desde !== r.hasta ? ` – ${fechaCorta(r.hasta)}` : ''}
        </Etiqueta>
        <Texto style={{ fontFamily: fuentes.serif, fontSize: 36, lineHeight: 42 }}>{dinero(r.ingresos)}</Texto>
        <View style={estilos.filaWrap}>
          <Texto style={{ color: colores.suave, fontSize: 13 }}>Ticket promedio {dinero(r.ticket_promedio)}</Texto>
          {puesto ? <Chip texto={`#${puesto.n} de ${puesto.de}`} color="celeste" /> : null}
        </View>
        <View style={estilos.estados}>
          <Estado n={r.citas.atendidas} texto="atendidas" color={colores.verde} />
          <Estado n={r.citas.no_asistio} texto="no asistió" color={colores.rojo} />
          <Estado n={r.citas.canceladas} texto="canceladas" color={colores.suave} />
          {r.citas.por_atender > 0 ? <Estado n={r.citas.por_atender} texto="por atender" color={colores.ambar} /> : null}
        </View>
      </Tarjeta>

      {total === 0 ? (
        <Vacio titulo="Sin movimiento" texto="Todavía no hay citas en este periodo." />
      ) : (
        <>
          {r.anterior && r.anterior.variacion_pct !== null ? (
            <View style={estilos.filaWrap}>
              <Variacion pct={r.anterior.variacion_pct} sufijo={rango === 'mes' ? 'vs. mes anterior' : 'vs. periodo anterior'} />
              <Texto style={{ color: colores.suave, fontSize: 12 }}>(antes {dinero(r.anterior.ingresos)})</Texto>
            </View>
          ) : null}
          {rango === 'hoy' ? (
            <Tarjeta style={{ gap: 10 }}>
              <Etiqueta>Citas por hora</Etiqueta>
              <GraficoHoras horas={r.por_hora} />
            </Tarjeta>
          ) : r.por_mes.length > 1 ? (
            <>
              <Tarjeta style={{ gap: 10 }}>
                <Etiqueta>Ingresos por mes</Etiqueta>
                <GraficoMeses meses={r.por_mes} />
              </Tarjeta>
              <Tarjeta style={{ gap: 12 }}>
                {r.por_mes.map((m) => (
                  <View key={m.mes} style={estilos.linea}>
                    <Texto style={{ fontFamily: fuentes.textoMedio, flex: 1 }}>{mesAnio(m.mes)}</Texto>
                    <Variacion pct={m.variacion_pct} />
                    <Texto style={{ fontFamily: fuentes.textoSemi, minWidth: 70, textAlign: 'right' }}>{dinero(m.ingresos)}</Texto>
                  </View>
                ))}
              </Tarjeta>
            </>
          ) : r.por_dia.length > 1 ? (
            <Tarjeta style={{ gap: 10 }}>
              <Etiqueta>Ingresos por día</Etiqueta>
              <GraficoLinea dias={r.por_dia} anterior={r.anterior?.por_dia ?? []} />
            </Tarjeta>
          ) : null}
          <Tarjeta style={{ gap: 10 }}>
            <Etiqueta>Estado de las citas</Etiqueta>
            <Dona
              partes={[
                { n: r.citas.atendidas, texto: 'atendidas', color: colores.verde },
                { n: r.citas.no_asistio, texto: 'no asistió', color: colores.rojo },
                { n: r.citas.canceladas, texto: 'canceladas', color: colores.tenue },
                { n: r.citas.por_atender, texto: 'por atender', color: colores.ambar },
              ]}
            />
          </Tarjeta>
        </>
      )}
    </>
  );
}

function Estado({ n, texto, color }: { n: number; texto: string; color: string }) {
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 5 }}>
      <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: color }} />
      <Text style={estilos.estadoTexto}>
        <Text style={{ fontFamily: fuentes.textoSemi }}>{n}</Text> {texto}
      </Text>
    </View>
  );
}

// Barberos
function Barberos({ barberos, onAbrir }: { barberos: PorBarbero[]; onAbrir: (id: string) => void }) {
  const [metrica, setMetrica] = useState<ClaveMetrica>('ingresos');
  const [verTodos, setVerTodos] = useState(false);
  const [sub, setSub] = useState<'ranking' | 'comparar'>('ranking');
  const m = METRICAS.find((x) => x.clave === metrica)!;
  const orden = [...barberos].sort((a, b) => m.valor(b) - m.valor(a));
  const mostrados = verTodos ? orden : orden.slice(0, 5);
  const max = Math.max(1, ...orden.map((b) => m.valor(b)));

  if (barberos.length === 0) return <Vacio titulo="Sin barberos" texto="Aún no hay barberos en el equipo." />;

  if (sub === 'comparar') {
    return (
      <>
        <Boton texto="‹ Volver al ranking" variante="texto" onPress={() => setSub('ranking')} style={{ alignSelf: 'flex-start', minHeight: 36 }} />
        <Comparar barberos={barberos} onAbrir={onAbrir} />
      </>
    );
  }
  return (
    <>
      <View style={estilos.filaWrap}>
        {(['ingresos', 'atendidas', 'ticket'] as ClaveMetrica[]).map((k) => {
          const x = METRICAS.find((y) => y.clave === k)!;
          const activa = k === metrica;
          return (
            <Pressable key={k} onPress={() => setMetrica(k)} style={[estilos.pildora, activa && estilos.pildoraActiva]}>
              <Text style={[estilos.pildoraTexto, activa && { color: '#fff' }]}>{x.texto}</Text>
            </Pressable>
          );
        })}
      </View>
      <Tarjeta style={{ gap: 14 }}>
        {mostrados.map((b, i) => (
          <Pressable key={b.id_empleado} onPress={() => onAbrir(b.id_empleado)} style={{ gap: 6 }} accessibilityRole="button">
            <View style={estilos.linea}>
              <Text style={estilos.puesto}>{i + 1}</Text>
              <Texto style={{ fontFamily: fuentes.textoMedio, flex: 1 }} numberOfLines={1}>
                {b.barbero}
              </Texto>
              {/* La tendencia y la variación son de INGRESOS: solo se muestran con esa métrica. */}
              {metrica === 'ingresos' ? <Sparkline valores={b.tendencia} /> : null}
              <Texto style={{ fontFamily: fuentes.textoSemi }}>{m.formato(m.valor(b))}</Texto>
              <Ionicons name="chevron-forward" size={14} color={colores.tenue} />
            </View>
            <View style={estilos.fondoBarra}>
              <View style={[estilos.relleno, { width: `${Math.max(2, (m.valor(b) / max) * 100)}%` }]} />
            </View>
            {metrica === 'ingresos' && b.variacion_pct !== null ? (
              <View style={{ marginLeft: 32 }}>
                <Variacion pct={b.variacion_pct} sufijo="vs. periodo anterior" />
              </View>
            ) : null}
          </Pressable>
        ))}
        {orden.length > 5 ? (
          <Pressable onPress={() => setVerTodos(!verTodos)}>
            <Texto style={{ color: colores.azul, fontFamily: fuentes.textoSemi, textAlign: 'center' }}>
              {verTodos ? 'Ver solo los 5 primeros' : `Ver los ${orden.length} barberos ›`}
            </Texto>
          </Pressable>
        ) : null}
      </Tarjeta>
      {barberos.length > 1 ? (
        <Boton texto="Comparar ›" variante="secundario" onPress={() => setSub('comparar')} />
      ) : null}
    </>
  );
}

// Servicios
function Servicios({ r }: { r: Reporte }) {
  const horas = [...r.por_hora].filter((h) => h.citas > 0).sort((a, b) => b.citas - a.citas).slice(0, 5);
  return (
    <>
      <Bloque titulo="Servicios más pedidos">
        {r.por_servicio.length === 0 ? (
          <Texto style={{ color: colores.suave }}>Aún no hay citas atendidas.</Texto>
        ) : (
          r.por_servicio.map((s) => (
            <Linea key={s.servicio} izquierda={s.servicio} detalle={`${s.cantidad} ${s.cantidad === 1 ? 'vez' : 'veces'}`} derecha={dinero(s.ingresos)} />
          ))
        )}
      </Bloque>
      <Bloque titulo="¿A qué hora hay más citas?">
        <MapaCalor celdas={r.por_dia_hora} />
      </Bloque>
      <Bloque titulo="Horas con más citas">
        {horas.length === 0 ? (
          <Texto style={{ color: colores.suave }}>Aún no hay citas en este periodo.</Texto>
        ) : (
          horas.map((h) => (
            <Linea key={h.hora} izquierda={`${h.hora}:00`} detalle={`${h.citas} ${h.citas === 1 ? 'cita' : 'citas'}`} derecha={dinero(h.ingresos)} />
          ))
        )}
      </Bloque>
    </>
  );
}

// Citas de un barbero
const ESTADOS: Record<EstadoCita, { texto: string; color: 'ambar' | 'verde' | 'rojo' | 'gris' }> = {
  POR_ATENDER: { texto: 'Por atender', color: 'ambar' },
  ATENDIDO: { texto: 'Atendida', color: 'verde' },
  NO_ASISTIO: { texto: 'No asistió', color: 'rojo' },
  CANCELADA: { texto: 'Cancelada', color: 'gris' },
};

function CitasDe({ desde, hasta, idEmpleado }: { desde: string; hasta: string; idEmpleado: string }) {
  const { datos, error, cargando, recargar } = useCarga(() => api.reporteCitas(desde, hasta, idEmpleado), [desde, hasta, idEmpleado]);
  if (!datos && cargando) return <Cargando />;
  if (error && !datos) return <ErrorReintentar mensaje={error || mensajeError(null)} onReintentar={recargar} />;
  if (!datos || datos.length === 0) return <Vacio titulo="Sin citas" texto="No hay citas de este barbero en el periodo." />;
  return (
    <Tarjeta style={{ gap: 14 }}>
      {datos.map((c) => {
        const e = ESTADOS[c.estado];
        return (
          <View key={c.id_cita} style={estilos.linea}>
            <View style={{ flex: 1, gap: 2 }}>
              <Texto style={{ fontFamily: fuentes.textoMedio }} numberOfLines={1}>
                {c.cliente} · {c.servicio}
              </Texto>
              <Texto style={{ color: colores.suave, fontSize: 13 }}>
                {fechaCorta(c.fecha)} · {c.hora_inicio}
              </Texto>
            </View>
            <View style={{ alignItems: 'flex-end', gap: 4 }}>
              <Texto style={{ fontFamily: fuentes.textoSemi }}>{c.estado === 'ATENDIDO' ? dinero(c.precio) : '—'}</Texto>
              <Chip texto={e.texto} color={e.color} />
            </View>
          </View>
        );
      })}
    </Tarjeta>
  );
}

// Piezas
function Bloque({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <View style={{ gap: 8 }}>
      <Etiqueta>{titulo}</Etiqueta>
      <Tarjeta style={{ gap: 14 }}>{children}</Tarjeta>
    </View>
  );
}

function Linea({ izquierda, detalle, derecha }: { izquierda: string; detalle: string; derecha: string }) {
  return (
    <View style={estilos.linea}>
      <View style={{ flex: 1 }}>
        <Texto style={{ fontFamily: fuentes.textoMedio }}>{izquierda}</Texto>
        <Texto style={{ color: colores.suave, fontSize: 13 }}>{detalle}</Texto>
      </View>
      <Texto style={{ fontFamily: fuentes.textoSemi }}>{derecha}</Texto>
    </View>
  );
}

const estilos = StyleSheet.create({
  selector: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    minHeight: 44,
    paddingHorizontal: 12,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
  },
  selectorTexto: { fontFamily: fuentes.textoSemi, fontSize: 14, color: colores.tinta, flexShrink: 1 },
  selectorAccion: { marginLeft: 'auto', fontFamily: fuentes.textoMedio, fontSize: 13, color: colores.azul },
  filaWrap: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8 },
  estados: { flexDirection: 'row', flexWrap: 'wrap', gap: 14, marginTop: 4 },
  estadoTexto: { fontFamily: fuentes.texto, fontSize: 13, color: colores.suave },
  linea: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  puesto: { width: 20, fontFamily: fuentes.serif, fontSize: 16, color: colores.suave, textAlign: 'center' },
  fondoBarra: { height: 6, borderRadius: 3, backgroundColor: colores.placeholder, marginLeft: 32 },
  relleno: { height: 6, borderRadius: 3, backgroundColor: colores.azul },
  pildora: {
    minHeight: 36,
    paddingHorizontal: 14,
    borderRadius: radios.pill,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pildoraActiva: { backgroundColor: colores.tinta, borderColor: colores.tinta },
  pildoraTexto: { fontFamily: fuentes.textoSemi, fontSize: 13, color: colores.tinta },
});
