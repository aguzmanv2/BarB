import { Redirect } from 'expo-router';

/** Al iniciar sesión el guard cae en el grupo (cliente); de ahí se pasa a Reservar. */
export default function Entrada() {
  return <Redirect href="/inicio" />;
}
