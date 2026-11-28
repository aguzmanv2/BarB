import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import { useCallback, useRef } from 'react';
import { View } from 'react-native';
import { api } from '@/api/cliente';
import type { NotificacionCliente } from '@/api/tipos';
import { useAvisos } from '@/auth/Avisos';
import { Cargando, ErrorReintentar, Pantalla, Tarjeta, Texto, Titulo, Vacio } from '@/components/ui';
import { useCarga } from '@/hooks/useCarga';
import { colores, fuentes } from '@/theme';

const ICONOS: Record<NotificacionCliente['tipo'], React.ComponentProps<typeof Ionicons>['name']> = {
  CITA_CANCELADA: 'close-circle',
  BARBERIA_CERRADA: 'storefront',
  BARBERO_AUSENTE: 'person-remove',
};

function hace(iso: string): string {
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (min < 1) return 'ahora';
  if (min < 60) return `hace ${min} min`;
  const h = Math.round(min / 60);
  if (h < 24) return `hace ${h} h`;
  return `hace ${Math.round(h / 24)} d`;
}

export default function Notificaciones() {
  const { refrescar } = useAvisos();
  const { datos, error, cargando, recargar } = useCarga(() => api.notificacionesCliente(), []);
  // Los avisos nuevos se resaltan en esta visita y se marcan como leídos al salir de la pantalla.
  const pendientes = useRef(false);
  pendientes.current = (datos?.no_leidos ?? 0) > 0;

  useFocusEffect(
    useCallback(() => {
      void recargar();
      return () => {
        if (!pendientes.current) return;
        api
          .leerNotificacionesCliente()
          .then(() => refrescar())
          .catch(() => undefined);
      };
    }, [recargar, refrescar]),
  );

  return (
    <Pantalla>
      <View style={{ paddingTop: 12 }}>
        <Titulo>Avisos</Titulo>
      </View>
      {!datos && cargando ? (
        <Cargando />
      ) : error && !datos ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : datos && datos.avisos.length === 0 ? (
        <Vacio
          titulo="Sin avisos"
          texto="Aquí verás si la barbería cancela una cita tuya."
        />
      ) : (
        <View style={{ gap: 10 }}>
          {(datos?.avisos ?? []).map((a) => (
            <Tarjeta
              key={a.id_notificacion}
              style={[{ flexDirection: 'row', gap: 12, alignItems: 'flex-start' }, !a.leida && { borderColor: colores.azul }]}
            >
              <Ionicons name={ICONOS[a.tipo]} size={24} color={colores.rojo} />
              <View style={{ flex: 1, gap: 2 }}>
                <Texto style={{ fontFamily: fuentes.textoSemi }}>{a.titulo}</Texto>
                {a.detalle ? <Texto style={{ color: colores.suave }}>{a.detalle}</Texto> : null}
                <Texto style={{ color: colores.tenue, fontSize: 12 }}>{hace(a.fecha_creacion)}</Texto>
              </View>
            </Tarjeta>
          ))}
        </View>
      )}
    </Pantalla>
  );
}
