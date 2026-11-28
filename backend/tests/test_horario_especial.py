"""Versión 3.6: el jefe abre un día con horario especial (o cambia las horas de un día abierto) desde Calendario."""
from datetime import datetime, timedelta

import pytest

from .conftest import ZONA, hora
from .test_jefe import hacer_barbero, id_servicio, reservar_con


@pytest.fixture(autouse=True)
def limpiar_especiales(db):
    """Cada prueba deja la base como estaba: los demás tests miran esos mismos domingos."""
    yield
    db.execute("delete from horario_especial")


def domingo(k: int):
    """Domingos lejanos que ningún otro test usa (los demás usan lunes a viernes) y sin las citas de ejemplo del seed."""
    d = datetime.now(ZONA).date() + timedelta(days=9)
    while d.weekday() != 6:
        d += timedelta(days=1)
    return d + timedelta(days=7 * k)


def horas(client, headers, id_emp, srv, fecha):
    r = client.get("/disponibilidad", headers=headers,
                   params={"id_empleado": id_emp, "fecha": fecha.isoformat(), "ids_servicio": [srv]})
    assert r.status_code == 200, r.text
    return [h["hora"] for h in r.json()["horarios"] if h["disponible"]]


def horas_db(db, id_emp, fecha):
    """Igual que horas(), pero directo en la base: sirve para fechas fuera de la ventana de reservas."""
    filas = db.execute("select (inicio at time zone 'America/Guayaquil')::time as h from slots_disponibles(%s, %s, 30, 30)",
                       (id_emp, fecha)).fetchall()
    return [f["h"].strftime("%H:%M") for f in filas]


def crear(client, jefe, fecha, ini, fin, id_emp=None, **extra):
    return client.post("/jefe/horarios-especiales", headers=jefe,
                       json={"fecha": fecha.isoformat(), "hora_inicio": ini, "hora_fin": fin,
                             "id_empleado": id_emp, **extra})


def test_solo_el_jefe(client, mateo, laura):
    for h in (mateo, laura):
        assert client.get("/jefe/horarios-especiales", headers=h).status_code == 403
        assert crear(client, h, domingo(0), "09:00", "13:00").status_code == 403


def test_abrir_un_domingo_para_toda_la_barberia(client, jefe, laura):
    b = hacer_barbero(client, jefe, "especial1@barb.app", "Elena")
    srv = id_servicio(client, laura)
    f = domingo(0)
    assert horas(client, laura, b["id_empleado"], srv, f) == []           # domingo: cerrado por horario semanal

    r = crear(client, jefe, f, "09:00", "13:00", motivo="Día del padre")
    assert r.status_code == 201, r.text
    assert r.json()["canceladas"] == 0
    hs = horas(client, laura, b["id_empleado"], srv, f)
    assert hs[0] == "09:00" and hs[-1] == "12:30" and "13:00" not in hs

    lista = client.get("/jefe/horarios-especiales", headers=jefe).json()
    esp = next(x for x in lista if x["fecha"] == f.isoformat())
    assert esp["hora_inicio"] == "09:00" and esp["hora_fin"] == "13:00" and esp["id_empleado"] is None
    assert esp["motivo"] == "Día del padre"

    rr = reservar_con(client, laura, b["id_empleado"], srv, f, "10:00"); assert rr.status_code == 201, rr.text
    assert reservar_con(client, laura, b["id_empleado"], srv, f, "14:00").status_code == 409   # fuera de las horas

    # Duplicado en el mismo alcance y fecha.
    assert crear(client, jefe, f, "10:00", "12:00").status_code == 409


def test_quitar_con_citas_pide_confirmar(client, jefe, laura, db):
    b = hacer_barbero(client, jefe, "especial2@barb.app", "Fabio")
    srv = id_servicio(client, laura)
    f = domingo(1)
    assert crear(client, jefe, f, "09:00", "13:00").status_code == 201
    cita = reservar_con(client, laura, b["id_empleado"], srv, f, "10:00").json()
    esp = next(x for x in client.get("/jefe/horarios-especiales", headers=jefe).json() if x["fecha"] == f.isoformat())

    af = client.get(f"/jefe/horarios-especiales/{esp['id_horario_especial']}/afectadas", headers=jefe).json()
    assert [a["id_cita"] for a in af] == [cita["id_cita"]]
    r = client.delete(f"/jefe/horarios-especiales/{esp['id_horario_especial']}", headers=jefe)
    assert r.status_code == 409
    # El 409 no deja nada a medias: el horario sigue y la cita también.
    assert any(x["fecha"] == f.isoformat() for x in client.get("/jefe/horarios-especiales", headers=jefe).json())
    assert client.get(f"/citas/{cita['id_cita']}", headers=laura).json()["estado"] == "POR_ATENDER"

    r = client.delete(f"/jefe/horarios-especiales/{esp['id_horario_especial']}",
                      headers=jefe, params={"cancelar_afectadas": True})
    assert r.status_code == 200 and r.json()["canceladas"] == 1
    c = client.get(f"/citas/{cita['id_cita']}", headers=laura).json()
    assert c["estado"] == "CANCELADA"
    assert c["motivo_cancelacion"] == "La barbería cambió su horario ese día y tu cita quedó fuera. Elige otro horario."
    assert client.delete(f"/jefe/horarios-especiales/{esp['id_horario_especial']}", headers=jefe).status_code == 404


def test_acortar_un_dia_abierto_avisa_de_las_citas_que_quedan_fuera(client, jefe, laura):
    b = hacer_barbero(client, jefe, "especial3@barb.app", "Gaby")
    srv = id_servicio(client, laura)
    # Horario semanal por defecto de un barbero nuevo: lunes a viernes.
    f = datetime.now(ZONA).date() + timedelta(days=24)
    while f.weekday() != 2:
        f += timedelta(days=1)
    tarde = reservar_con(client, laura, b["id_empleado"], srv, f, "16:00").json()
    manana = reservar_con(client, laura, b["id_empleado"], srv, f, "10:00").json()

    cuerpo = {"fecha": f.isoformat(), "hora_inicio": "08:00", "hora_fin": "14:00", "id_empleado": b["id_empleado"]}
    vista = client.post("/jefe/horarios-especiales/afectadas", headers=jefe, json=cuerpo).json()
    assert [a["id_cita"] for a in vista] == [tarde["id_cita"]]
    # La vista previa no guarda nada.
    assert not any(x["fecha"] == f.isoformat() for x in client.get("/jefe/horarios-especiales", headers=jefe).json())

    assert client.post("/jefe/horarios-especiales", headers=jefe, json=cuerpo).status_code == 409
    r = client.post("/jefe/horarios-especiales", headers=jefe, json={**cuerpo, "cancelar_afectadas": True})
    assert r.status_code == 201 and r.json()["canceladas"] == 1
    assert client.get(f"/citas/{tarde['id_cita']}", headers=laura).json()["estado"] == "CANCELADA"
    assert client.get(f"/citas/{manana['id_cita']}", headers=laura).json()["estado"] == "POR_ATENDER"
    hs = horas(client, laura, b["id_empleado"], srv, f)
    assert "15:00" not in hs and "13:30" in hs


def test_el_de_un_barbero_gana_al_de_la_barberia(client, jefe, db):
    a = hacer_barbero(client, jefe, "especial4a@barb.app", "Hugo")
    b = hacer_barbero(client, jefe, "especial4b@barb.app", "Ines")
    f = domingo(2)
    assert crear(client, jefe, f, "09:00", "13:00").status_code == 201
    assert crear(client, jefe, f, "10:00", "12:00", id_emp=a["id_empleado"]).status_code == 201
    assert horas_db(db, a["id_empleado"], f)[0] == "10:00"
    assert horas_db(db, a["id_empleado"], f)[-1] == "11:30"
    assert horas_db(db, b["id_empleado"], f)[0] == "09:00"


def test_solo_un_barbero_abre_un_domingo(client, jefe, db):
    a = hacer_barbero(client, jefe, "especial5a@barb.app", "Jorge")
    b = hacer_barbero(client, jefe, "especial5b@barb.app", "Karla")
    f = domingo(3)
    assert crear(client, jefe, f, "09:00", "12:00", id_emp=a["id_empleado"]).status_code == 201
    assert horas_db(db, a["id_empleado"], f) != []
    assert horas_db(db, b["id_empleado"], f) == []
    esp = next(x for x in client.get("/jefe/horarios-especiales", headers=jefe).json()
               if x["fecha"] == f.isoformat() and x["id_empleado"] == a["id_empleado"])
    assert esp["barbero"] == "Jorge"


def test_validaciones(client, jefe, laura):
    b = hacer_barbero(client, jefe, "especial6@barb.app", "Lola")
    f = domingo(4)
    assert crear(client, jefe, f, "13:00", "09:00").status_code == 422
    assert crear(client, jefe, f, "13:00", "13:00").status_code == 422
    assert crear(client, jefe, f, "9", "13:00").status_code == 422
    ayer = datetime.now(ZONA).date() - timedelta(days=1)
    assert crear(client, jefe, ayer, "09:00", "13:00").status_code == 422
    assert crear(client, jefe, f, "09:00", "13:00", id_emp="00000000-0000-0000-0000-000000000000").status_code == 404

    # Cierre de la barbería y día libre ganan: no se puede abrir encima, y al cerrar se borra el especial.
    assert client.post("/jefe/dias-cerrados", headers=jefe, json={"fecha": f.isoformat()}).status_code == 201
    assert crear(client, jefe, f, "09:00", "13:00").status_code == 409
    client.delete(f"/jefe/dias-cerrados/{f.isoformat()}", headers=jefe)

    g = domingo(5)
    assert client.post(f"/jefe/equipo/{b['id_empleado']}/dias-libres", headers=jefe,
                       json={"fecha": g.isoformat()}).status_code == 201
    assert crear(client, jefe, g, "09:00", "13:00", id_emp=b["id_empleado"]).status_code == 409

    h = domingo(6)
    assert crear(client, jefe, h, "09:00", "13:00").status_code == 201
    assert client.post("/jefe/dias-cerrados", headers=jefe, json={"fecha": h.isoformat()}).status_code == 201
    assert not any(x["fecha"] == h.isoformat() for x in client.get("/jefe/horarios-especiales", headers=jefe).json())
    client.delete(f"/jefe/dias-cerrados/{h.isoformat()}", headers=jefe)


def test_el_barbero_ve_el_domingo_especial_en_su_agenda(client, jefe, mateo):
    f = domingo(7)
    assert client.get("/personal/agenda", headers=mateo, params={"fecha": f.isoformat()}).json()["cerrado"]
    assert crear(client, jefe, f, "09:00", "13:00").status_code == 201
    assert client.get("/personal/agenda", headers=mateo, params={"fecha": f.isoformat()}).json()["cerrado"] is None


def test_listado_de_descansos_para_el_calendario(client, jefe, mateo):
    b = hacer_barbero(client, jefe, "especial8@barb.app", "Mario")
    f = domingo(8)
    assert client.get("/jefe/dias-libres", headers=mateo).status_code == 403
    assert client.post(f"/jefe/equipo/{b['id_empleado']}/dias-libres", headers=jefe,
                       json={"fecha": f.isoformat(), "motivo": "Vacaciones"}).status_code == 201
    fila = next(x for x in client.get("/jefe/dias-libres", headers=jefe).json() if x["fecha"] == f.isoformat())
    assert fila["barbero"] == "Mario" and fila["motivo"] == "Vacaciones" and fila["id_empleado"] == b["id_empleado"]
