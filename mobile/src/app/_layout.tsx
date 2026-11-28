import { Fraunces_500Medium } from '@expo-google-fonts/fraunces';
import { Inter_400Regular, Inter_500Medium, Inter_600SemiBold } from '@expo-google-fonts/inter';
import { JetBrainsMono_400Regular, JetBrainsMono_500Medium } from '@expo-google-fonts/jetbrains-mono';
import { useFonts } from 'expo-font';
import { Stack } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { ProveedorSesion, useSesion } from '@/auth/Sesion';
import { colores } from '@/theme';

void SplashScreen.preventAutoHideAsync();

function Navegacion() {
  const { cargando } = useSesion();
  const [fuentesListas, errorFuentes] = useFonts({
    Fraunces_500Medium,
    Inter_400Regular,
    Inter_500Medium,
    Inter_600SemiBold,
    JetBrainsMono_400Regular,
    JetBrainsMono_500Medium,
  });
  const lista = !cargando && (fuentesListas || !!errorFuentes);

  useEffect(() => {
    if (lista) void SplashScreen.hideAsync();
  }, [lista]);

  if (!lista) return null;

  return (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colores.fondo } }}>
      <Stack.Screen name="(auth)" />
      <Stack.Screen name="(cliente)" />
      <Stack.Screen name="(personal)" />
    </Stack>
  );
}

export default function RaizLayout() {
  return (
    <SafeAreaProvider>
      <StatusBar style="dark" />
      <ProveedorSesion>
        <Navegacion />
      </ProveedorSesion>
    </SafeAreaProvider>
  );
}
