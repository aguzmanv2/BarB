import { useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { Text } from '@/components/Text';
import { api } from '@/api/cliente';
import { useCatalogo } from '@/api/CatalogoContext';
import { useCarga } from '@/hooks/useCarga';
import { rangoDias } from '@/lib/fechas';
import { colores, fuentes, radios } from '@/theme';
import { FranjaDias, RejillaHorarios } from './Agenda';
import { Aviso, Cargando, ErrorReintentar, Etiqueta, Texto } from './ui';

export type CambioHorario = { idEmpleado?: string; fecha?: string; inicio?: string | null; hora?: string | null };

/**
 * Barbero + día + hora, para usar dentro de una ventana emergente.
 * Cada cambio de barbero o de día descarta la hora elegida (ya no es válida).
 */
export function SelectorHorario({
  activo,
  idsServicio,
  idEmpleado,
  fecha,
  inicio,
  onCambio,
  excluirCita,
  para,
}: {
  activo: boolean; // la ventana está abierta: solo entonces se consulta la disponibilidad
  idsServicio: string[];
  idEmpleado: string | null;
  fecha: string | null;
  inicio: string | null;
  onCambio: (c: CambioHorario) => void;
  excluirCita?: string;
  /** Nombre de la otra persona (null = para mí). Al reprogramar no se usa: el servidor toma el de la cita. */
  para?: string | null;
}) {
  const { catalogo } = useCatalogo();
  const { barberia, barberos } = catalogo;
  const dias = useMemo(() => rangoDias(barberia.hoy, barberia.dias_reserva_max + 1), [barberia]);
  const cerrados = useMemo(() => new Set(catalogo.dias_no_laborables), [catalogo]);
  const barbero = barberos.find((b) => b.id_empleado === idEmpleado) ?? null;
  const barberoLibre = !!(fecha && barbero?.dias_libres.includes(fecha));
  const diaCerrado = !!(fecha && cerrados.has(fecha));
  // Días atenuados: cierres de toda la barbería y, si ya eligió barbero, sus días libres.
  const sinAtencion = useMemo(
    () => new Set([...catalogo.dias_no_laborables, ...(barbero?.dias_libres ?? [])]),
    [catalogo, barbero],
  );

  // Día por defecto: el primero que no sea feriado/cierre.
  useEffect(() => {
    if (activo && !fecha) {
      const libre = dias.find((d) => !cerrados.has(d));
      if (libre) onCambio({ fecha: libre });
    }
  }, [activo, fecha, dias, cerrados, onCambio]);

  const puedeBuscar = activo && idsServicio.length > 0 && !!idEmpleado && !!fecha && !diaCerrado && !barberoLibre;
  const { datos, error, cargando, recargar } = useCarga(
    puedeBuscar ? () => api.disponibilidad({ id_empleado: idEmpleado!, ids_servicio: idsServicio, fecha: fecha!, excluir_cita: excluirCita }) : null,
    [idsServicio.join(','), idEmpleado, fecha, activo, excluirCita],
  );

  // Horas en que esa persona ya tiene cita (o la cuenta llegó a 3 a la vez): se tachan y no se pueden elegir.
  const paraTexto = (para ?? '').trim();
  const [paraFijo, setParaFijo] = useState(paraTexto);
  useEffect(() => {
    const t = setTimeout(() => setParaFijo(paraTexto), 400);
    return () => clearTimeout(t);
  }, [paraTexto]);
  const minutos = useMemo(
    () => idsServicio.reduce((t, i) => t + (catalogo.servicios.find((s) => s.id_servicio === i)?.duracion_minutos ?? 0), 0),
    [idsServicio, catalogo],
  );
  const { datos: tramos } = useCarga(
    activo && !!fecha && !diaCerrado && idsServicio.length > 0
      ? () => api.horasBloqueadas({ fecha: fecha!, para: paraFijo || undefined, excluir_cita: excluirCita })
      : null,
    [activo, fecha, diaCerrado, paraFijo, excluirCita],
  );
  const { horarios, motivo } = useMemo(() => {
    const base = datos?.horarios ?? [];
    if (!tramos || tramos.length === 0) return { horarios: base, motivo: null as 'persona' | 'tope' | null };
    const t = tramos.map((x) => ({ a: Date.parse(x.inicio), b: Date.parse(x.fin), m: x.motivo }));
    const hay = new Set<string>();
    const lista = base.map((h) => {
      const ini = Date.parse(h.inicio);
      const fin = ini + minutos * 60000;
      const choque = t.filter((x) => x.a < fin && x.b > ini);
      if (!h.disponible || choque.length === 0) return h;
      choque.forEach((x) => hay.add(x.m));
      return { ...h, disponible: false };
    });
    return { horarios: lista, motivo: hay.has('persona') ? ('persona' as const) : hay.has('tope') ? ('tope' as const) : null };
  }, [datos, tramos, minutos]);
  // Si la hora ya elegida quedó bloqueada (cambió la persona), se descarta.
  useEffect(() => {
    if (inicio && horarios.some((h) => h.inicio === inicio && !h.disponible)) onCambio({ inicio: null, hora: null });
  }, [horarios, inicio, onCambio]);
  const aviso =
    motivo === 'tope'
      ? 'Máximo 3 citas a la misma hora.'
      : motivo === 'persona'
        ? excluirCita
          ? 'Esa persona ya tiene una cita a esa hora.'
          : paraTexto
            ? `Ya reservaste para ${paraTexto} a esa hora. Elige otro horario.`
            : 'Ya reservaste para ti a esa hora. Si quieres otra, resérvala para otra persona.'
        : null;

  return (
    <>
      <Etiqueta>Tu barbero</Etiqueta>
      <View style={estilos.pildoras}>
        {barberos.map((b) => {
          const sel = idEmpleado === b.id_empleado;
          return (
            <Pressable
              key={b.id_empleado}
              onPress={() => onCambio({ idEmpleado: b.id_empleado, inicio: null, hora: null })}
              accessibilityRole="button"
              accessibilityState={{ selected: sel }}
              style={[estilos.pildora, sel && estilos.pildoraActiva]}
            >
              <Text style={[estilos.pildoraTexto, sel && { color: '#fff' }]}>{b.nombres}</Text>
            </Pressable>
          );
        })}
      </View>

      <Etiqueta>Día</Etiqueta>
      {fecha ? (
        <FranjaDias dias={dias} valor={fecha} bloqueados={sinAtencion} tocables onCambio={(d) => onCambio({ fecha: d, inicio: null, hora: null })} />
      ) : null}

      <Etiqueta>Hora</Etiqueta>
      {diaCerrado ? (
        <Aviso tono="ambar" texto="No hay atención ese día. Elige otro día." />
      ) : barberoLibre ? (
        <Aviso tono="ambar" texto={`${barbero?.nombres} no está disponible ese día. Elige otro barbero u otro día.`} />
      ) : !idEmpleado ? (
        <Texto style={{ color: colores.suave }}>Elige tu barbero para ver los horarios.</Texto>
      ) : cargando && !datos ? (
        <View style={{ height: 120 }}>
          <Cargando />
        </View>
      ) : error ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : (
        <>
          {aviso ? <Aviso tono="ambar" texto={aviso} /> : null}
          <RejillaHorarios horarios={horarios} valor={inicio} onCambio={(h) => onCambio({ inicio: h.inicio, hora: h.hora })} />
        </>
      )}
    </>
  );
}

const estilos = StyleSheet.create({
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
