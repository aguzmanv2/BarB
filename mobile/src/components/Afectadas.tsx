import { View } from 'react-native';
import type { CitaAfectada } from '@/api/tipos';
import { fechaCorta } from '@/lib/fechas';
import { colores } from '@/theme';
import { Hoja } from './Hoja';
import { Aviso, Boton, Tarjeta, Texto } from './ui';

/**
 * Antes de cerrar un día, desactivar a un barbero o cambiar un horario: si hay citas por atender
 * que quedarían sin poder cumplirse, se muestran aquí y el jefe decide. Nunca se cancela en silencio.
 */
export function HojaAfectadas({
  citas,
  titulo,
  mensaje,
  sinCitas,
  textoConfirmar,
  trabajando,
  error,
  onConfirmar,
  onCerrar,
}: {
  citas: CitaAfectada[] | null;
  titulo: string;
  mensaje: string;
  /** Texto cuando no hay citas afectadas (solo se usa si el jefe igual debe confirmar). */
  sinCitas?: string;
  textoConfirmar: string;
  trabajando: boolean;
  error: string | null;
  onConfirmar: () => void;
  onCerrar: () => void;
}) {
  return (
    <Hoja visible={citas !== null} titulo={titulo} onCerrar={() => !trabajando && onCerrar()}>
      {citas && citas.length === 0 ? (
        <Texto style={{ color: colores.suave }}>{sinCitas ?? 'No hay citas por atender afectadas.'}</Texto>
      ) : (
        <Aviso tono="ambar" texto={`${citas?.length ?? 0} cita(s) por atender se cancelarán. ${mensaje}`} />
      )}
      <View style={{ gap: 8 }}>
        {citas?.map((c) => (
          <Tarjeta key={c.id_cita} style={{ gap: 2, padding: 12 }}>
            <Texto style={{ fontWeight: '600' }}>{c.cliente}</Texto>
            <Texto style={{ color: colores.suave, fontSize: 13 }}>
              {c.servicio} · {c.barbero} · {fechaCorta(c.fecha_local)} {c.hora_inicio}
            </Texto>
          </Tarjeta>
        ))}
      </View>
      {citas && citas.length > 0 ? (
        <Texto style={{ color: colores.suave, fontSize: 13 }}>Cada cliente recibirá un aviso con la opción de reagendar.</Texto>
      ) : null}
      {error ? <Aviso texto={error} /> : null}
      <Boton texto={textoConfirmar} variante="peligro" cargando={trabajando} onPress={onConfirmar} />
      <Boton texto="Mejor no" variante="secundario" onPress={onCerrar} deshabilitado={trabajando} />
    </Hoja>
  );
}
