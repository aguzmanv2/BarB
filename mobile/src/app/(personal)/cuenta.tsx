import { View } from 'react-native';
import { useSesion } from '@/auth/Sesion';
import { Boton, Etiqueta, Pantalla, Texto, Titulo } from '@/components/ui';

export default function Cuenta() {
  const { empleado, cerrar } = useSesion();
  return (
    <Pantalla>
      <Titulo>Cuenta</Titulo>
      <View style={{ gap: 4 }}>
        <Etiqueta>{empleado?.rol === 'JEFE' ? 'Jefe' : 'Barbero'}</Etiqueta>
        <Texto style={{ fontSize: 18 }}>
          {empleado?.nombres} {empleado?.apellidos}
        </Texto>
        <Texto style={{ color: '#6B6B6B' }}>{empleado?.correo}</Texto>
      </View>
      <Boton texto="Cerrar sesión" variante="secundario" onPress={() => void cerrar()} />
    </Pantalla>
  );
}
