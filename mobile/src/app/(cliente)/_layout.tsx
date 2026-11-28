import { Ionicons } from '@expo/vector-icons';
import { Redirect, Tabs } from 'expo-router';
import type { ColorValue } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { ProveedorAvisos, useAvisos } from '@/auth/Avisos';
import { rutaInicial, useSesion } from '@/auth/Sesion';
import { AvisosCliente } from '@/components/AvisosCliente';
import { ProveedorCatalogo } from '@/api/CatalogoContext';
import { ProveedorReserva } from '@/reserva/ReservaContext';
import { colores, fuentes } from '@/theme';

type Icono = React.ComponentProps<typeof Ionicons>['name'];

function icono(activo: Icono, inactivo: Icono) {
  return ({ focused, color, size }: { focused: boolean; color: ColorValue; size: number }) => (
    <Ionicons name={focused ? activo : inactivo} size={size} color={color as string} />
  );
}

function Pestanas() {
  const insets = useSafeAreaInsets();
  const { noLeidos } = useAvisos();
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarActiveTintColor: colores.tinta,
        tabBarInactiveTintColor: colores.tenue,
        // La barra tiene alto fijo: sus nombres (11 px) no se agrandan con la letra del sistema.
        tabBarAllowFontScaling: false,
        tabBarLabelStyle: { fontFamily: fuentes.textoMedio, fontSize: 11 },
        tabBarStyle: {
          backgroundColor: colores.fondo,
          borderTopColor: colores.linea,
          height: 68 + insets.bottom,
          paddingBottom: Math.max(insets.bottom, 10),
          paddingTop: 8,
        },
      }}
    >
      <Tabs.Screen name="index" options={{ href: null }} />
      <Tabs.Screen name="inicio" options={{ title: 'Agendar', tabBarIcon: icono('cut', 'cut-outline') }} />
      <Tabs.Screen name="citas" options={{ title: 'Mis citas', tabBarIcon: icono('calendar', 'calendar-outline') }} />
      <Tabs.Screen name="estilo-ia" options={{ title: 'Estilo IA', tabBarIcon: icono('sparkles', 'sparkles-outline') }} />
      <Tabs.Screen
        name="notificaciones"
        options={{
          title: 'Avisos',
          tabBarIcon: icono('notifications', 'notifications-outline'),
          tabBarBadge: noLeidos > 0 ? noLeidos : undefined,
        }}
      />
      <Tabs.Screen name="perfil" options={{ title: 'Perfil', tabBarIcon: icono('person', 'person-outline') }} />
    </Tabs>
  );
}

export default function LayoutCliente() {
  const { token, rol } = useSesion();
  if (!token) return <Redirect href="/bienvenida" />;
  if (rol !== 'cliente') return <Redirect href={rutaInicial(rol)} />;
  return (
    <ProveedorCatalogo>
      <ProveedorReserva>
        <ProveedorAvisos activo rol="cliente">
          <Pestanas />
          <AvisosCliente />
        </ProveedorAvisos>
      </ProveedorReserva>
    </ProveedorCatalogo>
  );
}
