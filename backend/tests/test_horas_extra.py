"""El jefe suma horas adicionales a un barbero para UN día (Equipo > barbero > Horas adicionales)."""
from datetime import datetime, timedelta

import pytest

from .conftest import ZONA
from .test_horario_especial import domingo, horas
from .test_jefe import hacer_barbero, id_servicio, reservar_con

SEMANA = [{"dia_semana": d, "hora_inicio": "09:00", "hora_fin": "18:00"} for d in range(1, 6)]


@pytest.fixture(autouse=True)
def limpiar_extras(db):
    yield
    db.execute("delete from horas_extra_barbero")


def martes():
    """Un martes dentro de la ventana de reservas; cada prueba usa su propio barbero, así que no se pisan."""
    d = datetime.now(ZONA).date() + timedelta(days=10)
    while d.weekday() != 1:
        d += timedelta(days=1)
    return d


def sumar(client, jefe, id_emp, fecha, minutos, posicion="FINAL"):
    return client.post(f"/jefe/equipo/{id_emp}/horas-extra", headers=jefe,
                       json={"fecha": fecha.isoformat(), "minutos": minutos, "posicion": posicion})


def extras_de(client, jefe, id_emp):
    return client.get(f"/jefe/equipo/{id_emp}/horario", headers=jefe).json()["horas_extra"]


def test_solo_el_jefe(client, jefe, mateo, laura):
    b = hacer_barbero(client, jefe, "extra0@barb.app", "Alma")
    for h in (mateo, laura):
        assert sumar(client, h, b["id_empleado"], martes(), 60).status_code == 403


def test_al_final_del_turno_solo_ese_dia(client, jefe, laura):
    b = hacer_barbero(client, jefe, "extra1@barb.app", "Beto")
    srv, f = id_servicio(client, laura), martes()
    assert horas(client, laura, b["id_empleado"], srv, f)[-1] == "17:30"

    r = sumar(client, jefe, b["id_empleado"], f, 120)
    assert r.status_code == 201, r.text
    assert (r.json()["hora_inicio"], r.json()["hora_fin"], r.json()["posicion"]) == ("09:00", "20:00", "FINAL")

    hs = horas(client, laura, b["id_empleado"], srv, f)
    assert hs[0] == "09:00" and hs[-1] == "19:30" and "20:00" not in hs
    assert reservar_con(client, laura, b["id_empleado"], srv, f, "19:00").status_code == 201

    # Solo ese día: el martes siguiente sigue cerrando a las 18:00.
    assert horas(client, laura, b["id_empleado"], srv, f + timedelta(days=7))[-1] == "17:30"

    fila = extras_de(client, jefe, b["id_empleado"])
    assert [(x["fecha"], x["minutos"], x["hora_fin"]) for x in fila] == [(f.isoformat(), 120, "20:00")]


def test_antes_de_la_entrada(client, jefe, laura):
    b = hacer_barbero(client, jefe, "extra2@barb.app", "Cora")
    srv, f = id_servicio(client, laura), martes()
    r = sumar(client, jefe, b["id_empleado"], f, 60, "INICIO")
    assert r.status_code == 201, r.text
    assert (r.json()["hora_inicio"], r.json()["hora_fin"]) == ("08:00", "18:00")
    hs = horas(client, laura, b["id_empleado"], srv, f)
    assert hs[0] == "08:00" and hs[-1] == "17:30"


def test_validaciones(client, jefe, laura):
    b = hacer_barbero(client, jefe, "extra3@barb.app", "Dani")
    i, f = b["id_empleado"], martes()
    ayer = datetime.now(ZONA).date() - timedelta(days=1)

    assert sumar(client, jefe, i, f, 45).status_code == 422                  # no es de 30 en 30
    assert sumar(client, jefe, i, f, 20).status_code == 422
    assert sumar(client, jefe, i, f, 60, "MEDIO").status_code == 422
    assert sumar(client, jefe, i, ayer, 60).status_code == 422
    assert sumar(client, jefe, i, f, 360).status_code == 422                 # 18:00 + 6 h pasaría de las 23:00
    assert sumar(client, jefe, i, f, 360, "INICIO").status_code == 422       # 09:00 - 6 h empezaría antes de las 05:00
    assert sumar(client, jefe, "00000000-0000-0000-0000-000000000000", f, 60).status_code == 404

    # Descansa los domingos: no hay turno que ampliar.
    r = sumar(client, jefe, i, domingo(0), 60)
    assert r.status_code == 409 and "no trabaja ese día" in r.json()["detail"]

    assert sumar(client, jefe, i, f, 60).status_code == 201
    assert sumar(client, jefe, i, f, 30).status_code == 409                  # ya hay horas ese día
    assert extras_de(client, jefe, i)[0]["minutos"] == 60


def test_no_se_suman_en_dia_cerrado_ni_en_dia_libre(client, jefe):
    b = hacer_barbero(client, jefe, "extra4@barb.app", "Eli")
    i, g = b["id_empleado"], martes() + timedelta(days=1)
    cierre = domingo(9)                  # un domingo no tiene citas de otras pruebas: cerrar un día con citas pediría confirmar

    assert client.post("/jefe/dias-cerrados", headers=jefe, json={"fecha": cierre.isoformat()}).status_code == 201
    r = sumar(client, jefe, i, cierre, 60)
    assert r.status_code == 409 and "cerrada" in r.json()["detail"]
    client.delete(f"/jefe/dias-cerrados/{cierre.isoformat()}", headers=jefe)

    assert client.post(f"/jefe/equipo/{i}/dias-libres", headers=jefe, json={"fecha": g.isoformat()}).status_code == 201
    assert sumar(client, jefe, i, g, 60).status_code == 409


def test_quitar_sin_citas_en_las_horas_extra(client, jefe, laura):
    b = hacer_barbero(client, jefe, "extra5@barb.app", "Fede")
    i, srv, f = b["id_empleado"], id_servicio(client, laura), martes()
    assert sumar(client, jefe, i, f, 120).status_code == 201
    cita = reservar_con(client, laura, i, srv, f, "10:00").json()            # dentro del turno normal
    id_extra = extras_de(client, jefe, i)[0]["id_hora_extra"]

    assert client.get(f"/jefe/equipo/{i}/horas-extra/{id_extra}/afectadas", headers=jefe).json() == []
    r = client.delete(f"/jefe/equipo/{i}/horas-extra/{id_extra}", headers=jefe)
    assert r.status_code == 200 and r.json()["canceladas"] == 0
    assert extras_de(client, jefe, i) == []
    assert horas(client, laura, i, srv, f)[-1] == "17:30"
    assert client.get(f"/citas/{cita['id_cita']}", headers=laura).json()["estado"] == "POR_ATENDER"
    assert client.delete(f"/jefe/equipo/{i}/horas-extra/{id_extra}", headers=jefe).status_code == 404


def test_quitar_con_citas_pide_confirmar(client, jefe, laura):
    b = hacer_barbero(client, jefe, "extra6@barb.app", "Gus")
    i, srv, f = b["id_empleado"], id_servicio(client, laura), martes()
    assert sumar(client, jefe, i, f, 120).status_code == 201
    tarde = reservar_con(client, laura, i, srv, f, "19:00").json()
    normal = reservar_con(client, laura, i, srv, f, "10:00").json()
    id_extra = extras_de(client, jefe, i)[0]["id_hora_extra"]

    af = client.get(f"/jefe/equipo/{i}/horas-extra/{id_extra}/afectadas", headers=jefe).json()
    assert [a["id_cita"] for a in af] == [tarde["id_cita"]]
    # La vista previa no quita nada.
    assert len(extras_de(client, jefe, i)) == 1

    assert client.delete(f"/jefe/equipo/{i}/horas-extra/{id_extra}", headers=jefe).status_code == 409
    assert len(extras_de(client, jefe, i)) == 1
    assert client.get(f"/citas/{tarde['id_cita']}", headers=laura).json()["estado"] == "POR_ATENDER"

    r = client.delete(f"/jefe/equipo/{i}/horas-extra/{id_extra}", headers=jefe, params={"cancelar_afectadas": True})
    assert r.status_code == 200 and r.json()["canceladas"] == 1
    c = client.get(f"/citas/{tarde['id_cita']}", headers=laura).json()
    assert c["estado"] == "CANCELADA"
    assert c["motivo_cancelacion"] == "Tu barbero ya no atenderá en ese horario y tu cita quedó fuera. Elige otro horario."
    assert client.get(f"/citas/{normal['id_cita']}", headers=laura).json()["estado"] == "POR_ATENDER"


def test_marcar_dia_libre_borra_las_horas_extra(client, jefe, db):
    b = hacer_barbero(client, jefe, "extra7@barb.app", "Hana")
    i, f = b["id_empleado"], martes()
    assert sumar(client, jefe, i, f, 60).status_code == 201
    assert client.post(f"/jefe/equipo/{i}/dias-libres", headers=jefe, json={"fecha": f.isoformat()}).status_code == 201
    assert extras_de(client, jefe, i) == []
    assert db.execute("select count(*) as n from horas_extra_barbero where id_empleado = %s", (i,)).fetchone()["n"] == 0


def test_cambiar_el_horario_semanal_respeta_las_horas_extra(client, jefe, laura, db):
    b = hacer_barbero(client, jefe, "extra8@barb.app", "Ivo")
    i, srv, f = b["id_empleado"], id_servicio(client, laura), martes()
    assert sumar(client, jefe, i, f, 120).status_code == 201
    tarde = reservar_con(client, laura, i, srv, f, "19:00").json()           # cabe solo gracias a las horas extra

    url = f"/jefe/equipo/{i}/horario"
    # Mismo horario semanal: la cita de las 19:00 sigue dentro (18:00 + 2 h), no se pide confirmar nada.
    assert client.post(url + "/afectadas", headers=jefe, json={"dias": SEMANA}).json() == []
    assert client.put(url, headers=jefe, json={"dias": SEMANA}).status_code == 200

    # Sin los martes ya no hay turno que ampliar: la cita queda fuera y las horas extra se limpian.
    sin_martes = [d for d in SEMANA if d["dia_semana"] != 2]
    af = client.post(url + "/afectadas", headers=jefe, json={"dias": sin_martes}).json()
    assert [a["id_cita"] for a in af] == [tarde["id_cita"]]
    assert client.put(url, headers=jefe, json={"dias": sin_martes}).status_code == 409
    r = client.put(url, headers=jefe, json={"dias": sin_martes, "cancelar_afectadas": True})
    assert r.status_code == 200 and r.json()["canceladas"] == 1
    assert extras_de(client, jefe, i) == []
    assert db.execute("select count(*) as n from horas_extra_barbero where id_empleado = %s", (i,)).fetchone()["n"] == 0
