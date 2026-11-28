import { Redirect } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, View, useWindowDimensions } from 'react-native';
import { Text } from '@/components/Text';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import Svg, { Path } from 'react-native-svg';
import { api } from '@/api/cliente';
import type { Metodos } from '@/api/tipos';
import { rutaInicial, useSesion } from '@/auth/Sesion';
import { ErrorGoogle, GoogleCancelado, obtenerIdTokenDeGoogle } from '@/auth/google';
import { Hoja } from '@/components/Hoja';
import { RetratoAntesDespues } from '@/components/RetratoAntesDespues';
import { Aviso, Boton, Campo, Logo, Texto } from '@/components/ui';
import { mensajeError } from '@/hooks/useCarga';
import { esCorreoValido } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

/** "G" de Google con sus cuatro colores oficiales. */
function LogoGoogle({ tamano = 20 }: { tamano?: number }) {
  return (
    <Svg width={tamano} height={tamano} viewBox="0 0 48 48">
      <Path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <Path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <Path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <Path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </Svg>
  );
}

function BienvenidaContenido() {
  const { iniciar } = useSesion();
  const insets = useSafeAreaInsets();
  const { height, width, fontScale } = useWindowDimensions();
  const [metodos, setMetodos] = useState<Metodos | null>(null);
  const [entrando, setEntrando] = useState<'google' | 'dev' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hojaDev, setHojaDev] = useState(false);
  const [correo, setCorreo] = useState('');
  const [nombres, setNombres] = useState('');
  const [errorDev, setErrorDev] = useState<string | null>(null);

  useEffect(() => {
    api
      .metodos()
      .then(setMetodos)
      .catch((e) => setError(mensajeError(e)));
  }, []);

  async function conGoogle() {
    if (entrando) return;
    setEntrando('google');
    setError(null);
    try {
      const idToken = await obtenerIdTokenDeGoogle();
      await iniciar(await api.entrarGoogle(idToken));
    } catch (e) {
      if (!(e instanceof GoogleCancelado)) setError(e instanceof ErrorGoogle ? e.message : mensajeError(e));
    } finally {
      setEntrando(null);
    }
  }

  const correoOk = esCorreoValido(correo);

  async function conModoPrueba() {
    if (!correoOk || entrando) return;
    setEntrando('dev');
    setErrorDev(null);
    try {
      await iniciar(await api.entrarDev(correo.trim().toLowerCase(), nombres.trim()));
    } catch (e) {
      setErrorDev(mensajeError(e));
    } finally {
      setEntrando(null);
    }
  }

  // Pantalla baja (celular compacto) o letra del sistema grande: el retrato cede espacio al texto y al botón.
  // Si aun así no cabe, toda la pantalla se desplaza (ver ScrollView) en vez de cortar el botón.
  const apretada = height < 700 || fontScale > 1.15;
  const altoRetrato = Math.round(height * (apretada ? 0.4 : 0.58));
  const angosta = width < 360;

  return (
    <View style={estilos.raiz}>
      <StatusBar style="light" />
      <ScrollView
        bounces={false}
        overScrollMode="never"
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ flexGrow: 1 }}
      >
      <RetratoAntesDespues alto={altoRetrato} />

      <View style={[estilos.logo, { top: insets.top + 12 }]}>
        <Logo tamano={52} />
      </View>

      <View style={[estilos.contenido, { paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
        <View style={{ gap: 10 }}>
          <Text
            accessibilityRole="header"
            maxFontSizeMultiplier={1.15}
            style={[estilos.titulo, angosta && estilos.tituloAngosto]}
          >
            {'Descubre el corte\nque te favorece'}
          </Text>
          <Text style={estilos.subtitulo}>La IA mide tu rostro y te propone tres cortes distintos.</Text>
        </View>

        <View style={{ gap: 12 }}>
          {error ? <Aviso texto={error} /> : null}
          {metodos && !metodos.google && !metodos.dev ? (
            <Aviso tono="ambar" texto="El acceso aún no está configurado en el servidor." />
          ) : null}

          <Text style={estilos.invitacion}>Ven y agenda con nosotros</Text>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Continuar con Google"
            accessibilityState={{ disabled: !!entrando, busy: entrando === 'google' }}
            disabled={!!entrando}
            onPress={conGoogle}
            style={({ pressed }) => [estilos.botonGoogle, pressed && { opacity: 0.9 }]}
          >
            {entrando === 'google' ? (
              <ActivityIndicator color={colores.tinta} />
            ) : (
              <>
                <LogoGoogle />
                <Text style={estilos.botonGoogleTexto}>Continuar con Google</Text>
              </>
            )}
          </Pressable>

          {metodos?.dev ? (
            <Pressable accessibilityRole="button" hitSlop={8} onPress={() => setHojaDev(true)} style={estilos.enlaceDev}>
              <Text style={estilos.enlaceDevTexto}>Acceso de desarrollo</Text>
            </Pressable>
          ) : null}
        </View>
      </View>
      </ScrollView>

      <Hoja
        visible={hojaDev}
        titulo="Acceso de desarrollo"
        onCerrar={() => setHojaDev(false)}
        pie={
          <Boton
            texto="Entrar en modo de prueba"
            onPress={conModoPrueba}
            cargando={entrando === 'dev'}
            deshabilitado={!correoOk}
          />
        }
      >
        <Texto style={{ color: colores.suave, fontSize: 13 }}>
          Entra con cualquier correo, sin Google. Con el de un barbero o del jefe entras con ese rol.
        </Texto>
        <Campo
          value={correo}
          onChangeText={setCorreo}
          placeholder="correo@ejemplo.com"
          keyboardType="email-address"
          textContentType="emailAddress"
          autoComplete="email"
          autoCapitalize="none"
          autoCorrect={false}
          maxLength={254}
          accessibilityLabel="Correo de prueba"
          onSubmitEditing={conModoPrueba}
        />
        <Campo
          value={nombres}
          onChangeText={setNombres}
          placeholder="Nombre (opcional)"
          autoCapitalize="words"
          maxLength={80}
          accessibilityLabel="Nombre de prueba"
        />
        {errorDev ? <Aviso texto={errorDev} /> : null}
      </Hoja>
    </View>
  );
}

const estilos = StyleSheet.create({
  raiz: { flex: 1, backgroundColor: colores.azul },
  logo: {
    position: 'absolute',
    left: 24,
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: '#FFFFFF',
    overflow: 'hidden',
  },
  // `flexGrow` (no `flex: 1`): si el texto no cabe, el contenido crece y la pantalla se desplaza; `gap` = aire mínimo.
  contenido: { flexGrow: 1, gap: 24, paddingHorizontal: 24, paddingTop: 4, justifyContent: 'space-between' },
  titulo: { fontFamily: fuentes.serif, fontSize: 36, lineHeight: 42, color: '#FFFFFF' },
  tituloAngosto: { fontSize: 30, lineHeight: 36 },
  subtitulo: { fontFamily: fuentes.texto, fontSize: 15, lineHeight: 22, color: '#DCE3FA' },
  invitacion: { fontFamily: fuentes.serif, fontSize: 20, lineHeight: 26, color: '#FFFFFF', textAlign: 'center' },
  botonGoogle: {
    minHeight: 56,
    borderRadius: 16,
    backgroundColor: '#FFFFFF',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 12,
  },
  botonGoogleTexto: { fontFamily: fuentes.textoSemi, fontSize: 16, color: colores.tinta },
  enlaceDev: { minHeight: 36, alignItems: 'center', justifyContent: 'center' },
  enlaceDevTexto: { fontFamily: fuentes.textoMedio, fontSize: 13, color: '#DCE3FA', textDecorationLine: 'underline' },
});

/** Si ya hay sesión, no tiene sentido ver la bienvenida: cada rol va a su pantalla. */
export default function Bienvenida() {
  const { token, rol } = useSesion();
  if (token) return <Redirect href={rutaInicial(rol)} />;
  return <BienvenidaContenido />;
}
