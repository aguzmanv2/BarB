"""Servicio personalizado y datos de contacto de la cita."""
from .conftest import hora, iniciar_sesion, reservar


def test_catalogo_marca_el_personalizado(client, laura):
    servicios = client.get("/catalogo", headers=laura).json()["servicios"]
    assert [s["personalizado"] for s in servicios][-1] is True        # va al final
    assert not any(s["personalizado"] for s in servicios[:-1])
    otro = servicios[-1]
    assert otro["duracion_minutos"] == 60 and float(otro["precio"]) == 0


def test_personalizado_exige_descripcion(client, laura, ids, fechas):
    assert reservar(client, laura, ids, fechas[0], "10:00", servicio="Otro / personalizado", barbero="Diego").status_code == 422
    r = reservar(client, laura, ids, fechas[0], "10:00", servicio="Otro / personalizado", barbero="Diego", nota="    ")
    assert r.status_code == 422 and "qué quieres" in r.json()["detail"]


def test_reservar_personalizado(client, laura, ids, fechas, db):
    r = reservar(client, laura, ids, fechas[0], "10:00", servicio="Otro / personalizado",
                 barbero="Diego", nota="Corte para boda, barba larga")
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["personalizado"] is True and c["precio_por_confirmar"] is True
    assert float(c["precio"]) == 0 and c["duracion_minutos"] == 60
    assert c["hora_inicio"] == "10:00" and c["hora_fin"] == "11:00"
    assert c["nota"] == "Corte para boda, barba larga"
    aviso = db.execute("select tipo::text as tipo from notificacion where id_cita = %s", (c["id_cita"],)).fetchone()
    assert aviso["tipo"] == "NUEVA_CITA"
    normal = reservar(client, laura, ids, fechas[0], "14:00", barbero="Diego").json()
    assert normal["personalizado"] is False and normal["precio_por_confirmar"] is False


def test_personalizado_ocupa_60_minutos(client, laura, ids, fechas):
    reservar(client, laura, ids, fechas[1], "10:00", servicio="Otro / personalizado", barbero="Diego", nota="algo especial",
             alias_cliente="Prueba 60")
    d = client.get("/disponibilidad", headers=laura, params={
        "id_empleado": ids["barbero"]["Diego"], "id_servicio": ids["servicio"]["Corte de cabello"],
        "fecha": fechas[1].isoformat()}).json()
    libre = {h["hora"]: h["disponible"] for h in d["horarios"]}
    assert libre["10:00"] is False and libre["10:30"] is False and libre["11:00"] is True
    assert reservar(client, laura, ids, fechas[1], "10:30", barbero="Diego", alias_cliente="Prueba 61").status_code == 409


def test_reprogramar_personalizado_conserva_el_precio(client, laura, ids, fechas, db):
    c = reservar(client, laura, ids, fechas[2], "10:00", servicio="Otro / personalizado", barbero="Diego", nota="Diseño con navaja",
                 alias_cliente="Prueba 62").json()
    r = client.post(f"/citas/{c['id_cita']}/reprogramar", json={"inicio": hora(fechas[2], "12:00")}, headers=laura)
    assert r.status_code == 200, r.text
    assert r.json()["precio_por_confirmar"] is True and float(r.json()["precio"]) == 0
    # El barbero confirma el precio al atender (versión 2): reprogramar no lo borra.
    db.execute("update cita set precio_final = 8, precio_por_confirmar = false where id_cita = %s", (c["id_cita"],))
    r = client.post(f"/citas/{c['id_cita']}/reprogramar", json={"inicio": hora(fechas[2], "15:00")}, headers=laura)
    assert r.status_code == 200
    assert float(r.json()["precio"]) == 8 and r.json()["precio_por_confirmar"] is False


# Contacto de la cita
def test_cita_guarda_correo_y_celular_de_contacto(client, laura, ids, fechas, db):
    r = reservar(client, laura, ids, fechas[3], "17:00")
    fila = db.execute("select telefono_contacto, correo_contacto from cita where id_cita = %s",
                      (r.json()["id_cita"],)).fetchone()
    assert fila["telefono_contacto"] == "+593990004521" and fila["correo_contacto"] == "laura@ejemplo.com"


def test_cliente_solo_con_correo_reserva(client, ids, fechas, db):
    h = iniciar_sesion(client, "reserva.correo@example.com")
    r = reservar(client, h, ids, fechas[3], "16:00")
    assert r.status_code == 201, r.text
    fila = db.execute("select telefono_contacto, correo_contacto from cita where id_cita = %s",
                      (r.json()["id_cita"],)).fetchone()
    assert fila["telefono_contacto"] is None and fila["correo_contacto"] == "reserva.correo@example.com"
    assert len(client.get("/citas", headers=h).json()) == 1
    assert client.post(f"/citas/{r.json()['id_cita']}/cancelar", json={}, headers=h).status_code == 200


def test_celular_de_contacto_del_perfil_se_usa_en_la_cita(client, ids, fechas, db):
    h = iniciar_sesion(client, "con.celular@example.com")
    client.patch("/me", json={"telefono": "0987654321"}, headers=h)
    r = reservar(client, h, ids, fechas[3], "16:30")
    fila = db.execute("select telefono_contacto from cita where id_cita = %s", (r.json()["id_cita"],)).fetchone()
    assert fila["telefono_contacto"] == "+593987654321"
