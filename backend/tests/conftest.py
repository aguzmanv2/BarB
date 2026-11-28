"""Pruebas contra un Postgres REAL (no mocks): crea una base nueva con el
esquema y el seed de ../db y levanta la API sobre ella.

Necesitas un Postgres 16 accesible. Por defecto:
    postgresql://postgres:postgres@localhost:54329/postgres
(`docker compose up -d` en la raíz lo levanta). Para otro, define TEST_ADMIN_URL.
"""
import os
import pathlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg
import pytest
from psycopg.rows import dict_row

ROOT = pathlib.Path(__file__).resolve().parents[2]
DB_DIR = ROOT / "db"
ADMIN_URL = os.environ.get("TEST_ADMIN_URL", "postgresql://postgres:postgres@localhost:54329/postgres")
TEST_DB = "barb_api_test"
ZONA = ZoneInfo("America/Guayaquil")


def _url(nombre: str) -> str:
    return ADMIN_URL.rsplit("/", 1)[0] + "/" + nombre


@pytest.fixture(scope="session", autouse=True)
def base_de_datos():
    with psycopg.connect(ADMIN_URL, autocommit=True) as c:
        c.execute(f"drop database if exists {TEST_DB} with (force)")
        c.execute(f"create database {TEST_DB}")
    with psycopg.connect(_url(TEST_DB), autocommit=True) as c:
        c.execute((pathlib.Path(__file__).parent / "supabase_stub.sql").read_text())
        c.execute((DB_DIR / "01_schema.sql").read_text())
        c.execute((DB_DIR / "02_seed.sql").read_text())
    os.environ.update(DATABASE_URL=_url(TEST_DB), JWT_SECRET="t" * 48, AUTH_DEV="true", GOOGLE_CLIENT_IDS="cliente-web.apps.googleusercontent.com,cliente-android.apps.googleusercontent.com",
                      PASO_GRILLA_MINUTOS="30", DIAS_RESERVA_MAX="30", IA_MODO="simulado", PUSH_MODO="simulado")
    yield


@pytest.fixture(scope="session")
def db(base_de_datos):
    with psycopg.connect(_url(TEST_DB), autocommit=True, row_factory=dict_row) as c:
        yield c


@pytest.fixture(scope="session")
def client(base_de_datos):
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        yield c


def iniciar_sesion(client, correo: str, nombres: str | None = None) -> dict:
    """Entra con el modo desarrollo (AUTH_DEV): el mismo código que Google, sin Google."""
    r = client.post("/auth/dev", json={"correo": correo, "nombres": nombres})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def laura(client):
    """Cliente del seed (laura@ejemplo.com, +593990004521)."""
    return iniciar_sesion(client, "laura@ejemplo.com")


@pytest.fixture(scope="session")
def otro(client):
    """Otro cliente, creado al entrar por primera vez."""
    return iniciar_sesion(client, "otro@ejemplo.com")


@pytest.fixture(scope="session")
def jefe(client):
    """Jefe del seed (jefe@barb.app)."""
    return iniciar_sesion(client, "jefe@barb.app")


@pytest.fixture(scope="session")
def mateo(client):
    """Barbero del seed (mateo@barb.app)."""
    return iniciar_sesion(client, "mateo@barb.app")


@pytest.fixture(scope="session")
def diego(client):
    """Otro barbero del seed (diego@barb.app)."""
    return iniciar_sesion(client, "diego@barb.app")


@pytest.fixture(scope="session")
def ids(client, laura):
    cat = client.get("/catalogo", headers=laura).json()
    return {
        "servicio": {s["nombre"]: s["id_servicio"] for s in cat["servicios"]},
        "barbero": {b["nombres"]: b["id_empleado"] for b in cat["barberos"]},
        "estilo": {e["nombre"]: e["id_estilo"] for e in cat["estilos"]},
    }


@pytest.fixture(scope="session")
def fechas(db):
    """14 días hábiles (lun-vie, sin feriados) desde hoy+3, para aislar cada prueba."""
    feriados = {r["fecha"] for r in db.execute("select fecha from dia_no_laborable").fetchall()}
    d = datetime.now(ZONA).date() + timedelta(days=3)
    salida = []
    while len(salida) < 14:
        if d.weekday() < 5 and d not in feriados:
            salida.append(d)
        d += timedelta(days=1)
    return salida


def hora(fecha, hhmm: str) -> str:
    h, m = hhmm.split(":")
    return datetime(fecha.year, fecha.month, fecha.day, int(h), int(m), tzinfo=ZONA).isoformat()


def reservar(client, headers, ids, fecha, hhmm, *, servicio="Corte de cabello", barbero="Mateo", **extra):
    cuerpo = {"id_servicio": ids["servicio"][servicio], "id_empleado": ids["barbero"][barbero],
              "inicio": hora(fecha, hhmm), **extra}
    return client.post("/citas", json=cuerpo, headers=headers)


# Estilo IA (modo simulado: sin MediaPipe ni Replicate)
def foto_ia() -> dict:
    """Una «selfie» mínima: en modo simulado solo se revisa la firma del archivo, no se decodifica."""
    import base64
    return {"tipo": "image/jpeg", "datos_base64": base64.b64encode(b"\xff\xd8\xff\xe0" + b"selfie" * 20).decode()}


def esperar_ia(client, headers, url: str, segundos: float = 20.0) -> dict:
    """Consulta el estado de una generación hasta que deje de estar PENDIENTE."""
    import time
    fin = time.time() + segundos
    while True:
        r = client.get(url, headers=headers)
        assert r.status_code == 200, r.text
        if r.json()["estado"] != "PENDIENTE" or time.time() > fin:
            return r.json()
        time.sleep(0.1)


def generar_ia(client, headers, tipo="LISO", textura="1B", forma=None) -> list[dict]:
    """Los dos pasos del cliente (foto → cabello) y espera a que estén las 3 imágenes. Devuelve las recomendaciones."""
    a = client.post("/ia/analisis", headers=headers, json=foto_ia())
    assert a.status_code == 201, a.text
    cuerpo = {"id_analisis": a.json()["id_analisis"], "tipo_cabello": tipo, "textura_cabello": textura}
    if forma:
        cuerpo["forma_rostro"] = forma
    g = client.post("/ia/generar", headers=headers, json=cuerpo)
    assert g.status_code == 202, g.text
    est = esperar_ia(client, headers, f"/ia/analisis/{g.json()['id_analisis']}")
    assert est["estado"] == "COMPLETADO", est
    return est["recomendaciones"]
