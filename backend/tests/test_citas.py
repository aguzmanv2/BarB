from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal

from .conftest import ZONA, hora, reservar


def _eventos(db, id_cita):
    return db.execute("select tipo_evento::text as t, valores_anteriores as a, valores_nuevos as n, motivo "
                      "from historial_cita where id_cita = %s order by fecha_evento, id_historial",
                      (id_cita,)).fetchall()


def _avisos(db, id_cita):
    return db.execute("select e.nombres as para_quien, n.tipo::text as tipo, n.titulo, n.detalle "
                      "from notificacion n join empleado e using (id_empleado) where id_cita = %s "
                      "order by n.fecha_creacion, n.id_notificacion", (id_cita,)).fetchall()


# Crear
def test_crear_cita(client, laura, ids, fechas, db):
    r = reservar(client, laura, ids, fechas[3], "10:00", alias_cliente="Sofía", nota="más corto a los lados")
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["estado"] == "POR_ATENDER" and c["para"] == "Sofía" and c["nota"] == "más corto a los lados"
    assert (c["hora_inicio"], c["hora_fin"], c["duracion_minutos"]) == ("10:00", "10:30", 30)
    assert Decimal(c["precio"]) == Decimal("6.00") and c["puede_modificar"] is True
    assert c["barbero"] == "Mateo" and c["servicio"] == "Corte de cabello"

    ev = _eventos(db, c["id_cita"])
    assert [e["t"] for e in ev] == ["CREACION"]
    assert db.execute("select count(*) as n from auditoria where id_registro_afectado = %s and tipo_accion = 'CITA_CREADA'",
                      (c["id_cita"],)).fetchone()["n"] == 1
    av = _avisos(db, c["id_cita"])
    assert [(a["para_quien"], a["titulo"]) for a in av] == [("Mateo", "Nueva cita")]
    assert av[0]["detalle"].startswith("Sofía · Corte de cabello · ")


def test_precio_y_duracion_vienen_del_servicio(client, laura, ids, fechas):
    c = reservar(client, laura, ids, fechas[3], "11:00", servicio="Corte + barba").json()
    assert (c["hora_fin"], c["duracion_minutos"], Decimal(c["precio"])) == ("11:50", 50, Decimal("9.00"))


def test_para_ti_cuando_no_hay_alias(client, laura, ids, fechas):
    assert reservar(client, laura, ids, fechas[3], "14:00").json()["para"] is None


def test_cita_con_tipo_de_corte(client, laura, ids, fechas):
    c = reservar(client, laura, ids, fechas[3], "15:00",
                 id_estilo=ids["estilo"]["Degradado medio"]).json()
    assert c["estilo"] == "Degradado medio"


def test_doble_reserva_rechazada(client, laura, otro, ids, fechas):
    f = fechas[4]
    assert reservar(client, laura, ids, f, "10:00").status_code == 201
    assert reservar(client, otro, ids, f, "10:00").status_code == 409                       # mismo horario
    assert reservar(client, otro, ids, f, "09:30", servicio="Corte + barba").status_code == 409  # se cruza
    assert reservar(client, otro, ids, f, "10:15").status_code == 409                       # fuera de la grilla
    assert reservar(client, otro, ids, f, "10:30").status_code == 201                       # contigua: sí
    assert reservar(client, otro, ids, f, "10:00", barbero="Diego").status_code == 201      # otro barbero: sí


def test_concurrencia_solo_una_reserva_gana(client, laura, otro, ids, fechas, db):
    f = fechas[5]
    sesiones = [laura, otro] * 4
    with ThreadPoolExecutor(max_workers=8) as pool:
        estados = sorted(pool.map(lambda h: reservar(client, h, ids, f, "12:00").status_code, sesiones))
    assert estados == [201] + [409] * 7
    n = db.execute("select count(*) as n from cita where estado <> 'CANCELADA' and fecha_hora_inicio = %s",
                   (hora(f, "12:00"),)).fetchone()["n"]
    assert n == 1


def test_validaciones_al_crear(client, laura, ids, fechas, db):
    f = fechas[6]
    hoy = datetime.now(ZONA).date()
    db.execute("update servicio set activo = false where nombre = 'Perfilado de cejas'")      # se restaura enseguida
    cejas = str(db.execute("select id_servicio from servicio where nombre = 'Perfilado de cejas'").fetchone()["id_servicio"])
    andres = str(db.execute("select id_empleado from empleado where nombres = 'Andrés'").fetchone()["id_empleado"])
    jefe = str(db.execute("select id_empleado from empleado where rol = 'JEFE'").fetchone()["id_empleado"])
    r2 = str(db.execute("select id_recomendacion from recomendacion_ia where seleccionada").fetchone()["id_recomendacion"])
    base = {"id_servicio": ids["servicio"]["Corte de cabello"], "id_empleado": ids["barbero"]["Mateo"],
            "inicio": hora(f, "10:00")}

    def post(**cambios):
        return client.post("/citas", json={**base, **cambios}, headers=laura)

    try:
        assert post(id_servicio=cejas).status_code == 422                # servicio inactivo
    finally:
        db.execute("update servicio set activo = true where nombre = 'Perfilado de cejas'")
    assert post(id_empleado=andres).status_code == 422                   # barbero inactivo
    assert post(id_empleado=jefe).status_code == 422                     # el jefe no es barbero
    assert post(inicio="2026-10-30T10:00:00").status_code == 422         # sin zona horaria
    assert post(id_estilo=ids["estilo"]["Degradado medio"], id_recomendacion_ia=r2).status_code == 422
    assert post(id_recomendacion_ia=r2).status_code == 422               # recomendación de otro cliente
    assert post(id_estilo="00000000-0000-0000-0000-000000000000").status_code == 422
    assert post(telefono_contacto="123").status_code == 422
    ayer = hora(hoy - timedelta(days=1), "10:00")
    assert post(inicio=ayer).status_code == 409                          # pasado
    assert post(inicio=hora(hoy + timedelta(days=90), "10:00")).status_code == 422   # fuera de ventana
    assert post(inicio=hora(f, "18:00")).status_code == 409              # la jornada termina a las 18:00
    assert post(inicio=hora(f, "08:30")).status_code == 409              # antes de abrir
    assert post(inicio=hora(f, "17:30")).status_code == 201              # último horario válido (17:30-18:00)


def test_domingo_y_feriado_cerrados(client, laura, ids):
    hoy = datetime.now(ZONA).date()
    domingo = next(hoy + timedelta(days=i) for i in range(3, 12) if (hoy + timedelta(days=i)).weekday() == 6)
    assert reservar(client, laura, ids, domingo, "10:00").status_code == 409
    assert reservar(client, laura, ids, datetime(2026, 11, 2).date(), "10:00").status_code in (409, 422)


def test_sabado_media_jornada(client, laura, ids):
    hoy = datetime.now(ZONA).date()
    sab = next(hoy + timedelta(days=i) for i in range(3, 12) if (hoy + timedelta(days=i)).weekday() == 5)
    assert reservar(client, laura, ids, sab, "13:30").status_code == 201     # 13:30-14:00 cabe
    assert reservar(client, laura, ids, sab, "14:00").status_code == 409     # Mateo cierra a las 14:00


# Listar
def test_mis_citas_y_aislamiento(client, laura, otro, ids, fechas):
    nueva = reservar(client, laura, ids, fechas[7], "09:00").json()
    prox = client.get("/citas", headers=laura).json()
    assert nueva["id_cita"] in [c["id_cita"] for c in prox]
    assert [c["inicio"] for c in prox] == sorted(c["inicio"] for c in prox)
    assert all(datetime.fromisoformat(c["inicio"]) >= datetime.now(ZONA) for c in prox)

    hist = client.get("/citas", headers=laura, params={"tab": "historial"}).json()
    cancelada = next(c for c in hist if c["estado"] == "CANCELADA")
    assert cancelada["motivo_cancelacion"] == "cambio de horario" and cancelada["puede_modificar"] is False

    ids_laura = {c["id_cita"] for c in prox + hist}
    ids_otro = {c["id_cita"] for c in client.get("/citas", headers=otro).json()}
    assert ids_laura and not (ids_laura & ids_otro)                       # no ve ninguna cita de Laura
    assert client.get(f"/citas/{nueva['id_cita']}", headers=otro).status_code == 404
    assert client.get("/citas", headers=laura, params={"tab": "otra"}).status_code == 422


# Reprogramar
def test_reprogramar_mismo_barbero(client, laura, ids, fechas, db):
    f = fechas[8]
    c = reservar(client, laura, ids, f, "10:00").json()
    r = client.post(f"/citas/{c['id_cita']}/reprogramar", json={"inicio": hora(f, "14:00")}, headers=laura)
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["id_cita"] == c["id_cita"] and n["hora_inicio"] == "14:00" and n["hora_fin"] == "14:30"
    assert db.execute("select count(*) as n from cita where id_cliente = (select id_cliente from cliente where telefono='+593990004521') "
                      "and fecha_hora_inicio = %s", (hora(f, "14:00"),)).fetchone()["n"] == 1   # se actualizó, no se creó otra
    ev = _eventos(db, c["id_cita"])
    assert [e["t"] for e in ev] == ["CREACION", "REPROGRAMACION"]
    assert ev[1]["a"]["inicio"] != ev[1]["n"]["inicio"]
    assert _avisos(db, c["id_cita"])[-1]["detalle"].endswith("de 10:00 a 14:00")
    assert _avisos(db, c["id_cita"])[-1]["titulo"] == "Cita reprogramada"
    # el horario viejo quedó libre
    h = client.get("/disponibilidad", headers=laura, params={
        "id_empleado": ids["barbero"]["Mateo"], "fecha": f.isoformat(),
        "id_servicio": ids["servicio"]["Corte de cabello"]}).json()["horarios"]
    assert next(x for x in h if x["hora"] == "10:00")["disponible"] is True
    assert next(x for x in h if x["hora"] == "14:00")["disponible"] is False


def test_reprogramar_un_combo_sobre_su_propio_intervalo(client, laura, ids, fechas):
    f = fechas[9]
    c = reservar(client, laura, ids, f, "10:00", servicio="Corte + barba").json()     # 10:00-10:50
    r = client.post(f"/citas/{c['id_cita']}/reprogramar", json={"inicio": hora(f, "10:30")}, headers=laura)
    assert r.status_code == 200, r.text                                               # 10:30-11:20 pisa su propio horario
    assert (r.json()["hora_inicio"], r.json()["hora_fin"]) == ("10:30", "11:20")


def test_reprogramar_cambiando_de_barbero(client, laura, ids, fechas, db):
    f = fechas[10]
    c = reservar(client, laura, ids, f, "10:00", alias_cliente="Sofía").json()
    r = client.post(f"/citas/{c['id_cita']}/reprogramar",
                    json={"inicio": hora(f, "10:00"), "id_empleado": ids["barbero"]["Diego"]}, headers=laura)
    assert r.status_code == 200, r.text
    assert r.json()["barbero"] == "Diego"
    av = [(a["para_quien"], a["titulo"]) for a in _avisos(db, c["id_cita"])]
    assert av == [("Mateo", "Nueva cita"), ("Mateo", "Cita reasignada"), ("Diego", "Nueva cita")]
    # El horario de Mateo quedó libre para otro cliente
    assert reservar(client, laura, ids, f, "10:00").status_code == 201


def test_reprogramar_recalcula_precio_pero_no_toca_otras_citas(client, laura, ids, fechas, db):
    f = fechas[11]
    vieja = reservar(client, laura, ids, f, "09:00").json()
    c = reservar(client, laura, ids, f, "10:00").json()
    db.execute("update servicio set precio_min = 7.50, precio_max = 7.50 where nombre = 'Corte de cabello'")
    try:
        r = client.post(f"/citas/{c['id_cita']}/reprogramar", json={"inicio": hora(f, "11:00")}, headers=laura)
        assert Decimal(r.json()["precio"]) == Decimal("7.50")                  # se recalcula al reprogramar
        assert Decimal(client.get(f"/citas/{vieja['id_cita']}", headers=laura).json()["precio"]) == Decimal("6.00")
        ev = _eventos(db, c["id_cita"])[-1]
        assert ev["a"]["precio"] == "6.00" and ev["n"]["precio"] == "7.50"
    finally:
        db.execute("update servicio set precio_min = 5.00, precio_max = 7.00 where nombre = 'Corte de cabello'")


def test_reprogramar_a_un_horario_ocupado_no_cambia_nada(client, laura, otro, ids, fechas):
    f = fechas[12]
    a = reservar(client, laura, ids, f, "10:00").json()
    reservar(client, otro, ids, f, "11:00")
    r = client.post(f"/citas/{a['id_cita']}/reprogramar", json={"inicio": hora(f, "11:00")}, headers=laura)
    assert r.status_code == 409
    assert client.get(f"/citas/{a['id_cita']}", headers=laura).json()["hora_inicio"] == "10:00"
    mismo = client.post(f"/citas/{a['id_cita']}/reprogramar", json={"inicio": hora(f, "10:00")}, headers=laura)
    assert mismo.status_code == 422                                           # sin cambios


def test_reprogramar_y_cancelar_no_permitidos(client, laura, otro, ids, fechas, db):
    f = fechas[13]
    ajena = reservar(client, otro, ids, f, "10:00").json()
    cuerpo = {"inicio": hora(f, "11:00")}
    assert client.post(f"/citas/{ajena['id_cita']}/reprogramar", json=cuerpo, headers=laura).status_code == 404
    assert client.post(f"/citas/{ajena['id_cita']}/cancelar", json={}, headers=laura).status_code == 404

    atendida = str(db.execute("select id_cita from cita where estado = 'ATENDIDO'").fetchone()["id_cita"])
    pasada = str(db.execute("select id_cita from cita where estado = 'CANCELADA'").fetchone()["id_cita"])
    for id_cita in (atendida, pasada):
        assert client.post(f"/citas/{id_cita}/reprogramar", json=cuerpo, headers=laura).status_code == 409
        assert client.post(f"/citas/{id_cita}/cancelar", json={}, headers=laura).status_code == 409


# Cancelar
def test_cancelar_y_liberar_horario(client, laura, otro, ids, fechas, db):
    f = fechas[13]
    c = reservar(client, laura, ids, f, "16:00", alias_cliente="Sofía").json()
    r = client.post(f"/citas/{c['id_cita']}/cancelar", json={"motivo": "  cambio de horario "}, headers=laura)
    assert r.status_code == 200, r.text
    n = r.json()
    assert n["estado"] == "CANCELADA" and n["motivo_cancelacion"] == "cambio de horario"
    assert n["puede_modificar"] is False

    fila = db.execute("select cancelada_por::text as por, fecha_cancelacion from cita where id_cita = %s",
                      (c["id_cita"],)).fetchone()
    assert fila["por"] == "CLIENTE" and fila["fecha_cancelacion"] is not None
    ev = _eventos(db, c["id_cita"])
    assert [e["t"] for e in ev] == ["CREACION", "CANCELACION"] and ev[1]["motivo"] == "cambio de horario"
    av = _avisos(db, c["id_cita"])[-1]
    assert (av["para_quien"], av["titulo"]) == ("Mateo", "Cita cancelada") and av["detalle"].endswith("liberado")

    assert reservar(client, otro, ids, f, "16:00").status_code == 201          # otro cliente toma el horario
    assert client.post(f"/citas/{c['id_cita']}/cancelar", json={}, headers=laura).status_code == 409   # ya cancelada
    assert client.post(f"/citas/{c['id_cita']}/reprogramar", json={"inicio": hora(f, "17:00")},
                       headers=laura).status_code == 409


def test_cancelar_sin_motivo(client, laura, ids, fechas):
    c = reservar(client, laura, ids, fechas[13], "17:00").json()
    r = client.post(f"/citas/{c['id_cita']}/cancelar", json={}, headers=laura)
    assert r.status_code == 200 and r.json()["motivo_cancelacion"] is None
