import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, View } from 'react-native';
import { Text } from '@/components/Text';
import Svg, { Circle, G, Path } from 'react-native-svg';
import type { PorBarbero, Reporte } from '@/api/tipos';
import { Segmentado, Texto } from '@/components/ui';
import { dinero, fechaCorta, NOMBRES_DIA } from '@/lib/fechas';
import { colores, fuentes, radios } from '@/theme';

// Métricas por barbero
export type ClaveMetrica = 'ingresos' | 'atendidas' | 'no_asistio' | 'canceladas' | 'ticket';

export const METRICAS: {
  clave: ClaveMetrica;
  texto: string;
  valor: (b: PorBarbero) => number;
  formato: (n: number) => string;
  mejor: 'max' | 'min';
}[] = [
  { clave: 'ingresos', texto: 'Ingresos', valor: (b) => Number(b.ingresos), formato: dinero, mejor: 'max' },
  { clave: 'atendidas', texto: 'Atendidas', valor: (b) => b.atendidas, formato: String, mejor: 'max' },
  { clave: 'no_asistio', texto: 'No asistió', valor: (b) => b.no_asistio, formato: String, mejor: 'min' },
  { clave: 'canceladas', texto: 'Canceladas', valor: (b) => b.canceladas, formato: String, mejor: 'min' },
  { clave: 'ticket', texto: 'Ticket', valor: (b) => Number(b.ticket_promedio), formato: dinero, mejor: 'max' },
];

/** 'mejor' | 'peor' | null según el valor dentro del grupo (sin marcar si todos son iguales). */
function marca(valores: number[], v: number, mejor: 'max' | 'min'): 'mejor' | 'peor' | null {
  const max = Math.max(...valores);
  const min = Math.min(...valores);
  if (max === min) return null;
  const top = mejor === 'max' ? max : min;
  const bajo = mejor === 'max' ? min : max;
  return v === top ? 'mejor' : v === bajo ? 'peor' : null;
}

function colorMarca(m: 'mejor' | 'peor' | null) {
  return m === 'mejor' ? colores.verde : m === 'peor' ? colores.rojo : colores.tinta;
}

// Gráfico por hora (hoy)
const ALTO = 110;

export function GraficoHoras({ horas }: { horas: Reporte['por_hora'] }) {
  const max = Math.max(1, ...horas.map((h) => h.citas));
  if (horas.length === 0) return null;
  return (
    <View style={{ gap: 8 }}>
      <View style={[estilos.barras, { height: ALTO + 16 }]} accessibilityLabel="Citas por hora">
        {horas.map((h) => (
          <View key={h.hora} style={estilos.columna}>
            <Text style={estilos.valorBarra}>{h.citas}</Text>
            {h.pendientes > 0 ? (
              <View style={[estilos.barra, estilos.barraPendiente, { height: Math.max(4, (h.pendientes / max) * ALTO) }]} />
            ) : null}
            {h.atendidas > 0 ? (
              <View style={[estilos.barra, { height: Math.max(4, (h.atendidas / max) * ALTO), backgroundColor: colores.azul }]} />
            ) : null}
          </View>
        ))}
      </View>
      <View style={{ flexDirection: 'row' }}>
        {horas.map((h) => (
          <View key={h.hora} style={{ flex: 1, alignItems: 'center' }}>
            <Text style={estilos.eje}>{h.hora}h</Text>
          </View>
        ))}
      </View>
      <View style={{ flexDirection: 'row', gap: 14 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <View style={[estilos.cuadro, { backgroundColor: colores.azul }]} />
          <Texto style={estilos.eje}>Atendidas</Texto>
        </View>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <View style={[estilos.cuadro, estilos.barraPendiente]} />
          <Texto style={estilos.eje}>Por atender</Texto>
        </View>
      </View>
    </View>
  );
}

// Comparar
export function Comparar({
  barberos,
  onAbrir,
}: {
  barberos: PorBarbero[];
  onAbrir: (id: string) => void;
}) {
  const [modo, setModo] = useState<'lado' | 'tabla'>('lado');
  const mejores = [...barberos].sort((a, b) => Number(b.ingresos) - Number(a.ingresos)).slice(0, 3).map((b) => b.id_empleado);
  const [ids, setIds] = useState<string[]>(mejores);
  const [agregando, setAgregando] = useState(false);
  const elegidos = ids.map((i) => barberos.find((b) => b.id_empleado === i)).filter((b): b is PorBarbero => !!b);
  const libres = barberos.filter((b) => !ids.includes(b.id_empleado));
  return (
    <View style={{ gap: 12 }}>
      <Segmentado
        valor={modo}
        onCambio={setModo}
        opciones={[
          { valor: 'lado', texto: 'Lado a lado' },
          { valor: 'tabla', texto: 'Tabla' },
        ]}
      />
      {modo === 'lado' ? (
        <>
          <View style={estilos.chips}>
            {elegidos.map((b) => (
              <View key={b.id_empleado} style={estilos.chipBarbero}>
                <Text style={estilos.chipTexto}>{b.barbero.split(' ')[0]}</Text>
                {elegidos.length > 2 ? (
                  <Pressable
                    onPress={() => setIds(ids.filter((i) => i !== b.id_empleado))}
                    hitSlop={8}
                    accessibilityLabel={`Quitar a ${b.barbero}`}
                  >
                    <Ionicons name="close" size={14} color={colores.suave} />
                  </Pressable>
                ) : null}
              </View>
            ))}
            {elegidos.length < 4 && libres.length > 0 ? (
              <Pressable onPress={() => setAgregando(!agregando)} style={[estilos.chipBarbero, { borderStyle: 'dashed' }]}>
                <Text style={estilos.chipTexto}>+ Agregar barbero</Text>
              </Pressable>
            ) : null}
            <Pressable onPress={() => setIds(mejores)} style={estilos.chipBarbero}>
              <Text style={estilos.chipTexto}>Los 3 mejores</Text>
            </Pressable>
          </View>
          {agregando ? (
            <View style={estilos.chips}>
              {libres.map((b) => (
                <Pressable
                  key={b.id_empleado}
                  onPress={() => {
                    setIds([...ids, b.id_empleado]);
                    setAgregando(false);
                  }}
                  style={estilos.chipBarbero}
                >
                  <Text style={estilos.chipTexto}>{b.barbero}</Text>
                </Pressable>
              ))}
            </View>
          ) : null}
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {elegidos.map((b) => (
              <Pressable key={b.id_empleado} style={estilos.columnaCmp} onPress={() => onAbrir(b.id_empleado)}>
                <Texto style={{ fontFamily: fuentes.textoSemi, fontSize: 13 }} numberOfLines={1}>
                  {b.barbero.split(' ')[0]}
                </Texto>
                {METRICAS.map((m) => {
                  const vals = elegidos.map((x) => m.valor(x));
                  const mk = marca(vals, m.valor(b), m.mejor);
                  return (
                    <View key={m.clave} style={{ gap: 1 }}>
                      <Text style={estilos.cmpEtiqueta} numberOfLines={1}>
                        {m.texto}
                      </Text>
                      <Text style={[estilos.cmpValor, { color: colorMarca(mk) }]}>{m.formato(m.valor(b))}</Text>
                    </View>
                  );
                })}
              </Pressable>
            ))}
          </View>
        </>
      ) : (
        <Tabla barberos={barberos} onAbrir={onAbrir} />
      )}
    </View>
  );
}

/** Todos los barberos en filas; la columna del nombre queda fija y el resto se desliza. */
export function Tabla({ barberos, onAbrir }: { barberos: PorBarbero[]; onAbrir: (id: string) => void }) {
  if (barberos.length === 0) return null;
  const promedio = (m: (typeof METRICAS)[number]) => barberos.reduce((t, b) => t + m.valor(b), 0) / barberos.length;
  return (
    <View style={estilos.tabla}>
      <View style={{ width: 92 }}>
        <View style={estilos.celdaTitulo}>
          <Text style={estilos.cmpEtiqueta}>Barbero</Text>
        </View>
        {barberos.map((b) => (
          <Pressable key={b.id_empleado} style={estilos.celda} onPress={() => onAbrir(b.id_empleado)}>
            <Text style={[estilos.celdaTexto, { fontFamily: fuentes.textoSemi }]} numberOfLines={1}>
              {b.barbero}
            </Text>
          </Pressable>
        ))}
        <View style={[estilos.celda, estilos.celdaPie]}>
          <Text style={[estilos.celdaTexto, { color: colores.suave }]}>Promedio</Text>
        </View>
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <View>
          <View style={{ flexDirection: 'row' }}>
            {METRICAS.map((m) => (
              <View key={m.clave} style={[estilos.celdaTitulo, { width: 84 }]}>
                <Text style={estilos.cmpEtiqueta}>{m.texto}</Text>
              </View>
            ))}
          </View>
          {barberos.map((b) => (
            <View key={b.id_empleado} style={{ flexDirection: 'row' }}>
              {METRICAS.map((m) => {
                const mk = marca(
                  barberos.map((x) => m.valor(x)),
                  m.valor(b),
                  m.mejor,
                );
                return (
                  <View key={m.clave} style={[estilos.celda, { width: 84 }]}>
                    <Text style={[estilos.celdaTexto, { color: colorMarca(mk), fontFamily: mk ? fuentes.textoSemi : fuentes.texto }]}>
                      {m.formato(m.valor(b))}
                    </Text>
                  </View>
                );
              })}
            </View>
          ))}
          <View style={{ flexDirection: 'row' }}>
            {METRICAS.map((m) => (
              <View key={m.clave} style={[estilos.celda, estilos.celdaPie, { width: 84 }]}>
                <Text style={[estilos.celdaTexto, { color: colores.suave }]}>
                  {m.formato(m.formato === String ? Math.round(promedio(m) * 10) / 10 : promedio(m))}
                </Text>
              </View>
            ))}
          </View>
        </View>
      </ScrollView>
    </View>
  );
}

const estilos = StyleSheet.create({
  eje: { fontFamily: fuentes.mono, fontSize: 10, color: colores.suave },
  barras: { flexDirection: 'row', alignItems: 'flex-end', gap: 2, borderBottomWidth: 1, borderBottomColor: colores.linea },
  columna: { flex: 1, justifyContent: 'flex-end', alignItems: 'stretch' },
  barra: { borderRadius: 3 },
  barraPendiente: { borderWidth: 1.5, borderStyle: 'dashed', borderColor: colores.azul, backgroundColor: 'transparent' },
  valorBarra: { fontFamily: fuentes.mono, fontSize: 9, color: colores.suave, textAlign: 'center' },
  cuadro: { width: 12, height: 12, borderRadius: 3 },
  celdaCalor: { flex: 1, height: 26, borderRadius: 4 },
  globo: {
    alignSelf: 'flex-start',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: radios.m,
    backgroundColor: colores.placeholder,
    gap: 1,
  },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  chipBarbero: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    minHeight: 34,
    paddingHorizontal: 12,
    borderRadius: radios.pill,
    borderWidth: 1,
    borderColor: colores.lineaFuerte,
    backgroundColor: colores.superficie,
  },
  chipTexto: { fontFamily: fuentes.textoMedio, fontSize: 13, color: colores.tinta },
  columnaCmp: {
    flex: 1,
    gap: 10,
    padding: 10,
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
  },
  cmpEtiqueta: { fontFamily: fuentes.mono, fontSize: 10, color: colores.suave },
  cmpValor: { fontFamily: fuentes.serif, fontSize: 17 },
  tabla: {
    flexDirection: 'row',
    borderRadius: radios.m,
    borderWidth: 1,
    borderColor: colores.linea,
    backgroundColor: colores.superficie,
    overflow: 'hidden',
  },
  celdaTitulo: {
    height: 34,
    justifyContent: 'center',
    paddingHorizontal: 10,
    backgroundColor: colores.placeholder,
  },
  celda: {
    height: 42,
    justifyContent: 'center',
    paddingHorizontal: 10,
    borderTopWidth: 1,
    borderTopColor: colores.linea,
  },
  celdaPie: { backgroundColor: colores.placeholder },
  celdaTexto: { fontFamily: fuentes.texto, fontSize: 13, color: colores.tinta },
});

// Variación ▲/▼
/** "▲ 12 %" / "▼ 5 %" contra el periodo anterior; sin dato no muestra nada. */
export function Variacion({ pct, sufijo }: { pct: number | null | undefined; sufijo?: string }) {
  if (pct === null || pct === undefined) return null;
  const sube = pct >= 0;
  return (
    <Text style={{ fontFamily: fuentes.textoSemi, fontSize: 13, color: sube ? colores.verde : colores.rojo }}>
      {sube ? '▲' : '▼'} {Math.abs(pct)} %{sufijo ? ` ${sufijo}` : ''}
    </Text>
  );
}

// Línea: periodo actual vs anterior
export function GraficoLinea({ dias, anterior }: { dias: Reporte['por_dia']; anterior: (string | number)[] }) {
  const [ancho, setAncho] = useState(0);
  const [sel, setSel] = useState<number | null>(null);
  const alto = 110;
  const actual = dias.map((d) => Number(d.ingresos));
  const previo = anterior.map(Number);
  const max = Math.max(1, ...actual, ...previo);
  const n = Math.max(actual.length, 2);
  const x = (i: number) => (ancho * i) / (n - 1);
  const y = (v: number) => alto - 6 - (v / max) * (alto - 12);
  const ruta = (vals: number[]) => vals.map((v, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const d = sel !== null ? dias[sel] : null;
  return (
    <View style={{ gap: 8 }}>
      <View
        onLayout={(e) => setAncho(e.nativeEvent.layout.width)}
        style={{ height: alto, borderBottomWidth: 1, borderBottomColor: colores.linea }}
      >
        {ancho > 0 ? (
          <>
            <Svg width={ancho} height={alto}>
              {previo.length > 1 ? (
                <Path d={ruta(previo.slice(0, actual.length))} stroke={colores.tenue} strokeWidth={1.5} strokeDasharray="4 4" fill="none" />
              ) : null}
              <Path d={ruta(actual)} stroke={colores.azul} strokeWidth={2.5} fill="none" strokeLinejoin="round" />
              {sel !== null ? <Circle cx={x(sel)} cy={y(actual[sel])} r={4.5} fill={colores.azul} /> : null}
            </Svg>
            <View style={StyleSheet.absoluteFill} accessibilityLabel="Gráfico de ingresos contra el periodo anterior">
              <View style={{ flexDirection: 'row', flex: 1 }}>
                {dias.map((dd, i) => (
                  <Pressable key={dd.fecha} style={{ flex: 1 }} onPress={() => setSel(sel === i ? null : i)} />
                ))}
              </View>
            </View>
          </>
        ) : null}
      </View>
      {d ? (
        <View style={estilos.globo}>
          <Texto style={{ fontFamily: fuentes.textoSemi, fontSize: 13 }}>
            {fechaCorta(d.fecha)} · {dinero(d.ingresos)}
          </Texto>
          {previo[sel!] !== undefined ? (
            <Texto style={{ color: colores.suave, fontSize: 12 }}>Periodo anterior: {dinero(previo[sel!])}</Texto>
          ) : null}
        </View>
      ) : null}
      <View style={{ flexDirection: 'row', gap: 14 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <View style={{ width: 14, height: 3, borderRadius: 2, backgroundColor: colores.azul }} />
          <Texto style={estilos.eje}>Este periodo</Texto>
        </View>
        {previo.length > 1 ? (
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
            <View style={{ width: 14, borderTopWidth: 1.5, borderStyle: 'dashed', borderColor: colores.tenue }} />
            <Texto style={estilos.eje}>Anterior</Texto>
          </View>
        ) : null}
      </View>
    </View>
  );
}

// Dona de estados
export function Dona({ partes }: { partes: { n: number; texto: string; color: string }[] }) {
  const total = partes.reduce((t, p) => t + p.n, 0);
  const R = 34;
  const C = 2 * Math.PI * R;
  let acum = 0;
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: 18 }}>
      <Svg width={88} height={88} viewBox="0 0 88 88">
        <G rotation={-90} origin="44, 44">
          <Circle cx={44} cy={44} r={R} stroke={colores.placeholder} strokeWidth={14} fill="none" />
          {total > 0
            ? partes
                .filter((p) => p.n > 0)
                .map((p) => {
                  const largo = (p.n / total) * C;
                  const el = (
                    <Circle
                      key={p.texto}
                      cx={44}
                      cy={44}
                      r={R}
                      stroke={p.color}
                      strokeWidth={14}
                      fill="none"
                      strokeDasharray={`${largo} ${C - largo}`}
                      strokeDashoffset={-acum}
                    />
                  );
                  acum += largo;
                  return el;
                })
            : null}
        </G>
      </Svg>
      <View style={{ gap: 4, flex: 1 }}>
        {partes.map((p) => (
          <View key={p.texto} style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
            <View style={[estilos.cuadro, { backgroundColor: p.color }]} />
            <Text style={{ fontFamily: fuentes.texto, fontSize: 13, color: colores.suave }}>
              <Text style={{ fontFamily: fuentes.textoSemi, color: colores.tinta }}>{p.n}</Text> {p.texto}
              {total > 0 ? ` · ${Math.round((p.n / total) * 100)} %` : ''}
            </Text>
          </View>
        ))}
      </View>
    </View>
  );
}

// Barras por mes (todo el año)
const MESES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];

export function GraficoMeses({ meses }: { meses: Reporte['por_mes'] }) {
  const [sel, setSel] = useState<number | null>(null);
  const valores = meses.map((m) => Number(m.ingresos));
  const max = Math.max(1, ...valores);
  const m = sel !== null ? meses[sel] : null;
  return (
    <View style={{ gap: 8 }}>
      <View style={[estilos.barras, { height: ALTO }]} accessibilityLabel="Ingresos por mes">
        {meses.map((x, i) => (
          <Pressable key={x.mes} style={estilos.columna} onPress={() => setSel(sel === i ? null : i)}>
            <View
              style={[
                estilos.barra,
                {
                  height: Math.max(2, (valores[i] / max) * ALTO),
                  backgroundColor: i === sel ? colores.tinta : colores.azul,
                  opacity: x.en_curso && i !== sel ? 0.55 : 1,
                },
              ]}
            />
          </Pressable>
        ))}
      </View>
      <View style={{ flexDirection: 'row', gap: 2 }}>
        {meses.map((x) => (
          <View key={x.mes} style={{ flex: 1, alignItems: 'center' }}>
            <Text style={estilos.eje}>{MESES[Number(x.mes.slice(5, 7)) - 1]}</Text>
          </View>
        ))}
      </View>
      {m ? (
        <View style={estilos.globo}>
          <Texto style={{ fontFamily: fuentes.textoSemi, fontSize: 13 }}>
            {MESES[Number(m.mes.slice(5, 7)) - 1]} · {dinero(m.ingresos)}
          </Texto>
          <Texto style={{ color: colores.suave, fontSize: 12 }}>
            {m.atendidas} atendida{m.atendidas === 1 ? '' : 's'}
            {m.en_curso ? ' · mes en curso' : ''}
          </Texto>
        </View>
      ) : null}
    </View>
  );
}

// Mini tendencia (7 semanas)
export function Sparkline({ valores }: { valores: string[] }) {
  const v = valores.map(Number);
  if (v.length < 2) return null;
  const W = 56;
  const H = 20;
  const max = Math.max(1, ...v);
  const d = v.map((n, i) => `${i === 0 ? 'M' : 'L'}${((W * i) / (v.length - 1)).toFixed(1)},${(H - 2 - (n / max) * (H - 4)).toFixed(1)}`).join(' ');
  return (
    <Svg width={W} height={H}>
      <Path d={d} stroke={colores.azul} strokeWidth={1.5} fill="none" strokeLinejoin="round" />
    </Svg>
  );
}

// Mapa de calor (día × hora), en ámbar
const DIAS_MAPA = [1, 2, 3, 4, 5, 6]; // lunes a sábado

export function MapaCalor({ celdas }: { celdas: Reporte['por_dia_hora'] }) {
  const [sel, setSel] = useState<{ dia: number; hora: number } | null>(null);
  const horas = [...new Set(celdas.map((c) => c.hora))].sort((a, b) => a - b);
  if (horas.length === 0) return <Texto style={{ color: colores.suave }}>Aún no hay citas en este periodo.</Texto>;
  const mapa = new Map(celdas.map((c) => [`${c.dia}-${c.hora}`, c]));
  const max = Math.max(0.0001, ...celdas.map((c) => Number(c.promedio)));
  const elegida = sel ? mapa.get(`${sel.dia}-${sel.hora}`) : null;
  return (
    <View style={{ gap: 8 }}>
      <View style={{ flexDirection: 'row', gap: 3 }}>
        <View style={{ width: 30 }} />
        {DIAS_MAPA.map((d) => (
          <Text key={d} style={[estilos.eje, { flex: 1, textAlign: 'center' }]}>
            {NOMBRES_DIA[d]}
          </Text>
        ))}
      </View>
      {horas.map((h) => (
        <View key={h} style={{ flexDirection: 'row', gap: 3, alignItems: 'center' }}>
          <Text style={[estilos.eje, { width: 30 }]}>{h}h</Text>
          {DIAS_MAPA.map((d) => {
            const c = mapa.get(`${d}-${h}`);
            const p = c ? Number(c.promedio) : 0;
            const activa = sel?.dia === d && sel?.hora === h;
            return (
              <Pressable
                key={d}
                onPress={() => setSel(activa ? null : { dia: d, hora: h })}
                style={[
                  estilos.celdaCalor,
                  { backgroundColor: p > 0 ? `rgba(196,112,16,${(0.12 + 0.88 * (p / max)).toFixed(2)})` : colores.placeholder },
                  activa && { borderWidth: 2, borderColor: colores.tinta },
                ]}
              />
            );
          })}
        </View>
      ))}
      {elegida ? (
        <View style={estilos.globo}>
          <Texto style={{ fontFamily: fuentes.textoSemi, fontSize: 13 }}>
            {NOMBRES_DIA[elegida.dia]} {elegida.hora}:00 · {Number(elegida.promedio).toFixed(1)} citas por día
          </Texto>
          <Texto style={{ color: colores.suave, fontSize: 12 }}>
            {elegida.citas} citas en {elegida.dias} {elegida.dias === 1 ? 'día' : 'días'} de atención
          </Texto>
        </View>
      ) : (
        <Texto style={estilos.eje}>Promedio de citas por día. Toca una casilla para ver el detalle.</Texto>
      )}
    </View>
  );
}
