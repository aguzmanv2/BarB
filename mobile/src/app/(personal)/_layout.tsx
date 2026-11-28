import { Ionicons } from '@expo/vector-icons';
import { Redirect, Tabs } from 'expo-router';
import type { ColorValue } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { ProveedorAvisos, useAvisos } from '@/auth/Avisos';
import { rutaInicial, useSesion } from '@/auth/Sesion';
import { colores, fuentes } from '@/theme';

type Icono = React.ComponentProps<typeof Ionicons>['name'];

function icono(activo: Icono, inactivo: Icono) {
  return ({ focused, color, size }: { focused: boolean; color: ColorValue; size: number }) => (
    <Ionicons name={focused ? activo : inactivo} size={size} color={color as string} />
  );
}

function Pestanas({ esBarbero }: { esBarbero: boolean }) {
  const soloBarbero = esBarbero ? undefined : null; // href null = la pestaña no se muestra
  const soloJefe = esBarbero ? null : undefined;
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
      <Tabs.Screen name="agenda" options={{ title: 'Agenda', tabBarIcon: icono('calendar', 'calendar-outline') }} />
      <Tabs.Screen name="agendar" options={{ title: 'Agendar cita', tabBarButton: () => null, tabBarItemStyle: { display: 'none' } }} />
      <Tabs.Screen
        name="estilo-ia"
        options={{ title: 'Estilo IA', href: soloBarbero, tabBarIcon: icono('sparkles', 'sparkles-outline') }}
      />
      <Tabs.Screen
        name="avisos"
        options={{
          title: 'Avisos',
          // El jefe no recibe avisos de citas (son de cada barbero).
          href: soloBarbero,
          tabBarBadge: noLeidos > 0 ? noLeidos : undefined,
          tabBarIcon: icono('notifications', 'notifications-outline'),
        }}
      />
      <Tabs.Screen
        name="reportes"
        options={{ title: 'Reportes', href: soloJefe, tabBarIcon: icono('stats-chart', 'stats-chart-outline') }}
      />
      <Tabs.Screen
        name="servicios"
        options={{ title: 'Servicios', href: soloJefe, tabBarIcon: icono('cut', 'cut-outline') }}
      />
      <Tabs.Screen
        name="equipo"
        options={{ title: 'Equipo', href: soloJefe, tabBarIcon: icono('people', 'people-outline') }}
      />
      <Tabs.Screen
        name="calendario"
        options={{ title: 'Calendario', href: soloJefe, tabBarIcon: icono('calendar-clear', 'calendar-clear-outline') }}
      />
      <Tabs.Screen name="cuenta" options={{ title: 'Cuenta', tabBarIcon: icono('person', 'person-outline') }} />
    </Tabs>
  );
}

/** Zona del equipo (barbero y jefe). Un cliente que llegue aquí vuelve a su zona. */
export default function LayoutPersonal() {
  const { token, rol } = useSesion();
  if (!token) return <Redirect href="/bienvenida" />;
  if (rol === 'cliente') return <Redirect href={rutaInicial(rol)} />;
  return (
    <ProveedorAvisos activo={rol === 'barbero'}>
      <Pestanas esBarbero={rol === 'barbero'} />
    </ProveedorAvisos>
  );
}
