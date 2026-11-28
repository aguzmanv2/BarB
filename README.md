# BarB - Tu barbería, a un toque

App móvil para reservar citas en una barbería, con recomendaciones de cortes generadas por IA. Tiene tres roles (cliente, barbero y jefe) y una API propia que concentra todas las reglas del negocio.

**Estado:** versiones 1 a 3.9 terminadas. El acceso con Google, las notificaciones push y la IA real de "Estilo IA" ya funcionan.

## Contenido

1. [Qué hace](#qué-hace)
2. [Uso por rol](#uso-por-rol)
3. [Tecnologías](#tecnologías)
4. [Estructura](#estructura)
5. [Cómo ejecutarlo](#cómo-ejecutarlo)
6. [Seguridad](#seguridad)
7. [Pruebas](#pruebas)
8. [Créditos y componentes de terceros](#créditos-y-componentes-de-terceros)
9. [Autores](#autores)

Después del punto 9 está la [documentación detallada](#documentación-detallada) (reglas de negocio, migraciones y cambios por versión).

## Qué hace

BarB resuelve tres cosas en una sola app:

- **Reservar y administrar citas.** El cliente elige servicios, barbero y horario. El sistema evita solapamientos y respeta los horarios, los días libres y los cierres de la barbería.
- **Trabajar el día a día de la barbería.** El barbero atiende y cobra en efectivo dentro del rango de precio de la cita. El jefe administra servicios, equipo, calendario y reportes.
- **Recomendar cortes con IA.** A partir de una selfie, la app mide la forma del rostro, pide el tipo de cabello y propone 3 cortes, cada uno con una imagen de la propia persona. La IA es una ayuda visual: el barbero tiene la última palabra.

Los precios son **referenciales** (un rango). Mientras la cita está por atender se usa el promedio, y al atenderla el barbero registra el monto real cobrado. Los reportes usan ese monto.

**Regla de oro:** nada se cancela en silencio. Si un cambio (desactivar a un barbero, cambiar un horario, cerrar un día) deja citas sin poder cumplirse, la app muestra primero cuáles son y solo cancela con confirmación. Cada cliente afectado recibe un aviso con el botón **Reagendar**.

## Uso por rol

Todos entran con **Continuar con Google**. El servidor decide el rol por el correo:

| Correo | Rol |
|---|---|
| Está registrado como empleado con rol `JEFE` | Jefe |
| Está registrado como empleado con rol `BARBERO` | Barbero |
| Empleado desactivado | Se rechaza el acceso |
| Cualquier otro | Cliente (se crea en el primer ingreso) |

### Cliente

- **Agendar:** uno o varios servicios o un combo, barbero, fecha y hora. Puede reservar para sí o para otra persona (hasta 3 citas a la vez, nunca dos a la misma hora para la misma persona).
- **Mis citas:** reprogramar y cancelar citas futuras.
- **Estilo IA:** sube una selfie, corrige la forma del rostro si hace falta, elige su tipo de cabello y recibe 3 cortes con imagen. Puede marcar favoritos y elegir uno para su cita.
- **Avisos:** cancelaciones de la barbería y extras que el barbero agregue, dentro de la app y como notificación push.
- **Perfil:** datos de contacto y cierre de sesión.

### Barbero

- **Agenda:** sus citas de hoy y de los próximos días, con el detalle de cada una y la foto del corte elegido.
- **Atender:** marcar *Atendido* con el monto real cobrado (dentro del rango), *No asistió* (cuando la cita ya empezó) o cancelar una cita futura con un mensaje estándar para el cliente.
- **Servicios extra:** sumar a la cita un servicio del catálogo si cabe en el tiempo libre.
- **Estilo IA:** generar cortes para un cliente con cita hoy, con su consentimiento, y mostrárselos en pantalla completa.
- **Avisos y Mi resumen:** citas nuevas, cambios y cancelaciones, y un resumen de lo que atendió (hoy, 7 días, mes).

Solo ve y toca sus propias citas.

### Jefe

- **Reportes:** ingresos, ticket promedio, citas por estado, ranking y comparación de barberos, servicios más pedidos, con periodos hoy, 7 días, un mes, un rango o todo el año.
- **Agenda:** las citas del día de todos los barberos. Puede cancelarlas, y agendar citas de mostrador para clientes que llegan sin app.
- **Servicios:** crear y editar servicios y combos con su rango de precio, y el catálogo de estilos de corte con sus fotos.
- **Equipo:** alta de barberos con su Gmail, horario semanal, horas adicionales de un solo día, días libres, desactivar o quitar como barbero (vuelve a ser cliente y conserva su historial).
- **Calendario:** cierres de la barbería, descansos y horarios especiales de una fecha.

## Tecnologías

| Capa | Tecnologías |
|---|---|
| App móvil | React Native 0.88, Expo SDK 58, expo-router, TypeScript, React 19 |
| Funciones del móvil | Google Sign-In, notificaciones push (expo-notifications), expo-secure-store, expo-image-picker y expo-image-manipulator, react-native-svg |
| Compilación | EAS Build (APK de Android) |
| Backend | Python 3.10 o superior, FastAPI, Uvicorn, psycopg 3 asíncrono con pool, pydantic-settings, PyJWT, httpx |
| Base de datos | PostgreSQL en Supabase: 26 tablas, funciones de disponibilidad, restricción anti-solape y RLS |
| IA | MediaPipe (Face Landmarker y HairSegmenter) para analizar la selfie, reglas propias para elegir los cortes y `black-forest-labs/flux-3-image` por la API de Replicate para generar las imágenes |
| Pruebas | pytest contra un Postgres real, pruebas SQL del esquema y verificación de tipos con TypeScript |

## Estructura

```
barb/
├── README.md
├── .gitignore              archivos que git no sube
├── .easignore              lo que EAS sube al compilar
├── db/
│   ├── 01_schema.sql       esquema completo (tablas, funciones, RLS)
│   ├── 02_seed.sql         datos de ejemplo
│   ├── 03_pruebas_local.sql  128 pruebas SQL del esquema
│   └── migrations/         002 a 016, para actualizar una base anterior
├── backend/
│   ├── run.py              arranque del servidor
│   ├── requirements.txt    dependencias (requirements-ia.txt: IA real)
│   ├── .env.example
│   ├── app/
│   │   ├── main.py, config.py, db.py, seguridad.py, google.py
│   │   ├── routers/        endpoints: auth, catalogo, citas, perfil, notificaciones, ia, personal, jefe
│   │   ├── servicios/      reglas de negocio de cada módulo, avisos y push
│   │   └── ia_modelo/      análisis de la selfie, catálogo de cortes y generador
│   └── tests/              pruebas de la API (pytest)
└── mobile/
    ├── app.json, package.json
    ├── .env.example, eas.example.json, google-services.example.json
    ├── assets/             íconos, logo y fotos de ejemplo
    └── src/
        ├── app/            pantallas por rol: (auth), (cliente), (personal)
        ├── components/     piezas reutilizables y ventanas emergentes
        ├── api/            cliente de la API y tipos
        ├── auth/, reserva/, notificaciones/, hooks/, lib/
        └── theme.ts
```

La app nunca habla directo con la base de datos: todo pasa por la API.

```
App (Expo)  <->  API FastAPI  <->  PostgreSQL (Supabase)
```

## Cómo ejecutarlo

**Necesitas:** Node.js (versión LTS reciente), Python 3.10 o superior y un proyecto en Supabase o un PostgreSQL propio. Para la IA real hace falta un token de Replicate; sin él puedes usar `IA_MODO=simulado`.

**1. Clona el repositorio y crea tus archivos de configuración.** El repositorio es público, así que `.env`, `eas.json` y `google-services.json` no vienen incluidos. Cada uno tiene un ejemplo y se explica en [Archivos de configuración](#archivos-de-configuración-no-vienen-en-el-repositorio).

**2. Base de datos.** En el *SQL Editor* de Supabase ejecuta, en este orden, `db/01_schema.sql` y `db/02_seed.sql`.

**3. Backend.**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-ia.txt  # opcional, solo para la IA real
cp .env.example .env               # completa DATABASE_URL y JWT_SECRET
python run.py
```

La documentación interactiva queda en http://localhost:8000/docs. En Windows usa `python run.py` y no `uvicorn` directo.

**4. App móvil.**

```bash
cd mobile
npm install
cp .env.example .env               # EXPO_PUBLIC_API_URL
npx expo start
```

Usa la URL del backend según donde pruebes: `http://IP-DE-TU-PC:8000` en un celular real con Expo Go, `http://10.0.2.2:8000` en el emulador de Android y `http://localhost:8000` en el navegador.

**5. Entrar.** Con `AUTH_DEV=true` en el backend, la pantalla de inicio ofrece un **modo de prueba** que entra con cualquier correo sin Google: `jefe@barb.app` entra como jefe, `mateo@barb.app` como barbero y cualquier otro como cliente. El botón real de Google y las notificaciones push necesitan la app instalable (paso siguiente).

**6. APK instalable (opcional).** Con tu `mobile/eas.json` listo:

```bash
cd mobile
npx eas-cli build --platform android --profile preview
```

Para el detalle de Google Cloud y Firebase, ver [Acceso con Google](#5-acceso-con-google).

## Seguridad

- **El rol lo decide el servidor.** Sale del correo verificado por Google y se guarda en un JWT firmado (HS256, 30 días). El identificador del usuario sale siempre del token, nunca de lo que envíe la app.
- **Google se valida en la API.** `POST /auth/google` comprueba la firma del comprobante con las llaves públicas de Google, que sea para esta app, que lo emita Google, que no haya vencido y que el correo esté verificado.
- **La sesión se revisa en cada petición.** El personal se consulta en la base cada vez: si el jefe desactiva o retira a un barbero, su sesión deja de valer al instante.
- **Permisos por rol.** El barbero solo accede a sus propias citas. Solo el jefe administra servicios, equipo, horarios y reportes.
- **La base protege las reglas críticas.** Una restricción de exclusión (`cita_sin_solape`) impide citas solapadas aunque dos reservas lleguen a la vez. Las 26 tablas tienen RLS activado y la app no se conecta directo a la base.
- **Historial y auditoría.** Los cambios de las citas y las acciones del jefe quedan registrados, y las cancelaciones no borran datos.
- **Privacidad de la selfie.** Se borra con la "X", al subir otra foto o sola a los 30 minutos sin actividad. El barbero necesita el consentimiento del cliente antes de tomarla. Hay un límite de 20 análisis por cliente al día y de 2 MB por foto.
- **Secretos fuera del repositorio.** `.env`, `eas.json` y `google-services.json` están en `.gitignore`. `AUTH_DEV` es solo para desarrollo: en el código viene en `false` y el `.env.example` lo trae en `true` para pruebas locales. Nunca debe estar en `true` en un servidor publicado.

**Límites conocidos:**
- `CORS_ORIGINS` viene en `*` para desarrollo; en un servidor publicado hay que restringirlo.
- Las imágenes generadas por la IA se sirven por una URL con UUID imposible de adivinar, pero sin sesión.
- Para generar un corte, la selfie se envía a Replicate, que aplica su propia política de retención.
- Mientras la app de Google Cloud esté en modo *Testing*, solo entran los correos registrados como usuarios de prueba.

## Pruebas

| Qué | Cómo se corre |
|---|---|
| **API (pytest):** 269 pruebas de acceso, reservas, cita doble, horarios, precios, reportes, jefe, barbero, notificaciones e IA en modo simulado | `cd backend`, `pip install -r requirements.txt`, `export TEST_ADMIN_URL=postgresql://postgres:postgres@localhost:5432/postgres` y `pytest` |
| **Esquema SQL:** 128 pruebas del esquema, la disponibilidad y los permisos | Ejecuta `db/03_pruebas_local.sql` sobre una base recién creada (01 y 02 primero) |
| **Tipos de la app** | `cd mobile` y `npm run typecheck` |
| **Exportación de la app** | `cd mobile` y `npm run export:check` |

Las pruebas de la API crean su propia base temporal (`barb_api_test`) en el Postgres que indiques, usan datos de ejemplo y no tocan tu base real. Las pruebas de IA corren en modo simulado, sin llamar a Replicate ni gastar. En Windows, si pytest falla con `Psycopg cannot use the ProactorEventLoop`, ejecútalo así:

```
python -c "import asyncio, sys, pytest; asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy()); sys.exit(pytest.main(['-q']))"
```

Las pruebas SQL de disponibilidad suponen que "mañana" es día hábil. Si las corres un viernes o sábado, esas fallan por la fecha y no por el código.

## Créditos y componentes de terceros

El código de la app y del backend, el esquema de la base de datos, las reglas de recomendación y los prompts de la IA son trabajo del equipo (ver [Autores](#autores)). No se usó código de otros proyectos.

BarB se apoya en componentes y servicios de terceros, cada uno con su propia licencia:

- **Expo, React Native y expo-router**, para la app móvil.
- **FastAPI, psycopg y PyJWT**, para el backend.
- **Supabase (PostgreSQL)**, como base de datos.
- **MediaPipe de Google** (modelos Face Landmarker y HairSegmenter), para medir el rostro y detectar el cabello.
- **`black-forest-labs/flux-3-image` de Black Forest Labs, ejecutado en Replicate**, para generar las imágenes. Los términos de uso comercial del modelo están por confirmar; el proyecto es académico.
- **Google Sign-In y Firebase Cloud Messaging**, para el acceso y las notificaciones push.
- **Fraunces, Inter y JetBrains Mono**, tipografías de código abierto que se cargan con `@expo-google-fonts`.
- **Guías de barbería** (Gentleman's Gazette, The Manual, Man of Many, FashionBeans y Luxe Digital): el orden de los cortes por forma de rostro se basó en ellas y se validó con un barbero.

## Autores

- Angel Joel Guzman Vargas
- Josue Alberto Gomez Fuentes

## Documentación detallada

### Cómo funciona

**Acceso (un solo login para todos):** "Continuar con Google". El servidor valida el comprobante de Google y decide el rol por el correo:

| Correo | Rol | Pantallas |
|---|---|---|
| Está en `empleado.correo` con rol `JEFE` | jefe | zona del equipo |
| Está en `empleado.correo` con rol `BARBERO` | barbero | zona del equipo |
| Empleado desactivado | — | se rechaza ("cuenta desactivada") |
| Cualquier otro | cliente (se crea al primer ingreso) | reservar, mis citas, perfil |

Para dar de alta a un barbero basta con registrar su correo de Google en la tabla `empleado`.

**Cliente (Versión 3.2):** 4 pestañas — **Agendar**, **Mis citas**, **Estilo IA** y **Perfil**. En *Agendar* todo cabe en una sola pantalla corta y lo demás se abre en ventanas emergentes:

- **Servicios** (Versión 3.3): la pantalla muestra **dos filas compactas**, *Servicios* y *Combos* (cuántos hay, cuántos elegiste y un resumen de lo elegido). Al tocarlas se abre una **ventana inferior con su propio scroll**, así la pantalla no se alarga aunque el jefe agregue más servicios; el botón *Listo* queda fijo abajo. Los precios son **referenciales** (un rango, p. ej. $5 – $7) y el total también es un rango. Elige uno o varios (se suman duración y precios). Un **combo** (lo crea el jefe, con su propio rango) muestra "Combo · ahorras ~$X" y no se mezcla con los servicios que ya incluye. **Otro / personalizado** va solo: dura 1 hora y el precio queda "A confirmar" hasta que el barbero lo defina (la nota es obligatoria).
- **Horario** (ventana *Fecha y hora*): barbero, día y hora. Solo aparecen barberos activos; los días cerrados o libres del barbero se avisan.
- **Estilo de corte** (si algún servicio incluye cabello): *Tipo de corte* (catálogo con fotos) o *Recomendación IA* (las que ya generaste, con acceso directo a generar una nueva). Se ve una **vista previa del corte**.
- **Confirmar reserva** (ventana): resumen, **¿Para quién?** (para mí / otra persona) y nota. Al confirmar se muestra "¡Cita confirmada!".
- **Mis citas**: reprogramar y cancelar también son ventanas emergentes. **Perfil**: datos y cierre de sesión con ventana de confirmación.
- **Estilo IA**: cada propuesta muestra el **precio referencial** del corte (el rango del servicio de corte de cabello, que sigue al día si el jefe lo cambia; el barbero confirma el valor final). Foto (cámara o galería), *Personalizar* (forma de rostro, tipo y forma de cabello), *Generar corte* → 3 opciones en una ventana emergente (y *Mis recomendaciones* con las anteriores); *Elegir para mi cita* o *para una futura cita*; *Volver a generar*. **Son resultados de prueba** (se arman con los estilos del catálogo); quedan guardados en `analisis_ia` / `recomendacion_ia` y se enlazan a la cita. La foto aún no se sube.

**Barbero (Versión 2):** ve su **Agenda de hoy** (y los próximos días) con el resumen del día. Al tocar una cita ve contacto, tipo de corte, nota y precio, y puede:

- **Marcar atendido** (Versión 3.5): el pago es **solo en efectivo** y la app no cobra nada. El barbero escribe el **monto real cobrado**, que debe estar **dentro del rango de la cita** (suma de los rangos de todos sus servicios y extras); viene con el promedio puesto y botones Mín / Prom. / Máx. No pide motivo. Para dar un descuento, el jefe baja el mínimo del servicio (rango $0 – $0 = no se cobra). En el servicio personalizado ese monto es el **precio final**.
- **+ Servicio extra** (Versión 3.5): agrega a la cita un servicio **del catálogo del jefe** (nunca uno que ya está en la cita ni parte de un combo de la cita, ni combos, "Otro" o la simulación IA). Solo si **cabe** en el tiempo libre hasta su próxima cita o el fin de su horario; si no, avisa "No alcanza el tiempo". El extra alarga la cita, suma su rango y el cliente recibe un **aviso** dentro de la app. Se puede **Quitar** mientras la cita está por atender.
- **Estilo IA** (4.ª pestaña, Versión 3.5): elige a un cliente con cita hoy, marca el **consentimiento** (el texto avisa que la simulación tiene costo), toma la foto, personaliza (rostro, cabello, largo), espera la generación y ve 3 opciones con precio referencial. Puede **Mostrar al cliente** en pantalla completa y **Guardar en su cita de hoy**. Al generar se suma a la cita el servicio *Simulación de corte con IA* (lo crea el jefe, p. ej. $1 – $2, 0 min); se agrega **una sola vez** y el barbero puede quitarlo. Si el cliente genera desde su propia reserva, **no** se cobra. Hoy las propuestas son de prueba hasta integrar la IA real.
- **No asistió**: solo cuando la cita ya empezó.
- **Cancelar**: solo citas futuras, con un **mensaje estándar** ("Tu barbero no está disponible por el momento. Elige otro barbero u otro horario."). El cliente lo ve como aviso con el botón "Elegir otro horario" y en Mis citas.
- **Avisos**: citas nuevas, reprogramadas y canceladas, con contador en la pestaña.
- **Mi resumen** (en la Agenda): ventana con lo que atendió (hoy, 7 días o este mes): atendidas, no asistió, cobrado y la lista de lo que atendió, como constancia. Solo ve lo suyo; el análisis del negocio es del jefe.

El barbero solo ve y toca sus propias citas. Ve la **foto del tipo de corte** que eligió el cliente.

**Jefe (Versión 3):** 4 pestañas.

- **Reportes**: ingresos (solo citas atendidas), ticket promedio, citas por estado, gráfico por día, por barbero y servicios más pedidos. Rangos: hoy, 7 días, este mes.
- **Servicios**: dos filas (*Servicios* y *Combos*) que abren su lista en una ventana inferior con scroll; ahí se toca uno para editarlo (al cerrar el formulario se regresa a la lista). Crear, editar precio/duración y activar o desactivar servicios, y **crear combos** (elige los servicios que incluye y su precio; la duración es la suma y la app muestra cuánto ahorra el cliente). Segunda parte, **Estilos y fotos**: una fila *Estilos de corte* que abre la lista en ventana; crear estilos de corte y subirles una foto (la ven los clientes al elegir su corte y el barbero en la cita).
- **Equipo**: agregar barbero (con su Gmail), editar datos, **horario de la semana**, **horas adicionales** (más tiempo en el turno de un barbero un solo día, ver Versión 3.9), **días libres** (descanso o vacaciones de un solo barbero), desactivar/reactivar y **quitar como barbero**.
- **Calendario** (Versión 3.6, antes "Cierres"): todo lo que sale de la rutina semanal, en una sola lista con etiquetas **Cerrado**, **Descanso** y **Horario especial**. El botón *+ Agregar* ofrece tres cosas: cerrar la barbería un día, dar descanso a un barbero, o **abrir con horario especial** (una fecha con horas propias, p. ej. un domingo de 09:00 a 13:00, o un sábado que termina más tarde). El horario especial puede ser para toda la barbería o para un barbero; el del barbero gana al de la barbería, y ambos **reemplazan al horario semanal solo ese día**. El cierre y el descanso ganan siempre (no se puede abrir encima, y al cerrar un día se borra su horario especial). Si al crear o quitar un horario especial hay citas por atender que quedan fuera, la app las muestra y el jefe decide si las cancela (el cliente recibe el mensaje estándar y puede reagendar). Los clientes ven esas horas como disponibles sin ningún trámite extra; el tiempo libre de los servicios extra del barbero también las respeta.

**Regla de oro:** nada se cancela en silencio. Si desactivar a un barbero, cambiar un horario o cerrar un día deja citas por atender sin poder cumplirse, la app **muestra primero cuáles son** y solo con confirmación las cancela. Cada cliente recibe un aviso con el botón **Reagendar** (vuelve a armar la reserva con lo mismo y solo elige nuevo horario; si el barbero ya no está, elige otro). Todo queda en el historial y la auditoría, y el barbero recibe su aviso.

Mensajes estándar al cliente: barbero desactivado "El barbero ya no está disponible. Elige otro barbero y otro horario."; día libre del barbero "Tu barbero no estará disponible ese día. Elige otro barbero u otro horario."; cambio de horario "Tu barbero cambió su horario y tu cita quedó fuera. Elige otro horario."; día cerrado "La barbería no atenderá ese día. Elige otro día."

Al reservar, un día cerrado muestra **"No hay atención ese día"** y el día libre de un barbero muestra **"<Barbero> no está disponible ese día. Elige otro barbero u otro día."**

### Archivos de configuración (no vienen en el repositorio)

El repositorio es público, así que cada instalación crea sus propios archivos con datos propios. Todos tienen un ejemplo para copiar:

| Archivo | Para qué sirve | Cómo conseguirlo |
|---|---|---|
| `backend/.env` | Base de datos, firma de sesiones, Google e IA | Copia `backend/.env.example` y completa los valores (ver «2. Backend») |
| `mobile/.env` | URL de la API al probar con Expo | Copia `mobile/.env.example` (ver «3. App móvil») |
| `mobile/eas.json` | Perfiles para compilar el APK con EAS | Copia `mobile/eas.example.json` y cambia dos valores del perfil `preview`: `EXPO_PUBLIC_API_URL` (la URL pública del backend, por ejemplo la de ngrok) y `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` (el *Web client ID* de Google Cloud, ver «5. Acceso con Google») |
| `mobile/google-services.json` | Notificaciones push y compilación de Android | En la consola de Firebase crea un proyecto, agrega una app Android con el paquete `ec.barb.app` y descarga `google-services.json` dentro de `mobile/`. `mobile/google-services.example.json` muestra su forma |

Git ignora `mobile/eas.json` y `mobile/google-services.json`. El archivo `.easignore` de la raíz hace que EAS los suba igual al compilar, así que no lo borres. Para ver qué sube EAS sin compilar: `eas build:inspect --platform android --stage archive --output ./eas-archive`.

### 1. Base de datos (Supabase)

En el *SQL Editor* de tu proyecto, ejecuta en orden:

1. `db/01_schema.sql`
2. `db/02_seed.sql` (barbería, barberos, servicios, horarios, clientes y citas relativas a "hoy")

**Antes de probar como jefe**, cambia el correo del jefe de ejemplo por tu Gmail real (al final de `02_seed.sql` hay un comentario con la instrucción), o después de instalar:

```sql
update empleado set correo = 'tu@gmail.com' where rol = 'JEFE';
update empleado set correo = 'gmail.del.barbero@gmail.com' where nombres = 'Mateo';
```

**Si ya tenías una versión anterior instalada**, aplica en orden lo que te falte (cada migración se corre una sola vez):
`db/migrations/002_slots_v2.sql` → `003_correo_y_personalizado.sql` → `004_google.sql` → `005_jefe.sql` → `006_servicios_multiples.sql` → `007_precios_referenciales.sql` → `008_extras_barbero.sql` → `009_horario_especial.sql` → `010_favoritos_ia.sql` → `011_ia_real.sql` → `012_selfie_vence.sql` → `013_push.sql` → `014_horas_extra.sql` → `015_notificaciones_cliente.sql` → `016_barbero_retirado.sql`
(la 012 agrega `imagen_ia.vence_en`: la selfie ya no se guarda para siempre, se borra con la «X», al subir otra foto o sola a los 30 minutos sin actividad; las imágenes generadas se quedan en la galería; la 011 prepara la IA real: `analisis_ia.textura_cabello` (1A–4C) y `forma_detectada`, `recomendacion_ia.corte_codigo` y `nombre_corte` para los cortes del modelo, y la tabla `imagen_ia` con la selfie y las imágenes generadas; la 010 agrega `recomendacion_ia.favorita` para marcar ★ las propuestas de la IA)
(la 007 pasa los precios a rangos: `precio_min`/`precio_max`, con `precio_actual` como promedio calculado; conserva tus datos —los servicios existentes quedan con mínimo = máximo hasta que el jefe fije el rango real—; la 009 agrega la tabla `horario_especial` y la función `horario_del_dia()` (y reemplaza `slots_disponibles` para que la use); la 008 agrega los extras del barbero (`cita_servicio.es_extra`), la tabla `aviso_cliente`, el servicio marcado `es_simulacion_ia` y un catálogo básico de ejemplo (Diseño en el cabello, Diseño de barba, Mascarilla facial, Simulación de corte con IA; activa Perfilado de cejas), todo editable por el jefe; la 006 permite varios servicios por cita y combos; la 004 agrega `google_sub`/`foto_url`, quita la unicidad del celular y elimina la tabla de códigos).

### 2. Backend

Requiere Python 3.10 o superior.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-ia.txt   # Estilo IA real (MediaPipe + Replicate); para pruebas sin gastar usa IA_MODO=simulado
cp .env.example .env     # completa DATABASE_URL (pooler de Supabase), JWT_SECRET y REPLICATE_API_TOKEN
python run.py        # en Windows usa este (no "uvicorn" directo); recarga manual con Ctrl+C y de nuevo
```

Variables importantes (`backend/.env`):

| Variable | Para qué |
|---|---|
| `DATABASE_URL` | Conexión de Supabase (Project Settings → Database → pooler, modo Transaction) |
| `JWT_SECRET` | Firma de sesiones. Usa `python -c "import secrets;print(secrets.token_urlsafe(48))"` |
| `GOOGLE_CLIENT_IDS` | Client IDs de Google Cloud (web y android) separados por coma (ver «5. Acceso con Google») |
| `IA_MODO` | `real` (por defecto) usa el modelo de IA; `simulado` hace el mismo flujo sin gastar ni descargar nada |
| `REPLICATE_API_TOKEN` | Token de Replicate para generar las imágenes del Estilo IA (cada imagen cuesta). Sin él, `real` responde 503 |
| `AUTH_DEV` | `true` = permite entrar con **cualquier correo sin Google** (para Expo Go y pruebas) |

> ⚠️ **`AUTH_DEV=true` es solo para desarrollo.** Cualquiera que llegue a la API podría entrar como jefe escribiendo su correo. Debe estar en `false` (o ausente) en cualquier servidor publicado.

Documentación interactiva: http://localhost:8000/docs

#### Cómo se valida a Google

La app obtiene de Google un *ID token* firmado; la API (`POST /auth/google`) comprueba la firma con las llaves públicas de Google, que el token sea para **esta** app (`aud`), que lo emita Google (`iss`), que no haya vencido y que el correo esté verificado. Solo entonces crea la sesión (JWT propio, 30 días, con el rol).

#### Pruebas

Necesitan un Postgres local (crean su propia base `barb_api_test`):

```bash
export TEST_ADMIN_URL=postgresql://postgres:postgres@localhost:5432/postgres
pytest            # pruebas de API (Google, personalizado, varios servicios y combos, Estilo IA en modo simulado, barbero y jefe)
```

`db/03_pruebas_local.sql` tiene 128 pruebas SQL del esquema (las de disponibilidad suponen que "mañana" es día hábil: si lo corres un viernes o sábado, esas fallan por la fecha y no por el código). **Córrelo sobre una base recién creada** (01 + 02 y luego 03); dos veces seguidas sobre la misma base dan errores falsos.

### 3. App móvil

```bash
cd mobile
npm install
cp .env.example .env     # EXPO_PUBLIC_API_URL
npx expo start
```

`EXPO_PUBLIC_API_URL` según dónde pruebes:

| Dónde | URL |
|---|---|
| Celular real con Expo Go | `http://IP-DE-TU-PC:8000` (misma red Wi-Fi) |
| Emulador Android | `http://10.0.2.2:8000` |
| Simulador iOS / navegador | `http://localhost:8000` |

**Avisos y push:** dentro de la app los avisos se actualizan solos cada 30 s. Las notificaciones push al celular (con la app cerrada) **no funcionan en Expo Go en Android** desde el SDK 53: necesitan la versión instalable de la app (ver «5. Acceso con Google»).

**En Expo Go** el botón "Continuar con Google" todavía avisa que se activa en la versión instalable (Google Sign-In usa librerías nativas que Expo Go no trae). Usa el **modo de prueba** de la misma pantalla (aparece mientras el servidor tenga `AUTH_DEV=true`):

- cualquier correo nuevo → entras como **cliente**;
- `mateo@barb.app` (o el correo que le pongas al barbero) → entras como **barbero**;
- `jefe@barb.app` (o tu Gmail si lo cambiaste) → entras como **jefe**.

Verificaciones: `npm run typecheck` y `npm run export:check`.

### 4. Decisiones tomadas

- "Corte + barba" es un servicio del catálogo; una cita = un servicio.
- Tipo de corte (`estilo_corte`) y recomendación de IA son mutuamente excluyentes.
- Una sola columna `estado` en `cita`, con `CANCELADA`.
- Rejilla de horarios de 30 min (`PASO_GRILLA_MINUTOS`).
- Precio y duración se guardan en la cita al reservar (si el servicio cambia de precio, la cita no cambia).
- **Precios referenciales (Versión 3.3):** cada servicio y combo tiene un rango (`precio_min`–`precio_max`); `precio_actual` es el promedio (columna generada). El cliente ve el rango; mientras la cita está por atender se usa el **promedio**; al marcarla atendida el barbero registra el **monto real en efectivo** (dentro del rango) y **reportes e ingresos usan ese monto real** (repartido proporcionalmente entre sus servicios). En "Otro / personalizado" el barbero sigue confirmando el precio final. El jefe edita los rangos en *Servicios y precios* (campos Mínimo y Máximo; el máximo no puede ser menor que el mínimo).
- "Otro / personalizado" es un servicio más del catálogo (60 min, $0 "por confirmar"), uno por barbería; la descripción es obligatoria (la base de datos lo exige).
- El rol se decide en el servidor por el correo; la app no puede "elegir" ser jefe. Si desactivan a un empleado, su sesión deja de valer de inmediato.
- Un correo registrado como empleado nunca se crea como cliente, salvo que el jefe use *Quitar como barbero* (Equipo → ficha → Datos y estado). Eso marca al barbero como retirado (`empleado.retirado_en`, migración 016): cancela sus citas por atender (con confirmación), apaga sus avisos push y, desde ese momento, la persona entra a la app como un cliente más (si ya había sido cliente, recupera su cuenta). Su historial y los reportes se conservan. Los retirados aparecen en *Anteriores*; con *Volver a agregar* (o agregándolo de nuevo con el mismo correo) recupera su ficha y su horario.
- Cancelar una cita desde el barbero no pide motivo: usa siempre el mensaje estándar. Si el jefe desactiva a un barbero, sus citas pendientes se cancelan (con confirmación previa) con "El barbero ya no está disponible".
- Marcar atendido se permite desde el día de la cita; "no asistió" solo después de la hora de inicio; cancelar solo antes de que empiece.
- Las fotos de estilos se guardan en la base (máx. 500 KB, JPG/PNG/WebP; la app las achica sola) y se sirven sin sesión, como un menú público. Cuando haya muchas, se pasan a Supabase Storage.
- Un día libre de barbero y un cierre de toda la barbería son cosas distintas (`dia_libre_barbero` / `dia_no_laborable`).
- El horario de un barbero nuevo arranca lunes a viernes 09:00–18:00; el jefe lo ajusta en su ficha.
- El celular del cliente es solo un dato de contacto opcional (ya no identifica ni se verifica).

### 5. Acceso con Google

El botón real de Google ya funciona en la app instalable (*development build* o APK de EAS). En Expo Go no, porque no trae el módulo nativo de Google Sign-In: ahí se usa el modo de prueba. Así está configurado:

1. **Google Cloud Console** → proyecto → *OAuth consent screen* (External, modo *Testing*), con los Gmail del equipo, el jefe y los barberos como **test users**.
2. Dos *OAuth client IDs*: **Web** (lo valida el backend) y **Android** (paquete `ec.barb.app` + huella SHA-1 de la build).
3. Ambos en `GOOGLE_CLIENT_IDS` del backend, y el Web client ID en `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` de la app.
4. APK generado con EAS (`eas build --platform android --profile preview`, con tu `mobile/eas.json`; ver "Archivos de configuración"). Si no tienes `eas`, usa `npx eas-cli build ...`.
5. `mobile/src/auth/google.ts` obtiene el `idToken` de Google y el backend lo valida (ver "Cómo se valida a Google").

Mientras la app OAuth esté en modo *Testing*, solo entran los correos de la lista de test users.

### Versión 3.7 — cambios pedidos por el equipo de trabajo

- **Reportes del jefe:** encabezado compacto con selector de barbero (*Todos* o uno) y periodo (Hoy, 7 días, Este mes, Mes pasado); pestañas *Resumen · Barberos · Servicios* (con un barbero: *Resumen · Citas · Servicios*). Gráfico por día con eje en $, promedio, mejor día y días sin atención atenuados; "Hoy" se ve por hora. *Barberos*: ranking (ingresos / atendidas / ticket), **Comparar** (lado a lado, 2–4 barberos) y **Tabla** con todos (mejor en verde, peor en rojo, fila Promedio). API: `GET /jefe/reportes?desde&hasta&id_empleado` y `GET /jefe/reportes/citas`.
- **Cita doble:** una cuenta no puede reservar dos citas a la misma hora **para la misma persona**; sí puede para otra persona (otro nombre), hasta **3 citas a la vez**. Se valida al crear y al reprogramar. En Agendar, *¿Para quién?* va antes del horario y las horas en conflicto salen tachadas (`GET /citas/horas-bloqueadas`). No necesita SQL.
- **Estilo IA:** foto vertical 3:4, tarjeta *Tus opciones* (Últimas 3 / Anteriores), toque en un corte → detalle grande, **★ favoritos** (`PUT /ia/recomendaciones/{id}/favorita`) y *Elegir para mi cita* lleva directo a Agendar con el estilo y el servicio de corte ya elegidos. *Tipo de corte* también abre el detalle grande.

### Versión 3.8 — cambios aprobados por el equipo de trabajo (no hay migraciones nuevas)

- **Agenda del jefe:** pestaña *Agenda* para los tres roles. El jefe ve las citas del día de todos los barberos (con selector de barbero) y abre el mismo detalle que el barbero, pero solo puede **cancelar** (no atender, ni extras, ni "no asistió", ni IA). Si cancela una cita, el **barbero recibe el aviso** "Cita cancelada por el jefe" y el **cliente ve** "La barbería canceló tu cita. Elige otro barbero u otro horario." (no el mensaje del barbero). La foto del corte/IA en la ficha de la cita se puede **ampliar** (barbero y jefe). API: `GET /jefe/agenda?fecha`.
- **El jefe agenda una cita (cliente de mostrador):** solo servicios normales del catálogo (sin "Otro / personalizado" ni IA), con **tipo de corte opcional** (los estilos del catálogo, igual que el cliente; solo aparece si el servicio incluye cabello y se guarda en `cita.id_estilo`). Pide nombre y celular del cliente; la cita queda a nombre de la cuenta técnica `mostrador@barb.local` (inactiva, no inicia sesión) con el nombre real en `alias_cliente` y el celular en `telefono_contacto`. No aplica la regla de cita doble. El barbero recibe el aviso "Agendada por el jefe". API: `GET /jefe/agendar/catalogo` (incluye `estilos`), `GET /jefe/agendar/disponibilidad`, `POST /jefe/citas` (acepta `id_estilo`).
- **Reportes del jefe:** periodos Hoy, 7 días, Este mes, Mes pasado, Elegir un mes, Rango de fechas (máx. 366 días) y Todo el año (barras por mes con ▲/▼ % contra el mes anterior). Resumen con línea contra el periodo anterior y dona de estados; *Barberos* con variación y mini tendencia de 7 semanas (se mantienen *Comparar* y *Tabla*); *Servicios* con mapa de calor (promedio de citas por día de atención, lunes a sábado).
- **Mi resumen del barbero:** cifras + gráfica corta. Ve Hoy, 7 días y Este mes (y **Mes pasado solo los primeros 7 días del mes**; los datos no se borran, el jefe los sigue viendo). Las citas están en *Ver mis citas*: agrupadas por día, con filtro Atendidas / No asistió / Canceladas y de 5 días en 5 días. API: `GET /personal/resumen`, `GET /personal/resumen/citas`.
- Fuera de alcance (trabajo futuro): exportar a Excel y comparar un mes arbitrario contra otro.

### Versión 3.9 - horas adicionales, avisos al cliente y textos directos

Requiere las migraciones `014_horas_extra.sql`, `015_notificaciones_cliente.sql` y `016_barbero_retirado.sql`.

- **Horas adicionales de un barbero (un solo día):** en *Equipo* > barbero > *Horas adicionales*, el jefe suma tiempo al turno de un barbero para una fecha (por ejemplo, 09:00 a 18:00 más 2 h queda 09:00 a 20:00 ese día). El horario semanal no cambia.
  - Se agregan al final del turno o antes de la entrada, de 30 en 30 minutos (chips +30 min, +1 h, +2 h, +3 h). El turno no puede terminar después de las 23:00 ni empezar antes de las 05:00.
  - No se pueden agregar en una fecha pasada, un día cerrado, un día libre o de descanso del barbero, ni a un barbero desactivado. Hay una por barbero y fecha.
  - Agregarlas nunca afecta citas existentes. Quitarlas con citas dentro de esas horas muestra primero cuáles son y, si el jefe confirma, las cancela con el mensaje estándar. Cerrar el día, marcar el día libre o quitar el día de trabajo también las borra.
  - Los clientes ven esas horas como disponibles sin ningún trámite extra. API (jefe): `POST /jefe/equipo/{id}/horas-extra`, `GET .../horas-extra/{id_hora_extra}/afectadas` y `DELETE .../horas-extra/{id_hora_extra}`.
- **Avisos al cliente:** la pestaña *Avisos* del cliente (con contador) guarda el historial de las cancelaciones que hace la barbería. Solo se avisa cuando la barbería cancela, no cuando el cliente cancela la suya:
  - un barbero o el jefe cancela una cita: `CITA_CANCELADA`;
  - se cierra un día de toda la barbería con citas: `BARBERIA_CERRADA`;
  - un barbero queda libre un día con citas: `BARBERO_AUSENTE`;
  - el resto de cancelaciones masivas del jefe (cambio de horario, horas adicionales quitadas, barbero desactivado o retirado) también llegan como `CITA_CANCELADA`.
  - Las citas agendadas por el personal con un nombre de mostrador no generan aviso. Además del historial, el cliente recibe una **notificación push** (necesita el APK instalable, igual que el barbero). API: `GET /notificaciones`, `POST /notificaciones/leer` y `POST /notificaciones/dispositivo`.
- **Quitar como barbero:** el jefe puede devolver a un barbero a cliente conservando su historial (ver «4. Decisiones tomadas», última decisión sobre empleados). Los retirados aparecen en *Anteriores* y se pueden volver a agregar.
- **Textos más directos:** las instrucciones y avisos de la app se acortaron a una o dos frases cortas, sin cambiar lo que hace cada pantalla.
