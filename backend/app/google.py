"""Verificación del comprobante (ID token) de "Continuar con Google": firma de Google (llaves públicas en caché), audience en
GOOGLE_CLIENT_IDS, issuer de Google, no vencido y correo verificado.
"""
import logging
import re
import time
from dataclasses import dataclass

import httpx
import jwt
from fastapi import HTTPException

from .config import get_settings

log = logging.getLogger("barb.google")

CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ["accounts.google.com", "https://accounts.google.com"]
MSG_INVALIDO = "No pudimos verificar tu cuenta de Google. Intenta de nuevo."

_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class PerfilGoogle:
    sub: str | None
    correo: str
    nombres: str | None = None
    apellidos: str | None = None
    foto: str | None = None


def normalizar_correo(valor: str) -> str:
    c = (valor or "").strip().lower()
    if len(c) > 254 or not _CORREO.match(c):
        raise HTTPException(422, "Ingresa un correo válido.")
    return c


class _CacheLlaves:
    llaves: dict[str, dict] = {}
    vence: float = 0.0
    transporte: httpx.AsyncBaseTransport | None = None      # lo cambian las pruebas


async def _descargar_llaves() -> None:
    try:
        async with httpx.AsyncClient(timeout=10, transport=_CacheLlaves.transporte) as c:
            r = await c.get(CERTS_URL)
        r.raise_for_status()
        llaves = {k["kid"]: k for k in r.json()["keys"]}
    except (httpx.HTTPError, KeyError, ValueError) as e:
        log.error("No se pudieron descargar las llaves de Google: %s", e)
        raise HTTPException(502, "No pudimos contactar a Google. Intenta de nuevo.") from None
    _CacheLlaves.llaves = llaves
    _CacheLlaves.vence = time.monotonic() + 3600


async def _llave(kid: str):
    if time.monotonic() > _CacheLlaves.vence or kid not in _CacheLlaves.llaves:
        await _descargar_llaves()          # también cubre la rotación de llaves de Google
    jwk = _CacheLlaves.llaves.get(kid)
    if jwk is None:
        raise HTTPException(401, MSG_INVALIDO)
    return jwt.PyJWK(jwk).key


def client_ids() -> list[str]:
    return [c.strip() for c in get_settings().google_client_ids.split(",") if c.strip()]


async def verificar_id_token(token: str) -> PerfilGoogle:
    ids = client_ids()
    if not ids:
        raise HTTPException(503, "El acceso con Google aún no está configurado.")
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        if not kid:
            raise jwt.InvalidTokenError("sin kid")
        datos = jwt.decode(
            token, await _llave(kid), algorithms=["RS256"], audience=ids, issuer=ISSUERS,
            leeway=10, options={"require": ["exp", "iss", "aud", "sub"]})
    except jwt.PyJWTError as e:
        log.info("Comprobante de Google rechazado: %s", e)
        raise HTTPException(401, MSG_INVALIDO) from None

    correo = (datos.get("email") or "").strip().lower()
    verificado = datos.get("email_verified") in (True, "true")
    if not correo or not verificado:
        raise HTTPException(401, "Tu correo de Google no está verificado.")
    return PerfilGoogle(
        sub=str(datos["sub"]), correo=correo,
        nombres=datos.get("given_name") or datos.get("name"),
        apellidos=datos.get("family_name"), foto=datos.get("picture"))
