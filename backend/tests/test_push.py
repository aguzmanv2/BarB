"""Push al barbero: registro del dispositivo, cola de avisos y envío a Expo (con un Expo falso, sin internet)."""
import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.config import get_settings
from app.servicios import push

from .conftest import reservar


@pytest.fixture
def limpio(db):
    """Cada prueba parte sin avisos pendientes, sin tickets y sin dispositivos activos de las demás."""
    db.execute("update notificacion set push_estado = 'OMITIDO' where push_estado = 'PENDIENTE'")
    db.execute("delete from push_ticket")
    db.execute("update dispositivo_empleado set activo = false")
    db.execute("update notificacion_cliente set push_estado = 'OMITIDO' where push_estado = 'PENDIENTE'")
    db.execute("delete from push_ticket_cliente")
    db.execute("update dispositivo_cliente set activo = false")


class ExpoFalso:
    def __init__(self):
        self.peticiones: list[tuple[str, object, httpx.Headers]] = []
        self.responder = None

    def enviadas(self) -> list[dict]:
        return [m for url, cuerpo, _ in self.peticiones if url.endswith("/send") for m in cuerpo]


@pytest.fixture
def expo(monkeypatch):
    falso = ExpoFalso()

    def atender(req: httpx.Request) -> httpx.Response:
        cuerpo = json.loads(req.content)
        falso.peticiones.append((str(req.url), cuerpo, req.headers))
        if falso.responder:
            return falso.responder(req, cuerpo)
        if req.url.path.endswith("/send"):
            return httpx.Response(200, json={"data": [{"status": "ok", "id": f"t-{uuid4()}"} for _ in cuerpo]})
        return httpx.Response(200, json={"data": {}})

    monkeypatch.setattr(push, "transporte", httpx.MockTransport(atender))
    return falso


def _correr(monkeypatch, funcion):
    """Corre una función async del servidor (la misma que hace sola el worker) con su propio pool."""
    from app import db as app_db

    async def corrida():
        pool = AsyncConnectionPool(os.environ["DATABASE_URL"], min_size=1, open=False,
                                   kwargs={"row_factory": dict_row, "prepare_threshold": None})
        await pool.open(wait=True)
        monkeypatch.setattr(app_db, "_pool", pool)
        try:
            return await funcion()
        finally:
            await pool.close()
    return asyncio.run(corrida())


def _token(nombre: str) -> str:
    return f"ExponentPushToken[prueba-{nombre}]"


def _registrar(client, headers, token: str):
    return client.post("/personal/dispositivo", headers=headers, json={"token": token})


def _empleado(db, correo: str):
    return db.execute("select id_empleado from empleado where correo = %s", (correo,)).fetchone()["id_empleado"]


def _aviso(db, correo: str = "mateo@barb.app", **cambios) -> str:
    """Un aviso suelto del barbero, listo para mandar."""
    fila = db.execute(
        "insert into notificacion (id_empleado, tipo, titulo, detalle) values (%s, 'NUEVA_CITA', 'Nueva cita', 'Ana · Corte · 10:00') "
        "returning id_notificacion", (_empleado(db, correo),)).fetchone()
    for campo, valor in cambios.items():
        db.execute(f"update notificacion set {campo} = %s where id_notificacion = %s", (valor, fila["id_notificacion"]))
    return fila["id_notificacion"]


def _estado(db, id_notificacion) -> dict:
    return db.execute("select push_estado, push_intentos, push_enviado_en, push_proximo > now() as espera "
                      "from notificacion where id_notificacion = %s", (id_notificacion,)).fetchone()


def _activo(db, token: str) -> bool:
    return db.execute("select activo from dispositivo_empleado where token_push = %s", (token,)).fetchone()["activo"]


# Registro del dispositivo
def test_el_barbero_registra_su_telefono_y_lo_quita(client, db, mateo, limpio):
    t = _token("registro")
    assert _registrar(client, mateo, t).status_code == 204
    assert _registrar(client, mateo, t).status_code == 204      # repetir (cada vez que abre la app) no duplica
    assert db.execute("select count(*) as n from dispositivo_empleado where token_push = %s", (t,)).fetchone()["n"] == 1
    assert _activo(db, t)
    assert client.post("/personal/dispositivo/quitar", headers=mateo, json={"token": t}).status_code == 204
    assert not _activo(db, t)
    assert _registrar(client, mateo, t).status_code == 204      # volver a entrar lo reactiva
    assert _activo(db, t)


def test_el_telefono_pasa_al_barbero_que_entra_despues(client, db, mateo, diego, limpio):
    t = _token("compartido")
    assert _registrar(client, mateo, t).status_code == 204
    assert _registrar(client, diego, t).status_code == 204
    dueno = db.execute("select id_empleado from dispositivo_empleado where token_push = %s", (t,)).fetchone()["id_empleado"]
    assert dueno == _empleado(db, "diego@barb.app")
    client.post("/personal/dispositivo/quitar", headers=mateo, json={"token": t})   # el anterior ya no es su dueño
    assert _activo(db, t)


def test_solo_los_barberos_registran_y_el_token_debe_ser_de_expo(client, mateo, jefe, laura):
    assert _registrar(client, jefe, _token("jefe")).status_code == 403
    assert _registrar(client, laura, _token("cliente")).status_code in (401, 403)
    assert client.post("/personal/dispositivo", json={"token": _token("anonimo")}).status_code in (401, 403)
    for malo in ("no-es-un-token", "ExponentPushToken[]", "ExponentPushToken[con espacio]", "x" * 300):
        assert _registrar(client, mateo, malo).status_code == 422


# Envío
def test_la_cita_nueva_le_llega_al_barbero_con_detalle(client, db, laura, mateo, ids, fechas, expo, limpio, monkeypatch):
    t = _token("cita")
    _registrar(client, mateo, t)
    monkeypatch.setattr(get_settings(), "expo_access_token", "token-de-prueba")
    r = reservar(client, laura, ids, fechas[10], "11:00")
    assert r.is_success, r.text
    id_cita = r.json()["id_cita"]
    n = db.execute("select id_notificacion, push_estado from notificacion where id_cita = %s", (id_cita,)).fetchone()
    assert n["push_estado"] == "PENDIENTE"

    assert _correr(monkeypatch, push.enviar_pendientes) == 1
    (m,) = expo.enviadas()
    assert m["to"] == t and m["title"] == "Nueva cita" and m["body"]
    assert m["priority"] == "high" and m["channelId"] == "citas" and m["data"] == {"id_cita": id_cita, "tipo": "NUEVA_CITA"}
    assert expo.peticiones[0][2]["authorization"] == "Bearer token-de-prueba"
    assert _estado(db, n["id_notificacion"])["push_estado"] == "ENVIADO"
    assert db.execute("select count(*) as n from push_ticket").fetchone()["n"] == 1

    assert _correr(monkeypatch, push.enviar_pendientes) == 0    # no se repite
    assert len(expo.enviadas()) == 1


def test_el_aviso_va_a_todos_los_telefonos_activos_del_barbero(client, db, mateo, expo, limpio, monkeypatch):
    a, b = _token("uno"), _token("dos")
    _registrar(client, mateo, a)
    _registrar(client, mateo, b)
    _aviso(db)
    assert _correr(monkeypatch, push.enviar_pendientes) == 1
    assert {m["to"] for m in expo.enviadas()} == {a, b}


def test_no_se_manda_si_no_hay_telefono_si_ya_se_leyo_o_si_es_viejo(client, db, mateo, expo, limpio, monkeypatch):
    sin_telefono = _aviso(db, "diego@barb.app")
    _registrar(client, mateo, _token("filtros"))
    ahora = datetime.now(timezone.utc)
    leido = _aviso(db, leida_en=ahora)
    viejo = _aviso(db, fecha_creacion=ahora - timedelta(hours=3))
    assert _correr(monkeypatch, push.enviar_pendientes) == 0
    assert expo.peticiones == []
    for i in (sin_telefono, leido, viejo):
        assert _estado(db, i)["push_estado"] == "OMITIDO"


def test_un_telefono_dado_de_baja_deja_de_recibir(client, db, mateo, expo, limpio, monkeypatch):
    t = _token("baja")
    _registrar(client, mateo, t)
    _aviso(db)
    expo.responder = lambda req, cuerpo: httpx.Response(200, json={"data": [
        {"status": "error", "message": "no registrado", "details": {"error": "DeviceNotRegistered"}} for _ in cuerpo]})
    _correr(monkeypatch, push.enviar_pendientes)
    assert not _activo(db, t)


def test_si_expo_falla_se_reintenta_con_espera_y_al_final_se_da_por_fallido(client, db, mateo, expo, limpio, monkeypatch):
    _registrar(client, mateo, _token("falla"))
    i = _aviso(db)
    expo.responder = lambda req, cuerpo: httpx.Response(503)
    assert _correr(monkeypatch, push.enviar_pendientes) == 0
    e = _estado(db, i)
    assert (e["push_estado"], e["push_intentos"], e["espera"]) == ("PENDIENTE", 1, True)

    assert _correr(monkeypatch, push.enviar_pendientes) == 0    # aún en espera: ni lo intenta
    assert len(expo.peticiones) == 1

    db.execute("update notificacion set push_intentos = %s, push_proximo = now() where id_notificacion = %s",
               (push.MAX_INTENTOS - 1, i))
    _correr(monkeypatch, push.enviar_pendientes)
    assert _estado(db, i)["push_estado"] == "FALLIDO"


def test_si_expo_se_recupera_el_aviso_sale(client, db, mateo, expo, limpio, monkeypatch):
    _registrar(client, mateo, _token("recupera"))
    i = _aviso(db)
    expo.responder = lambda req, cuerpo: httpx.Response(500)
    _correr(monkeypatch, push.enviar_pendientes)
    expo.responder = None
    db.execute("update notificacion set push_proximo = now() where id_notificacion = %s", (i,))
    assert _correr(monkeypatch, push.enviar_pendientes) == 1
    assert _estado(db, i)["push_estado"] == "ENVIADO"


# Recibos
def test_el_recibo_con_error_da_de_baja_el_telefono(client, db, mateo, expo, limpio, monkeypatch):
    t = _token("recibo")
    _registrar(client, mateo, t)
    id_disp = db.execute("select id_dispositivo from dispositivo_empleado where token_push = %s", (t,)).fetchone()["id_dispositivo"]
    for ticket, minutos in (("viejo-error", 20), ("viejo-sin-recibo", 20), ("reciente", 1)):
        db.execute("insert into push_ticket (id_ticket, id_dispositivo, fecha_envio) values (%s, %s, now() - make_interval(mins => %s))",
                   (ticket, id_disp, minutos))
    expo.responder = lambda req, cuerpo: httpx.Response(200, json={"data": {
        "viejo-error": {"status": "error", "message": "x", "details": {"error": "DeviceNotRegistered"}}}})

    assert _correr(monkeypatch, push.revisar_recibos) == 1
    assert expo.peticiones[0][1] == {"ids": ["viejo-error", "viejo-sin-recibo"]}       # el reciente aún no se pregunta
    assert not _activo(db, t)
    quedan = {f["id_ticket"] for f in db.execute("select id_ticket from push_ticket").fetchall()}
    assert quedan == {"viejo-sin-recibo", "reciente"}                                  # el que no tenía recibo se vuelve a preguntar


def test_los_tickets_de_mas_de_un_dia_se_borran(client, db, mateo, expo, limpio, monkeypatch):
    t = _token("caducado")
    _registrar(client, mateo, t)
    id_disp = db.execute("select id_dispositivo from dispositivo_empleado where token_push = %s", (t,)).fetchone()["id_dispositivo"]
    db.execute("insert into push_ticket (id_ticket, id_dispositivo, fecha_envio) values ('muy-viejo', %s, now() - interval '25 hours')", (id_disp,))
    _correr(monkeypatch, push.revisar_recibos)
    assert db.execute("select count(*) as n from push_ticket").fetchone()["n"] == 0
    assert expo.peticiones == []
