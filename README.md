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

Reglas de negocio, instalación paso a paso, decisiones de diseño y cambios por versión: [Explicación detallada](Explicacion_detallada.md).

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

Para el detalle de Google Cloud y Firebase, ver [Acceso con Google](#acceso-con-google) y [Archivos de configuración](#archivos-de-configuración-no-vienen-en-el-repositorio).

### Archivos de configuración (no vienen en el repositorio)

El repositorio es público, así que cada instalación crea sus propios archivos con datos propios. Todos tienen un ejemplo para copiar:

| Archivo | Para qué sirve | Cómo conseguirlo |
|---|---|---|
| `backend/.env` | Base de datos, firma de sesiones, Google e IA | Copia `backend/.env.example` y completa los valores (paso 3) |
| `mobile/.env` | URL de la API al probar con Expo | Copia `mobile/.env.example` (paso 4) |
| `mobile/eas.json` | Perfiles para compilar el APK con EAS | Copia `mobile/eas.example.json` y cambia dos valores del perfil `preview`: `EXPO_PUBLIC_API_URL` (la URL pública del backend, por ejemplo la de ngrok) y `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` (el *Web client ID* de Google Cloud, ver [Acceso con Google](#acceso-con-google)) |
| `mobile/google-services.json` | Notificaciones push y compilación de Android | En la consola de Firebase crea un proyecto, agrega una app Android con el paquete `ec.barb.app` y descarga `google-services.json` dentro de `mobile/`. `mobile/google-services.example.json` muestra su forma |

Git ignora `mobile/eas.json` y `mobile/google-services.json`. El archivo `.easignore` de la raíz hace que EAS los suba igual al compilar, así que no lo borres. Para ver qué sube EAS sin compilar: `eas build:inspect --platform android --stage archive --output ./eas-archive`.

### Acceso con Google

El botón real de Google ya funciona en la app instalable (*development build* o APK de EAS). En Expo Go no, porque no trae el módulo nativo de Google Sign-In: ahí se usa el modo de prueba. Para activarlo:

1. **Google Cloud Console** → proyecto → *OAuth consent screen* (External, modo *Testing*), con los Gmail del equipo, el jefe y los barberos como **test users**.
2. Dos *OAuth client IDs*: **Web** (lo valida el backend) y **Android** (paquete `ec.barb.app` + huella SHA-1 de la build).
3. Ambos en `GOOGLE_CLIENT_IDS` del backend, y el Web client ID en `EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID` de la app.
4. APK generado con EAS (paso 6) y tu `mobile/eas.json`.
5. `mobile/src/auth/google.ts` obtiene el `idToken` de Google y el backend lo valida (ver [Seguridad](#seguridad)).

Mientras la app OAuth esté en modo *Testing*, solo entran los correos de la lista de test users.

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
