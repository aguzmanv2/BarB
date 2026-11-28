import { useFocusEffect, useRouter } from 'expo-router';
import { useCallback, useState } from 'react';
import { View } from 'react-native';
import { api } from '@/api/cliente';
import { Hoja } from '@/components/Hoja';
import { SoloJefe } from '@/components/SoloJefe';
import { Aviso, Avatar, Boton, Campo, Cargando, Chip, ErrorReintentar, Etiqueta, Pantalla, Tarjeta, Texto, Titulo } from '@/components/ui';
import { mensajeError, useCarga } from '@/hooks/useCarga';
import { esCorreoValido, NOMBRES_DIA } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

export default function Equipo() {
  return (
    <SoloJefe>
      <Contenido />
    </SoloJefe>
  );
}

function Contenido() {
  const router = useRouter();
  const { datos, error, cargando, recargar } = useCarga(() => api.equipo(), []);
  const [agregando, setAgregando] = useState(false);
  const actuales = datos?.filter((b) => !b.retirado) ?? [];
  const anteriores = datos?.filter((b) => b.retirado) ?? [];

  useFocusEffect(
    useCallback(() => {
      void recargar();
    }, [recargar]),
  );

  return (
    <Pantalla>
      <View style={{ gap: 4, paddingTop: 12 }}>
        <Etiqueta>Panel del jefe</Etiqueta>
        <Titulo>Equipo</Titulo>
      </View>
      <Boton texto="Agregar barbero" onPress={() => setAgregando(true)} />
      {!datos && cargando ? (
        <Cargando />
      ) : error && !datos ? (
        <ErrorReintentar mensaje={error} onReintentar={recargar} />
      ) : (
        <View style={{ gap: 10 }}>
          {actuales.map((b) => (
            <Tarjeta
              key={b.id_empleado}
              onPress={() => router.push({ pathname: '/equipo/[id]', params: { id: b.id_empleado } })}
              style={{ opacity: b.activo ? 1 : 0.6 }}
            >
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
                <Avatar iniciales={(b.nombres[0] + b.apellidos[0]).toUpperCase()} />
                <View style={{ flex: 1, gap: 3 }}>
                  <Texto style={{ fontFamily: fuentes.serif, fontSize: 19 }}>
                    {b.nombres} {b.apellidos}
                  </Texto>
                  <Texto style={{ color: colores.suave, fontSize: 13 }}>
                    {b.dias_trabaja.length ? b.dias_trabaja.map((d) => NOMBRES_DIA[d]).join(' · ') : 'Sin horario'}
                  </Texto>
                  <Texto style={{ color: colores.suave, fontSize: 13 }}>
                    {b.citas_pendientes} cita(s) por atender
                  </Texto>
                </View>
                {!b.activo ? <Chip texto="Inactivo" color="gris" /> : null}
              </View>
            </Tarjeta>
          ))}
          {anteriores.length > 0 ? <Etiqueta>Anteriores</Etiqueta> : null}
          {anteriores.map((b) => (
            <Tarjeta
              key={b.id_empleado}
              onPress={() => router.push({ pathname: '/equipo/[id]', params: { id: b.id_empleado } })}
              style={{ opacity: 0.6 }}
            >
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
                <Avatar iniciales={(b.nombres[0] + b.apellidos[0]).toUpperCase()} />
                <View style={{ flex: 1, gap: 3 }}>
                  <Texto style={{ fontFamily: fuentes.serif, fontSize: 19 }}>
                    {b.nombres} {b.apellidos}
                  </Texto>
                  <Texto style={{ color: colores.suave, fontSize: 13 }}>Ya no es barbero</Texto>
                </View>
                <Chip texto="Retirado" color="gris" />
              </View>
            </Tarjeta>
          ))}
        </View>
      )}
      <FormNuevo
        visible={agregando}
        onCerrar={() => setAgregando(false)}
        onCreado={async () => {
          setAgregando(false);
          await recargar();
        }}
      />
    </Pantalla>
  );
}

function FormNuevo({ visible, onCerrar, onCreado }: { visible: boolean; onCerrar: () => void; onCreado: () => Promise<void> }) {
  const [nombres, setNombres] = useState('');
  const [apellidos, setApellidos] = useState('');
  const [correo, setCorreo] = useState('');
  const [trabajando, setTrabajando] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const valido = nombres.trim().length >= 2 && apellidos.trim().length >= 2 && esCorreoValido(correo);

  async function crear() {
    setTrabajando(true);
    setError(null);
    try {
      await api.crearBarbero({ nombres: nombres.trim(), apellidos: apellidos.trim(), correo: correo.trim() });
      setNombres('');
      setApellidos('');
      setCorreo('');
      await onCreado();
    } catch (e) {
      setError(mensajeError(e));
    } finally {
      setTrabajando(false);
    }
  }

  return (
    <Hoja visible={visible} titulo="Nuevo barbero" onCerrar={() => !trabajando && onCerrar()}>
      <Campo etiqueta="Nombres" value={nombres} onChangeText={setNombres} maxLength={60} />
      <Campo etiqueta="Apellidos" value={apellidos} onChangeText={setApellidos} maxLength={60} />
      <Campo
        etiqueta="Correo de Google"
        value={correo}
        onChangeText={setCorreo}
        keyboardType="email-address"
        autoCapitalize="none"
        autoCorrect={false}
        maxLength={254}
        error={correo.length > 0 && !esCorreoValido(correo) ? 'Escribe un correo válido.' : null}
      />
      <Texto style={{ color: colores.suave, fontSize: 13 }}>
        Con ese correo entrará a la app con “Continuar con Google”. Empieza con horario de lunes a viernes, 09:00 a 18:00; lo cambias después.
      </Texto>
      {error ? <Aviso texto={error} /> : null}
      <Boton texto="Agregar" cargando={trabajando} deshabilitado={!valido} onPress={crear} />
      <Boton texto="Cancelar" variante="texto" onPress={onCerrar} deshabilitado={trabajando} />
    </Hoja>
  );
}
