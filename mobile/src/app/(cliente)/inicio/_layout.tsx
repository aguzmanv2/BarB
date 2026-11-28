import { Stack } from 'expo-router';
import { colores } from '@/theme';

export default function LayoutReserva() {
  return <Stack screenOptions={{ headerShown: false, animation: 'slide_from_right', contentStyle: { backgroundColor: colores.fondo } }} />;
}
