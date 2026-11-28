"""Versión 3.9: el jefe quita a un barbero del equipo y esa persona pasa a entrar como un cliente más."""
from .conftest import iniciar_sesion
from .test_jefe import dia_lejano, hacer_barbero, id_servicio, reservar_con


def entrar(client, correo: str) -> dict:
    r = client.post("/auth/dev", json={"correo": correo})
    assert r.status_code == 200, r.text
    return r.json()


def test_quitar_pide_confirmar_cancela_citas_y_pasa_a_cliente(client, db, jefe, laura):
    b = hacer_barbero(client, jefe, "retira1@barb.app", "Raul")
    sesion = iniciar_sesion(client, "retira1@barb.app")
    assert client.get("/personal/agenda", headers=sesion).status_code == 200
    db.execute("insert into dispositivo_empleado (id_empleado, token_push) values (%s, 'ExponentPushToken[retira1]')",
               (b["id_empleado"],))
    srv = id_servicio(client, laura)
    cita = reservar_con(client, laura, b["id_empleado"], srv, dia_lejano(8), "14:30").json()

    # sin confirmar no pasa nada
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/quitar", headers=jefe, json={})
    assert r.status_code == 409
    assert client.get(f"/citas/{cita['id_cita']}", headers=laura).json()["estado"] == "POR_ATENDER"

    r = client.post(f"/jefe/equipo/{b['id_empleado']}/quitar", headers=jefe, json={"cancelar_citas": True})
    assert r.status_code == 200 and r.json()["canceladas"] == 1
    c = client.get(f"/citas/{cita['id_cita']}", headers=laura).json()
    assert c["estado"] == "CANCELADA" and c["motivo_cancelacion"].startswith("El barbero ya no está disponible")

    # su sesión de barbero deja de valer, ya no sale en el catálogo y sus avisos push se apagan
    assert client.get("/personal/agenda", headers=sesion).status_code == 401
    assert not any(x["id_empleado"] == b["id_empleado"] for x in client.get("/catalogo", headers=laura).json()["barberos"])
    assert db.execute("select activo from dispositivo_empleado where id_empleado = %s",
                      (b["id_empleado"],)).fetchone()["activo"] is False

    # en Equipo sigue, marcado como retirado (su historial no se pierde)
    ficha = next(x for x in client.get("/jefe/equipo", headers=jefe).json() if x["id_empleado"] == b["id_empleado"])
    assert ficha["retirado"] is True and ficha["activo"] is False
    assert db.execute("select count(*) n from auditoria where tipo_accion = 'BARBERO_RETIRADO' and id_registro_afectado = %s",
                      (b["id_empleado"],)).fetchone()["n"] == 1

    # con su mismo correo ahora entra como cliente, no como personal
    s = entrar(client, "retira1@barb.app")
    assert s["rol"] == "cliente" and s["cliente"]["correo"] == "retira1@barb.app"

    # no se puede quitar dos veces ni desactivar a un retirado
    assert client.post(f"/jefe/equipo/{b['id_empleado']}/quitar", headers=jefe, json={}).status_code == 409
    assert client.post(f"/jefe/equipo/{b['id_empleado']}/desactivar", headers=jefe, json={}).status_code == 409


def test_volver_a_agregar_desde_reactivar(client, jefe):
    b = hacer_barbero(client, jefe, "retira2@barb.app", "Rosa")
    # sin citas no pide confirmación
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/quitar", headers=jefe, json={})
    assert r.status_code == 200 and r.json()["canceladas"] == 0
    assert entrar(client, "retira2@barb.app")["rol"] == "cliente"

    r = client.post(f"/jefe/equipo/{b['id_empleado']}/reactivar", headers=jefe)
    assert r.status_code == 200 and r.json()["activo"] is True and r.json()["retirado"] is False
    assert entrar(client, "retira2@barb.app")["rol"] == "barbero"


def test_agregar_con_el_correo_de_un_retirado_lo_reincorpora(client, jefe):
    b = hacer_barbero(client, jefe, "retira3@barb.app", "Rene")
    client.post(f"/jefe/equipo/{b['id_empleado']}/quitar", headers=jefe, json={})

    r = client.post("/jefe/equipo", headers=jefe,
                    json={"nombres": "René", "apellidos": "Vuelve", "correo": "RETIRA3@barb.app"})
    assert r.status_code == 201, r.text
    assert r.json()["id_empleado"] == b["id_empleado"]          # la misma ficha, con su historial
    assert r.json()["activo"] is True and r.json()["retirado"] is False and r.json()["nombres"] == "René"
    assert r.json()["dias_trabaja"] == [1, 2, 3, 4, 5]          # conserva su horario
    assert entrar(client, "retira3@barb.app")["rol"] == "barbero"

    # un barbero que sigue en el equipo sí da conflicto de correo
    assert client.post("/jefe/equipo", headers=jefe,
                       json={"nombres": "Xa", "apellidos": "Yy", "correo": "retira3@barb.app"}).status_code == 409


def test_quien_ya_era_cliente_recupera_su_cuenta(client, jefe):
    antes = entrar(client, "excliente@barb.app")
    assert antes["rol"] == "cliente"
    b = hacer_barbero(client, jefe, "excliente@barb.app", "Ema")
    assert entrar(client, "excliente@barb.app")["rol"] == "barbero"

    client.post(f"/jefe/equipo/{b['id_empleado']}/quitar", headers=jefe, json={})
    despues = entrar(client, "excliente@barb.app")
    assert despues["rol"] == "cliente"
    assert despues["cliente"]["id_cliente"] == antes["cliente"]["id_cliente"]


def test_no_se_quita_al_jefe(client, jefe, db):
    id_jefe = db.execute("select id_empleado from empleado where rol = 'JEFE' limit 1").fetchone()["id_empleado"]
    assert client.post(f"/jefe/equipo/{id_jefe}/quitar", headers=jefe, json={}).status_code == 404
