"""Avisos al cliente cuando la barbería le cancela una cita: historial, lectura, dispositivo y push."""
import pytest

from app.config import get_settings
from app.servicios import push

from .conftest import iniciar_sesion
from .test_jefe import dia_lejano, hacer_barbero, id_servicio, reservar_con
from .test_push import _correr, expo, limpio  # noqa: F401  (fixtures)

RUTA = "/notificaciones"


def _token(nombre: str) -> str:
    return f"ExponentPushToken[cliente-{nombre}]"


def _avisos(client, headers) -> dict:
    r = client.get(RUTA, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _de_la_cita(client, headers, id_cita) -> list[dict]:
    return [a for a in _avisos(client, headers)["avisos"] if a["id_cita"] == id_cita]


def _cita(client, jefe, laura, correo, nombres, k, hhmm="10:00"):
    b = hacer_barbero(client, jefe, correo, nombres)
    c = reservar_con(client, laura, b["id_empleado"], id_servicio(client, laura), dia_lejano(k), hhmm)
    assert c.status_code == 201, c.text
    return b, c.json()


# Quién entra
def test_solo_los_clientes_ven_sus_avisos(client, laura, mateo, jefe):
    assert client.get(RUTA).status_code in (401, 403)
    assert client.get(RUTA, headers=mateo).status_code == 403
    assert client.get(RUTA, headers=jefe).status_code == 403
    assert client.post(f"{RUTA}/dispositivo", headers=mateo, json={"token": _token("barbero")}).status_code == 403


# Cancelaciones
def test_el_barbero_cancela_y_el_cliente_recibe_el_aviso(client, jefe, laura, otro):
    b, c = _cita(client, jefe, laura, "avisoc1@barb.app", "Abel", 8)
    barbero = iniciar_sesion(client, "avisoc1@barb.app")
    antes = _avisos(client, laura)["no_leidos"]
    assert client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=barbero).status_code == 200

    (a,) = _de_la_cita(client, laura, c["id_cita"])
    assert a["tipo"] == "CITA_CANCELADA" and a["titulo"] == "Tu cita fue cancelada" and not a["leida"]
    assert "Abel" in a["detalle"] and "10:00" in a["detalle"] and "Corte de cabello" in a["detalle"]
    assert _avisos(client, laura)["no_leidos"] == antes + 1
    assert _de_la_cita(client, otro, c["id_cita"]) == []        # el aviso es solo de su dueño

    assert client.post(f"{RUTA}/leer", headers=laura).status_code == 204
    assert _avisos(client, laura)["no_leidos"] == 0
    assert _de_la_cita(client, laura, c["id_cita"])[0]["leida"]


def test_el_jefe_cancela_una_cita_y_el_cliente_se_entera(client, jefe, laura):
    b, c = _cita(client, jefe, laura, "avisoc2@barb.app", "Beto", 8)
    assert client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=jefe).status_code == 200
    (a,) = _de_la_cita(client, laura, c["id_cita"])
    assert a["tipo"] == "CITA_CANCELADA" and "Beto" in a["detalle"]


def test_si_el_cliente_cancela_su_cita_no_recibe_aviso(client, jefe, laura):
    b, c = _cita(client, jefe, laura, "avisoc3@barb.app", "Cano", 8)
    assert client.post(f"/citas/{c['id_cita']}/cancelar", headers=laura, json={}).status_code == 200
    assert _de_la_cita(client, laura, c["id_cita"]) == []


def test_cerrar_el_dia_avisa_que_la_barberia_no_atiende(client, jefe, laura):
    b, c = _cita(client, jefe, laura, "avisoc4@barb.app", "Dante", 9)
    f = dia_lejano(9)
    r = client.post("/jefe/dias-cerrados", headers=jefe,
                    json={"fecha": f.isoformat(), "motivo": "Mantenimiento", "cancelar_afectadas": True})
    assert r.status_code == 201, r.text
    (a,) = _de_la_cita(client, laura, c["id_cita"])
    assert a["tipo"] == "BARBERIA_CERRADA" and a["titulo"] == "La barbería no atenderá ese día"
    assert a["detalle"].endswith("Elige otro día.")
    client.delete(f"/jefe/dias-cerrados/{f.isoformat()}", headers=jefe)


def test_el_dia_libre_del_barbero_avisa_que_no_estara(client, jefe, laura):
    b, c = _cita(client, jefe, laura, "avisoc5@barb.app", "Edu", 8)
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/dias-libres", headers=jefe,
                    json={"fecha": dia_lejano(8).isoformat(), "motivo": "Trámite", "cancelar_afectadas": True})
    assert r.status_code == 201, r.text
    (a,) = _de_la_cita(client, laura, c["id_cita"])
    assert a["tipo"] == "BARBERO_AUSENTE" and a["titulo"] == "Tu barbero no estará ese día"
    assert "Edu" in a["detalle"]


def test_sin_cancelar_nada_no_hay_aviso(client, jefe, laura):
    b, c = _cita(client, jefe, laura, "avisoc6@barb.app", "Fito", 8)
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/dias-libres", headers=jefe,
                    json={"fecha": dia_lejano(8).isoformat()})
    assert r.status_code == 409                                  # pide confirmar y no cancela nada
    assert _de_la_cita(client, laura, c["id_cita"]) == []


# Dispositivo
def test_el_cliente_registra_su_telefono_y_lo_quita(client, db, laura, limpio):  # noqa: F811
    t = _token("registro")
    assert client.post(f"{RUTA}/dispositivo", headers=laura, json={"token": t}).status_code == 204
    assert client.post(f"{RUTA}/dispositivo", headers=laura, json={"token": t}).status_code == 204
    assert db.execute("select count(*) as n from dispositivo_cliente where token_push = %s", (t,)).fetchone()["n"] == 1
    assert client.post(f"{RUTA}/dispositivo/quitar", headers=laura, json={"token": t}).status_code == 204
    assert not db.execute("select activo from dispositivo_cliente where token_push = %s", (t,)).fetchone()["activo"]


def test_el_telefono_pasa_al_cliente_que_entra_despues(client, db, laura, otro, limpio):  # noqa: F811
    t = _token("compartido")
    client.post(f"{RUTA}/dispositivo", headers=laura, json={"token": t})
    client.post(f"{RUTA}/dispositivo", headers=otro, json={"token": t})
    dueno = db.execute("select c.correo from dispositivo_cliente d join cliente c using (id_cliente) "
                       "where d.token_push = %s", (t,)).fetchone()["correo"]
    assert dueno != "laura@ejemplo.com"
    client.post(f"{RUTA}/dispositivo/quitar", headers=laura, json={"token": t})     # ya no era suyo
    assert db.execute("select activo from dispositivo_cliente where token_push = %s", (t,)).fetchone()["activo"]


@pytest.mark.parametrize("malo", ["no-es-un-token", "ExponentPushToken[]", "ExponentPushToken[con espacio]", "x" * 300])
def test_el_token_del_cliente_debe_ser_de_expo(client, laura, malo):
    assert client.post(f"{RUTA}/dispositivo", headers=laura, json={"token": malo}).status_code == 422


# Push
def test_el_push_le_llega_al_cliente_con_el_detalle(client, db, jefe, laura, expo, limpio, monkeypatch):  # noqa: F811
    t = _token("push")
    client.post(f"{RUTA}/dispositivo", headers=laura, json={"token": t})
    monkeypatch.setattr(get_settings(), "expo_access_token", "token-de-prueba")
    b, c = _cita(client, jefe, laura, "avisoc7@barb.app", "Gino", 8, "11:00")
    assert client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=jefe).status_code == 200

    assert _correr(monkeypatch, push.enviar_pendientes) == 1
    (m,) = expo.enviadas()
    assert m["to"] == t and m["title"] == "Tu cita fue cancelada" and "Gino" in m["body"]
    assert m["data"] == {"id_cita": c["id_cita"], "tipo": "CITA_CANCELADA"}
    estado = db.execute("select push_estado from notificacion_cliente where id_cita = %s", (c["id_cita"],)).fetchone()
    assert estado["push_estado"] == "ENVIADO"
    assert db.execute("select count(*) as n from push_ticket_cliente").fetchone()["n"] == 1
    assert _correr(monkeypatch, push.enviar_pendientes) == 0     # no se repite


def test_sin_telefono_registrado_no_se_manda_push(client, db, jefe, laura, expo, limpio, monkeypatch):  # noqa: F811
    b, c = _cita(client, jefe, laura, "avisoc8@barb.app", "Hugo", 8)
    client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=jefe)
    assert _de_la_cita(client, laura, c["id_cita"])             # queda en la pantalla de avisos aunque no haya push
    assert _correr(monkeypatch, push.enviar_pendientes) == 0
    assert expo.peticiones == []
    estado = db.execute("select push_estado from notificacion_cliente where id_cita = %s", (c["id_cita"],)).fetchone()
    assert estado["push_estado"] == "OMITIDO"
