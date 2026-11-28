import { useState } from 'react';
import { Image, View } from 'react-native';
import { api } from '@/api/cliente';
import { useSesion } from '@/auth/Sesion';
import { Hoja } from '@/components/Hoja';
import { Aviso, Avatar, Boton, Campo, Etiqueta, Pantalla, Tarjeta, Texto, Titulo } from '@/components/ui';
import { mensajeError } from '@/hooks/useCarga';
import { formatearLocal, soloDigitosLocales } from '@/lib/fechas';
import { colores, fuentes } from '@/theme';

function iniciales(nombres: string | null, correo: string | null): string {
  const base = (nombres?.trim() || correo || '?').trim();
  return base.slice(0, 1).toUpperCase();
}

export default function Perfil() {
  const { cliente, actualizarCliente, cerrar } = useSesion();
  const [nombres, setNombres] = useState(cliente?.nombres ?? '');
  const [apellidos, setApellidos] = useState(cliente?.apellidos ?? '');
  const [digitos, setDigitos] = useState(soloDigitosLocales(cliente?.telefono ?? ''));
  const [guardando, setGuardando] = useState(false);
  const [mensaje, setMensaje] = useState<{ texto: string; tono: 'verde' | 'rojo' } | null>(null);
  const [ventana, setVentana] = useState<'editar' | 'salir' | null>(null);

  const celularOk = digitos.length === 0 || (digitos.length === 9 && digitos.startsWith('9'));
  const cambio =
    (nombres.trim() || null) !== (cliente?.nombres ?? null) ||
    (apellidos.trim() || null) !== (cliente?.apellidos ?? null) ||
    digitos !== soloDigitosLocales(cliente?.telefono ?? '');

  async function guardar() {
    if (!celularOk) return;
    setGuardando(true);
    setMensaje(null);
    try {
      const c = await api.editarPerfil({
        nombres: nombres.trim() || null,
        apellidos: apellidos.trim() || null,
        telefono: digitos ? `0${digitos}` : '',
      });
      await actualizarCliente(c);
      setMensaje(null);
      setVentana(null);
    } catch (e) {
      setMensaje({ texto: mensajeError(e), tono: 'rojo' });
    } finally {
      setGuardando(false);
    }
  }

  function abrirEditar() {
    setNombres(cliente?.nombres ?? '');
    setApellidos(cliente?.apellidos ?? '');
    setDigitos(soloDigitosLocales(cliente?.telefono ?? ''));
    setMensaje(null);
    setVentana('editar');
  }

  const nombreCompleto = [cliente?.nombres, cliente?.apellidos].filter(Boolean).join(' ');
  return (
    <Pantalla>
      <Titulo>Perfil</Titulo>
      <Tarjeta style={{ gap: 14 }}>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 14 }}>
          {cliente?.foto_url ? (
            <Image source={{ uri: cliente.foto_url }} style={{ width: 56, height: 56, borderRadius: 28 }} accessibilityLabel="Tu foto de Google" />
          ) : (
            <Avatar iniciales={iniciales(cliente?.nombres ?? null, cliente?.correo ?? null)} tamano={56} />
          )}
          <View style={{ flex: 1, gap: 2 }}>
            <Texto style={{ fontFamily: fuentes.serif, fontSize: 20 }} numberOfLines={1}>
              {nombreCompleto || 'Sin nombre'}
            </Texto>
            <Texto style={{ color: colores.suave }} numberOfLines={1}>
              {cliente?.correo ?? '—'}
            </Texto>
          </View>
        </View>
        <View style={{ gap: 2 }}>
          <Etiqueta>Celular de contacto</Etiqueta>
          <Texto>{soloDigitosLocales(cliente?.telefono ?? '') ? `0${formatearLocal(soloDigitosLocales(cliente?.telefono ?? ''))}` : 'Sin celular'}</Texto>
        </View>
      </Tarjeta>
      <Boton texto="Editar mis datos" variante="secundario" onPress={abrirEditar} />
      <Boton texto="Cerrar sesión" variante="texto" onPress={() => setVentana('salir')} />

      <Hoja visible={ventana === 'editar'} titulo="Editar mis datos" onCerrar={() => !guardando && setVentana(null)}>
        <Campo etiqueta="Nombres (opcional)" value={nombres} onChangeText={setNombres} maxLength={80} autoCapitalize="words" />
        <Campo etiqueta="Apellidos (opcional)" value={apellidos} onChangeText={setApellidos} maxLength={80} autoCapitalize="words" />
        <View style={{ gap: 6 }}>
          <Campo
            etiqueta="Celular de contacto (opcional)"
            value={formatearLocal(digitos)}
            onChangeText={(t) => setDigitos(soloDigitosLocales(t))}
            placeholder="99 123 4567"
            keyboardType="phone-pad"
            maxLength={12}
          />
          <Texto style={{ color: celularOk ? colores.suave : colores.rojo, fontSize: 13 }}>
            {celularOk
              ? 'Solo para avisarte si cambia tu cita.'
              : 'Ingresa los 9 dígitos de tu celular (empieza con 9).'}
          </Texto>
        </View>
        {mensaje ? <Aviso texto={mensaje.texto} tono={mensaje.tono} /> : null}
        <Boton texto="Guardar cambios" onPress={guardar} cargando={guardando} deshabilitado={!cambio || !celularOk} />
        <Boton texto="Cancelar" variante="texto" onPress={() => setVentana(null)} deshabilitado={guardando} />
      </Hoja>

      <Hoja visible={ventana === 'salir'} titulo="¿Cerrar sesión?" onCerrar={() => setVentana(null)}>
        <Texto style={{ color: colores.suave }}>Para volver a entrar usarás tu cuenta de Google.</Texto>
        <Boton texto="Sí, cerrar sesión" variante="peligro" onPress={() => void cerrar()} />
        <Boton texto="Quedarme" variante="texto" onPress={() => setVentana(null)} />
      </Hoja>
    </Pantalla>
  );
}
