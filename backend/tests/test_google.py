"""Acceso con Google: validación del comprobante (con llaves de prueba) y roles por correo."""
import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import google
from app.config import get_settings

AUD_WEB = "cliente-web.apps.googleusercontent.com"
AUD_ANDROID = "cliente-android.apps.googleusercontent.com"
KID = "llave-de-prueba-1"

# Par de llaves de prueba: hace de "Google" en estas pruebas.
_PRIV = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTRA = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk(priv, kid):
    d = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(priv.public_key()))
    return {**d, "kid": kid, "alg": "RS256", "use": "sig"}


@pytest.fixture(autouse=True)
def google_falso(monkeypatch):
    """Las llaves públicas de 'Google' salen de un transporte falso; se cuentan las descargas."""
    llamadas = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        llamadas["n"] += 1
        assert str(request.url) == google.CERTS_URL
        return httpx.Response(200, json={"keys": [_jwk(_PRIV, KID)]})

    monkeypatch.setattr(google._CacheLlaves, "transporte", httpx.MockTransport(handler))
    monkeypatch.setattr(google._CacheLlaves, "llaves", {})
    monkeypatch.setattr(google._CacheLlaves, "vence", 0.0)
    return llamadas


def comprobante(*, sub="g-100", email="nuevo@gmail.com", verificado=True, aud=AUD_WEB,
                iss="https://accounts.google.com", exp=None, priv=None, kid=KID, **extra) -> str:
    ahora = int(time.time())
    datos = {"iss": iss, "aud": aud, "sub": sub, "email": email, "email_verified": verificado,
             "given_name": "Nuevo", "family_name": "Cliente", "picture": "https://foto/x.png",
             "iat": ahora, "exp": exp if exp is not None else ahora + 3600, **extra}
    return jwt.encode(datos, priv or _PRIV, algorithm="RS256", headers={"kid": kid})


def entrar(client, token):
    return client.post("/auth/google", json={"id_token": token})


# Cliente nuevo
def test_cliente_nuevo_con_google(client, db):
    r = entrar(client, comprobante(sub="g-nuevo", email="Nuevo.Cliente@Gmail.com"))
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["rol"] == "cliente" and d["empleado"] is None
    c = d["cliente"]
    assert c["correo"] == "nuevo.cliente@gmail.com"
    assert (c["nombres"], c["apellidos"], c["foto_url"]) == ("Nuevo", "Cliente", "https://foto/x.png")
    fila = db.execute("select google_sub, correo_verificado_en is not null as ok from cliente where correo = %s",
                      ("nuevo.cliente@gmail.com",)).fetchone()
    assert fila["google_sub"] == "g-nuevo" and fila["ok"]
    # el token sirve para el área del cliente y no para la del personal
    h = {"Authorization": f"Bearer {d['token']}"}
    assert client.get("/me", headers=h).status_code == 200
    assert client.get("/personal/yo", headers=h).status_code == 403


def test_entrar_otra_vez_no_duplica_ni_pisa_el_perfil(client, db):
    entrar(client, comprobante(sub="g-rep", email="rep@gmail.com"))
    h = {"Authorization": f"Bearer {entrar(client, comprobante(sub='g-rep', email='rep@gmail.com')).json()['token']}"}
    client.patch("/me", json={"nombres": "Reina"}, headers=h)
    r = entrar(client, comprobante(sub="g-rep", email="rep@gmail.com", given_name="Otro"))
    assert r.json()["cliente"]["nombres"] == "Reina"        # lo editado no se pisa con lo de Google
    assert db.execute("select count(*) as n from cliente where google_sub = 'g-rep'").fetchone()["n"] == 1


def test_google_une_con_un_cliente_existente_por_correo(client, db):
    antes = db.execute("select id_cliente from cliente where correo = 'laura@ejemplo.com'").fetchone()["id_cliente"]
    r = entrar(client, comprobante(sub="g-laura", email="laura@ejemplo.com"))
    assert r.json()["cliente"]["id_cliente"] == str(antes)           # mismo cliente, con su historial
    fila = db.execute("select google_sub from cliente where id_cliente = %s", (antes,)).fetchone()
    assert fila["google_sub"] == "g-laura"
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert len(client.get("/citas", headers=h).json()) > 0


# Personal
def test_correo_de_empleado_entra_como_barbero(client):
    r = entrar(client, comprobante(sub="g-mateo", email="mateo@barb.app"))
    d = r.json()
    assert d["rol"] == "barbero" and d["cliente"] is None
    assert d["empleado"]["nombres"] == "Mateo" and d["empleado"]["rol"] == "BARBERO"
    h = {"Authorization": f"Bearer {d['token']}"}
    assert client.get("/personal/yo", headers=h).json()["correo"] == "mateo@barb.app"
    # el personal no usa las pantallas del cliente
    assert client.get("/me", headers=h).status_code == 403
    assert client.get("/citas", headers=h).status_code == 403


def test_correo_del_jefe_entra_como_jefe(client):
    d = entrar(client, comprobante(sub="g-jefe", email="JEFE@barb.app")).json()
    assert d["rol"] == "jefe" and d["empleado"]["rol"] == "JEFE"


def test_empleado_desactivado_no_entra(client):
    r = entrar(client, comprobante(sub="g-andres", email="andres@barb.app"))      # Andrés está inactivo
    assert r.status_code == 403 and "desactivado" in r.json()["detail"]


def test_si_desactivan_al_empleado_su_sesion_deja_de_valer(client, db):
    h = {"Authorization": f"Bearer {entrar(client, comprobante(sub='g-diego', email='diego@barb.app')).json()['token']}"}
    assert client.get("/personal/yo", headers=h).status_code == 200
    db.execute("update empleado set activo = false where correo = 'diego@barb.app'")
    try:
        assert client.get("/personal/yo", headers=h).status_code == 401
    finally:
        db.execute("update empleado set activo = true where correo = 'diego@barb.app'")


def test_correo_de_empleado_no_puede_ser_cliente(client, db):
    entrar(client, comprobante(sub="g-mateo2", email="mateo@barb.app"))
    assert db.execute("select count(*) as n from cliente where correo = 'mateo@barb.app'").fetchone()["n"] == 0


# Comprobantes inválidos
@pytest.mark.parametrize("nombre,token", [
    ("para otra app", lambda: comprobante(aud="otra-app.apps.googleusercontent.com")),
    ("emisor falso", lambda: comprobante(iss="https://evil.example.com")),
    ("vencido", lambda: comprobante(exp=int(time.time()) - 3600)),
    ("firmado con otra llave", lambda: comprobante(priv=_OTRA)),
    ("llave desconocida", lambda: comprobante(kid="no-existe")),
    ("basura", lambda: "esto.no.es-un-jwt-pero-es-largo"),
])
def test_comprobante_invalido(client, nombre, token):
    assert entrar(client, token()).status_code == 401, nombre


def test_comprobante_sin_firma_se_rechaza(client):
    sin_firma = jwt.encode({"iss": "https://accounts.google.com", "aud": AUD_WEB, "sub": "x",
                            "email": "evil@gmail.com", "email_verified": True,
                            "exp": int(time.time()) + 3600}, key=None, algorithm="none")
    assert entrar(client, sin_firma).status_code == 401


def test_correo_sin_verificar_se_rechaza(client):
    r = entrar(client, comprobante(verificado=False))
    assert r.status_code == 401 and "verificado" in r.json()["detail"]


def test_acepta_el_client_id_de_android(client):
    assert entrar(client, comprobante(aud=AUD_ANDROID, sub="g-and", email="and@gmail.com")).status_code == 200


def test_email_verified_como_texto(client):
    assert entrar(client, comprobante(verificado="true", sub="g-txt", email="txt@gmail.com")).status_code == 200


def test_sin_configurar_google(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "google_client_ids", "")
    r = entrar(client, comprobante())
    assert r.status_code == 503 and "configurado" in r.json()["detail"]


def test_las_llaves_de_google_se_guardan_en_cache(client, google_falso):
    entrar(client, comprobante(sub="g-c1", email="c1@gmail.com"))
    entrar(client, comprobante(sub="g-c2", email="c2@gmail.com"))
    assert google_falso["n"] == 1


def test_si_google_no_responde_devuelve_502(client, monkeypatch):
    monkeypatch.setattr(google._CacheLlaves, "transporte",
                        httpx.MockTransport(lambda r: httpx.Response(500)))
    assert entrar(client, comprobante()).status_code == 502


def test_google_rota_sus_llaves(client, monkeypatch, google_falso):
    """Si llega un kid nuevo, se vuelven a descargar las llaves."""
    entrar(client, comprobante(sub="g-r1", email="r1@gmail.com"))
    nueva = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(google._CacheLlaves, "transporte", httpx.MockTransport(
        lambda r: httpx.Response(200, json={"keys": [_jwk(_PRIV, KID), _jwk(nueva, "llave-2")]})))
    r = entrar(client, comprobante(sub="g-r2", email="r2@gmail.com", priv=nueva, kid="llave-2"))
    assert r.status_code == 200
