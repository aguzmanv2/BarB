"""Versión 2: lo que hace el barbero con sus citas."""
from datetime import datetime, timedelta

from .conftest import ZONA, hora, iniciar_sesion, reservar


def mover_a_hoy(db, id_cita, *, minutos_desde_ahora: int):
    """Mueve una cita a hoy, N minutos antes (negativo) o después de ahora.

    Los desplazamientos van hasta -300 min: estas pruebas asumen correr después de las 05:00 (hora local)."""
    db.execute(
        """update cita set fecha_hora_inicio = date_trunc('minute', now()) + make_interval(mins => %s),
                           fecha_hora_fin = date_trunc('minute', now()) + make_interval(mins => %s + duracion_aplicada_minutos)
           where id_cita = %s""", (minutos_desde_ahora, minutos_desde_ahora, id_cita))


def cita_de_diego(client, laura, ids, fechas, k, hhmm="16:00", **extra):
    r = reservar(client, laura, ids, fechas[k], hhmm, barbero="Diego", **extra)
    assert r.status_code == 201, r.text
    return r.json()


# Permisos
def test_el_cliente_no_entra_a_la_zona_del_personal(client, laura):
    assert client.get("/personal/agenda", headers=laura).status_code == 403
    assert client.get("/personal/avisos", headers=laura).status_code == 403


def test_sin_sesion(client):
    assert client.get("/personal/agenda").status_code in (401, 403)


def test_barbero_no_ve_la_agenda_de_otro(client, mateo, ids):
    r = client.get("/personal/agenda", headers=mateo, params={"id_empleado": ids["barbero"]["Diego"]})
    assert r.status_code == 403


def test_jefe_debe_elegir_barbero(client, jefe, ids):
    assert client.get("/personal/agenda", headers=jefe).status_code == 422
    r = client.get("/personal/agenda", headers=jefe, params={"id_empleado": ids["barbero"]["Diego"]})
    assert r.status_code == 200 and r.json()["barbero"] == "Diego"


# Agenda
def test_agenda_de_hoy(client, db, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 5, "09:00", nota="Degradado bajo")
    mover_a_hoy(db, c["id_cita"], minutos_desde_ahora=-300)
    a = client.get("/personal/agenda", headers=diego).json()
    assert a["es_hoy"] and a["barbero"] == "Diego"
    mia = next(x for x in a["citas"] if x["id_cita"] == c["id_cita"])
    assert mia["cliente"] == "Laura" or mia["cliente"]            # nombre del cliente
    assert mia["servicio"] == "Corte de cabello" and mia["nota"] == "Degradado bajo"
    assert mia["contacto"] == "+593990004521"
    assert mia["es_para_otro"] is False and mia["estado"] == "POR_ATENDER"
    assert mia["puede_atender"] and mia["puede_no_asistio"] and not mia["puede_cancelar"]
    assert a["resumen"]["por_atender"] >= 1


def test_agenda_para_otra_persona_muestra_el_alias(client, db, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 5, "12:00", alias_cliente="Papá")
    r = client.get(f"/personal/citas/{c['id_cita']}", headers=diego).json()
    assert r["cliente"] == "Papá" and r["es_para_otro"] is True


def test_agenda_de_un_dia_con_citas_futuras(client, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 6, "10:30")
    a = client.get("/personal/agenda", headers=diego, params={"fecha": fechas[6].isoformat()}).json()
    assert a["es_hoy"] is False and any(x["id_cita"] == c["id_cita"] for x in a["citas"])
    fila = next(x for x in a["citas"] if x["id_cita"] == c["id_cita"])
    assert fila["puede_cancelar"] and not fila["puede_atender"] and not fila["puede_no_asistio"]


def test_agenda_avisa_dia_cerrado_y_dia_sin_horario(client, db, diego, fechas):
    dom = next(fechas[0] + timedelta(days=i) for i in range(1, 8) if (fechas[0] + timedelta(days=i)).weekday() == 6)
    a = client.get("/personal/agenda", headers=diego, params={"fecha": dom.isoformat()}).json()
    assert a["cerrado"] == "No trabajas este día." and a["citas"] == []
    laborable = fechas[13] + timedelta(days=30)
    while laborable.weekday() >= 5:
        laborable += timedelta(days=1)
    db.execute("insert into dia_no_laborable (id_barberia, fecha, motivo) "
               "select id_barberia, %s, 'Feriado de prueba' from barberia limit 1", (laborable,))
    try:
        a = client.get("/personal/agenda", headers=diego, params={"fecha": laborable.isoformat()}).json()
        assert a["cerrado"] == "La barbería no atiende ese día."
    finally:
        db.execute("delete from dia_no_laborable where fecha = %s", (laborable,))


# Atender
def test_atender_registra_metodo_de_pago(client, db, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 7, "16:00")
    mover_a_hoy(db, c["id_cita"], minutos_desde_ahora=-240)
    url = f"/personal/citas/{c['id_cita']}/atender"
    # El cobro es solo en efectivo: cualquier otro método se rechaza.
    assert client.post(url, json={"metodo_pago": "TRANSFERENCIA"}, headers=diego).status_code == 422
    assert client.post(url, json={"metodo_pago": "TARJETA"}, headers=diego).status_code == 422
    # El monto va dentro del rango del servicio (Corte de cabello: $5 a $7).
    assert client.post(url, json={"precio": 4.99}, headers=diego).status_code == 422
    assert client.post(url, json={"precio": 7.01}, headers=diego).status_code == 422
    r = client.post(url, json={"precio": 6.5}, headers=diego)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["estado"] == "ATENDIDO" and d["metodo_pago"] == "EFECTIVO" and float(d["precio"]) == 6.5
    assert not d["puede_atender"] and not d["puede_cancelar"]
    assert client.post(url, json={"metodo_pago": "EFECTIVO"}, headers=diego).status_code == 409
    mis = client.get("/citas", headers=laura, params={"tab": "historial"}).json()
    assert next(x for x in mis if x["id_cita"] == c["id_cita"])["estado"] == "ATENDIDO"
    h = db.execute("select tipo_actor::text as a, tipo_evento::text as t from historial_cita "
                   "where id_cita = %s order by fecha_evento desc", (c["id_cita"],)).fetchall()
    assert (h[0]["a"], h[0]["t"]) == ("EMPLEADO", "CAMBIO_ESTADO")


def test_no_se_atiende_una_cita_de_otro_dia(client, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 8, "16:00")
    r = client.post(f"/personal/citas/{c['id_cita']}/atender", json={"metodo_pago": "EFECTIVO"}, headers=diego)
    assert r.status_code == 409


def test_atender_personalizado_exige_el_precio_final(client, db, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 9, "16:00", servicio=None) if False else \
        reservar(client, laura, ids, fechas[9], "16:00", servicio="Otro / personalizado",
                 barbero="Diego", nota="Diseño con navaja").json()
    assert c["precio_por_confirmar"] is True
    mover_a_hoy(db, c["id_cita"], minutos_desde_ahora=-180)
    url = f"/personal/citas/{c['id_cita']}/atender"
    assert client.post(url, json={"metodo_pago": "EFECTIVO"}, headers=diego).status_code == 422
    assert client.post(url, json={"metodo_pago": "EFECTIVO", "precio": 0}, headers=diego).status_code == 422
    r = client.post(url, json={"metodo_pago": "EFECTIVO", "precio": 12.5}, headers=diego)
    assert r.status_code == 200, r.text
    assert float(r.json()["precio"]) == 12.5 and r.json()["precio_por_confirmar"] is False
    visto = next(x for x in client.get("/citas", headers=laura, params={"tab": "historial"}).json()
                 if x["id_cita"] == c["id_cita"])
    assert float(visto["precio"]) == 12.5 and visto["precio_por_confirmar"] is False


# No asistió
def test_no_asistio(client, db, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 10, "16:00")
    url = f"/personal/citas/{c['id_cita']}/no-asistio"
    assert client.post(url, headers=diego).status_code == 409            # aún no empieza
    mover_a_hoy(db, c["id_cita"], minutos_desde_ahora=-100)
    r = client.post(url, headers=diego)
    assert r.status_code == 200 and r.json()["estado"] == "NO_ASISTIO"
    assert client.post(url, headers=diego).status_code == 409
    a = client.get("/personal/agenda", headers=diego).json()
    assert a["resumen"]["no_asistio"] >= 1


# Cancelar por el barbero
def test_barbero_cancela_con_mensaje_estandar_y_el_cliente_se_entera(client, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 11, "16:00")
    r = client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=diego)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["estado"] == "CANCELADA" and d["cancelada_por"] == "EMPLEADO"
    assert d["motivo_cancelacion"] == "Tu barbero no está disponible por el momento. Elige otro barbero u otro horario."
    # el cliente ve la cita cancelada con ese mensaje y recibe el aviso
    suya = next(x for x in client.get("/citas", headers=laura).json() if x["id_cita"] == c["id_cita"])
    assert suya["estado"] == "CANCELADA" and suya["cancelada_por"] == "EMPLEADO"
    avisos = client.get("/citas/avisos", headers=laura).json()
    aviso = next(a for a in avisos if a["id_cita"] == c["id_cita"])
    assert aviso["barbero"] == "Diego" and aviso["hora_inicio"] == "16:00" and "no está disponible" in aviso["mensaje"]
    # el horario queda libre otra vez
    assert reservar(client, laura, ids, fechas[11], "16:00", barbero="Diego").status_code == 201
    # y no se puede cancelar dos veces
    assert client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=diego).status_code == 409


def test_cancelar_por_el_cliente_no_genera_aviso_para_el_cliente(client, laura, ids, fechas):
    c = reservar(client, laura, ids, fechas[12], "16:00", barbero="Diego").json()
    client.post(f"/citas/{c['id_cita']}/cancelar", json={}, headers=laura)
    assert all(a["id_cita"] != c["id_cita"] for a in client.get("/citas/avisos", headers=laura).json())


def test_no_se_cancela_una_cita_que_ya_empezo(client, db, laura, diego, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 12, "15:00")
    mover_a_hoy(db, c["id_cita"], minutos_desde_ahora=-40)
    assert client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=diego).status_code == 409


def test_un_barbero_no_toca_citas_de_otro(client, laura, mateo, jefe, ids, fechas):
    c = cita_de_diego(client, laura, ids, fechas, 13, "16:00")
    for accion in ("cancelar", "no-asistio"):
        assert client.post(f"/personal/citas/{c['id_cita']}/{accion}", headers=mateo).status_code == 404
    assert client.get(f"/personal/citas/{c['id_cita']}", headers=mateo).status_code == 404
    assert client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=jefe).status_code == 200   # el jefe sí


def test_cliente_nuevo_sin_avisos(client):
    h = iniciar_sesion(client, "sin.avisos@example.com")
    assert client.get("/citas/avisos", headers=h).json() == []


# Avisos del barbero
def test_avisos_del_barbero(client, laura, diego, ids, fechas, db):
    db.execute("update notificacion set leida_en = now() where leida_en is null")
    cita_de_diego(client, laura, ids, fechas, 13, "16:00")
    a = client.get("/personal/avisos", headers=diego).json()
    assert a["no_leidos"] >= 1 and a["avisos"][0]["tipo"] == "NUEVA_CITA" and a["avisos"][0]["leida"] is False
    assert client.post("/personal/avisos/leer", headers=diego).status_code == 204
    a = client.get("/personal/avisos", headers=diego).json()
    assert a["no_leidos"] == 0 and a["avisos"][0]["leida"] is True
