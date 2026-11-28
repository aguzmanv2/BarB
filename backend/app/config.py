from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Conexión directa a Postgres (Supabase: Project Settings → Database → Connection string).
    database_url: str
    # Firma de los tokens de sesión del cliente. Genera uno largo y aleatorio.
    jwt_secret: str
    jwt_expire_days: int = 30

    # Acceso con Google (cliente, barbero y jefe)
    # Client IDs de Google Cloud que pueden emitir comprobantes para esta app, separados por coma
    # (el "web" y el "android"). Vacío = el acceso con Google aún no está configurado.
    google_client_ids: str = ""
    # Solo desarrollo y pruebas: habilita POST /auth/dev para entrar con cualquier correo
    # sin Google (útil en Expo Go). NUNCA lo actives en producción.
    auth_dev: bool = False

    # Si hay varias barberías activas, indica cuál atiende esta app.
    barberia_id: str | None = None
    # Cada cuántos minutos se ofrecen horarios (0, 30, 60...).
    paso_grilla_minutos: int = 30
    # Cuántos días hacia adelante se puede reservar.
    dias_reserva_max: int = 30

    cors_origins: str = "*"

    # Estilo IA
    # "real": analiza la selfie con MediaPipe y genera las imágenes con flux-3-image (Replicate; cada imagen cuesta).
    # "simulado": sin MediaPipe ni Replicate (forma ovalada fija y la foto sin cambios): solo para probar la app sin gastar.
    ia_modo: str = "real"
    # Clave de Replicate (replicate.com/account/api-tokens). Solo en el .env del servidor, nunca en la app.
    replicate_api_token: str = ""
    # Dónde se guardan los modelos de MediaPipe (se bajan solos la primera vez).
    ia_modelos_dir: str = "modelos_ia"

    # Push al barbero (Expo)
    # "real": el servidor manda los avisos a Expo Push. "simulado": no manda nada (pruebas y desarrollo sin app instalable).
    push_modo: str = "real"
    # Token de acceso de Expo (expo.dev → Account settings → Access tokens). Con «Enhanced security» activado, Expo
    # rechaza los envíos que no lo traigan. Solo en el .env del servidor.
    expo_access_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
