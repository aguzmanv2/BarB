from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from app.config import get_settings
from app.telefonos import normalizar_telefono

from .conftest import ZONA, hora, iniciar_sesion, reservar


def test_salud(client):
    assert client.get("/salud").json() == {"ok": True}


@pytest.mark.parametrize("entrada,esperado", [
    ("0991234567", "+593991234567"),
    ("991234567", "+593991234567"),
    ("+593 99 123 4567", "+593991234567"),
    ("593991234567", "+593991234567"),
    ("0059399 1234567".replace(" ", ""), "+593991234567"),
    ("+14155550100", "+14155550100"),
])
def test_normalizar_telefono_ok(entrada, esperado):
    assert normalizar_telefono(entrada) == esperado


@pytest.mark.parametrize("entrada", ["", "abc", "12345", "0991234", "+0123456789"])
def test_normalizar_telefono_invalido(entrada):
    with pytest.raises(HTTPException) as e:
        normalizar_telefono(entrada)
    assert e.value.status_code == 422


def test_metodos_de_acceso(client, monkeypatch):
    assert client.get("/auth/metodos").json() == {"google": True, "dev": True}
    monkeypatch.setattr(get_settings(), "auth_dev", False)
    assert client.get("/auth/metodos").json() == {"google": True, "dev": False}


def test_modo_desarrollo_apagado_no_existe(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_dev", False)
    assert client.post("/auth/dev", json={"correo": "x@y.com"}).status_code == 404


def test_modo_desarrollo_valida_el_correo(client):
    assert client.post("/auth/dev", json={"correo": "sin-arroba"}).status_code == 422


def test_entrar_dos_veces_reutiliza_al_cliente(client, db):
    for _ in range(2):
        r = client.post("/auth/dev", json={"correo": "  Repetido@Ejemplo.COM ", "nombres": "Rita"})
        assert r.status_code == 200 and r.json()["rol"] == "cliente"
    assert r.json()["cliente"]["correo"] == "repetido@ejemplo.com"
    n = db.execute("select count(*) as n from cliente where correo = 'repetido@ejemplo.com'").fetchone()["n"]
    assert n == 1


def test_endpoints_exigen_sesion(client):
    for ruta in ("/catalogo", "/citas", "/me"):
        assert client.get(ruta).status_code == 401
    assert client.get("/citas", headers={"Authorization": "Bearer basura"}).status_code == 401


def test_catalogo(client, laura, db):
    r = client.get("/catalogo", headers=laura)
    assert r.status_code == 200
    c = r.json()
    # Catálogo básico del seed. La simulación con IA (la suma el barbero) no se ofrece al cliente.
    assert [s["nombre"] for s in c["servicios"]] == [
        "Corte de cabello", "Diseño de barba", "Diseño en el cabello", "Mascarilla facial", "Perfilado de cejas",
        "Barba", "Corte + barba", "Otro / personalizado"]
    combo = next(s for s in c["servicios"] if s["nombre"] == "Corte + barba")
    assert combo["incluye_cabello"] and combo["incluye_barba"]
    assert combo["duracion_minutos"] == 50 and float(combo["precio"]) == 9.0
    # Andrés (inactivo) y el jefe no aparecen como opción
    assert sorted(b["nombres"] for b in c["barberos"]) == ["Diego", "Mateo"]
    assert next(b for b in c["barberos"] if b["nombres"] == "Mateo")["iniciales"] == "MR"
    assert len(c["estilos"]) == 7
    assert c["barberia"]["paso_grilla_minutos"] == 30
    assert c["barberia"]["hoy"] == datetime.now(ZONA).date().isoformat()
    hoy = datetime.now(ZONA).date()
    if hoy <= datetime(2026, 11, 2).date():
        assert "2026-11-02" in c["dias_no_laborables"]


def test_perfil(client, laura):
    me = client.get("/me", headers=laura).json()
    assert me["telefono"] == "+593990004521" and me["correo"] == "laura@ejemplo.com"
    r = client.patch("/me", json={"nombres": "  Laura ", "apellidos": ""}, headers=laura)
    assert r.json()["nombres"] == "Laura" and r.json()["apellidos"] is None
    assert r.json()["telefono"] == "+593990004521"          # lo que no se envía no se toca


def test_perfil_celular_de_contacto(client, db):
    h = iniciar_sesion(client, "contacto@ejemplo.com")
    assert client.get("/me", headers=h).json()["telefono"] is None
    r = client.patch("/me", json={"telefono": "0991234567"}, headers=h)
    assert r.json()["telefono"] == "+593991234567"
    assert client.patch("/me", json={"telefono": "123"}, headers=h).status_code == 422
    r = client.patch("/me", json={"telefono": ""}, headers=h)          # se puede quitar
    assert r.json()["telefono"] is None


# Disponibilidad
def test_disponibilidad_grilla(client, laura, ids, fechas):
    f = fechas[0]
    base = {"id_empleado": ids["barbero"]["Mateo"], "fecha": f.isoformat()}
    r = client.get("/disponibilidad", headers=laura,
                   params={**base, "id_servicio": ids["servicio"]["Corte de cabello"]})
    assert r.status_code == 200
    h = r.json()["horarios"]
    assert len(h) == 18 and h[0]["hora"] == "09:00" and h[-1]["hora"] == "17:30"
    assert all(x["disponible"] for x in h)

    combo = client.get("/disponibilidad", headers=laura,
                       params={**base, "id_servicio": ids["servicio"]["Corte + barba"]}).json()["horarios"]
    assert len(combo) == 17 and combo[-1]["hora"] == "17:00"     # 50 min deben caber antes de las 18:00


def test_disponibilidad_marca_ocupados(client, laura, ids, fechas):
    f = fechas[1]
    assert reservar(client, laura, ids, f, "10:00").status_code == 201
    h = client.get("/disponibilidad", headers=laura, params={
        "id_empleado": ids["barbero"]["Mateo"], "fecha": f.isoformat(),
        "id_servicio": ids["servicio"]["Corte de cabello"]}).json()["horarios"]
    ocupados = [x["hora"] for x in h if not x["disponible"]]
    assert ocupados == ["10:00"]
    # Un combo de 50 min en 09:30 chocaría con la cita de 10:00 → también aparece ocupado
    hc = client.get("/disponibilidad", headers=laura, params={
        "id_empleado": ids["barbero"]["Mateo"], "fecha": f.isoformat(),
        "id_servicio": ids["servicio"]["Corte + barba"]}).json()["horarios"]
    assert [x["hora"] for x in hc if not x["disponible"]] == ["09:30", "10:00"]


def test_disponibilidad_validaciones(client, laura, ids, fechas, db):
    mateo, corte = ids["barbero"]["Mateo"], ids["servicio"]["Corte de cabello"]
    hoy = datetime.now(ZONA).date()
    ayer = (hoy - timedelta(days=1)).isoformat()
    lejos = (hoy + timedelta(days=90)).isoformat()
    for fecha in (ayer, lejos):
        r = client.get("/disponibilidad", headers=laura,
                       params={"id_empleado": mateo, "id_servicio": corte, "fecha": fecha})
        assert r.status_code == 422
    andres = db.execute("select id_empleado from empleado where nombres = 'Andrés'").fetchone()["id_empleado"]
    r = client.get("/disponibilidad", headers=laura,
                   params={"id_empleado": str(andres), "id_servicio": corte, "fecha": fechas[0].isoformat()})
    assert r.status_code == 422          # barbero inactivo
    domingo = next(hoy + timedelta(days=i) for i in range(3, 12) if (hoy + timedelta(days=i)).weekday() == 6)
    r = client.get("/disponibilidad", headers=laura,
                   params={"id_empleado": mateo, "id_servicio": corte, "fecha": domingo.isoformat()})
    assert r.json()["horarios"] == []    # domingo cerrado


def test_disponibilidad_excluir_cita_solo_si_es_tuya(client, laura, otro, ids, fechas):
    f = fechas[2]
    cita = reservar(client, laura, ids, f, "10:00").json()
    params = {"id_empleado": ids["barbero"]["Mateo"], "fecha": f.isoformat(),
              "id_servicio": ids["servicio"]["Corte de cabello"], "excluir_cita": cita["id_cita"]}
    propio = client.get("/disponibilidad", headers=laura, params=params).json()["horarios"]
    assert all(x["disponible"] for x in propio)                  # su propio horario queda libre
    ajeno = client.get("/disponibilidad", headers=otro, params=params).json()["horarios"]
    assert [x["hora"] for x in ajeno if not x["disponible"]] == ["10:00"]   # otro cliente no puede usarlo
