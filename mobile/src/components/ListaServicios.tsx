import { StyleSheet, View } from 'react-native';
import type { LineaServicio } from '@/api/tipos';
import { Chip, Texto } from '@/components/ui';
import { duracion, rangoPrecio } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

const conDetalle = (l: LineaServicio) => (l.incluye?.length ?? 0) > 1;

/** Si la cita tiene algo que listar: varios servicios, o un combo con su desglose. */
export function hayLista(lineas: LineaServicio[]): boolean {
  return lineas.length >= 2 || lineas.some(conDetalle);
}

/**
 * Servicios de una cita uno debajo de otro, con su rango de precio; un combo muestra además lo que incluye.
 * No se pinta con un solo servicio simple: ahí el título de la cita ya lo dice todo.
 */
export function ListaServicios({ lineas, minutos, horario }: { lineas: LineaServicio[]; minutos: number; horario?: string }) {
  if (!hayLista(lineas)) return null;
  return (
    <View style={estilos.lista}>
      {lineas.map((l, i) => (
        <View key={`${l.id_servicio}-${i}`} style={{ gap: 2 }}>
          <View style={estilos.linea}>
            <View style={estilos.nombre}>
              <Texto style={{ fontFamily: fuentes.textoMedio, fontSize: 14, flexShrink: 1 }}>{l.nombre}</Texto>
              {l.es_extra ? <Chip texto="extra" color="celeste" /> : null}
            </View>
            <Texto style={{ color: colores.suave, fontSize: 13 }}>{rangoPrecio(l.precio_min, l.precio_max)}</Texto>
          </View>
          {conDetalle(l)
            ? (l.incluye ?? []).map((nombre) => (
                <Texto key={nombre} style={{ color: colores.suave, fontSize: 12.5, paddingLeft: 12 }}>
                  • {nombre}
                </Texto>
              ))
            : null}
        </View>
      ))}
      {horario ? <Texto style={{ fontFamily: fuentes.textoSemi, fontSize: 16 }}>Horario: {horario}</Texto> : null}
      <Texto style={{ color: colores.suave, fontSize: 12.5 }}>Duración total · {duracion(minutos)}</Texto>
    </View>
  );
}

const estilos = StyleSheet.create({
  lista: { gap: 6, paddingVertical: 8, borderTopWidth: 1, borderBottomWidth: 1, borderColor: colores.linea },
  linea: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 },
  nombre: { flex: 1, flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 6 },
});
