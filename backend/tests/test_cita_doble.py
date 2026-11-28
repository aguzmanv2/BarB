"""Cambio 2: una persona no puede tener dos citas que se crucen (aunque sea con otro barbero).

Cada prueba usa su propia cuenta, su propio día y 4 barberos creados aquí (se desactivan al terminar),
así no se mezcla con las citas de otros archivos de pruebas."""
import itertools
from concurrent.futures import ThreadPoolExecutor

import pytest

from .conftest import hora, iniciar_sesion

YO = "Ya reservaste para ti a esta hora. Si quieres otra, resérvala para otra persona."
TOPE = "Máximo 3 citas a la misma hora."
_dia = itertools.count()


@pytest.fixture(scope="module")
def barberos(db):
    """4 barberos de prueba con jornada lun-vie 09-18."""
    id_barberia = db.execute("select id_barberia from barberia limit 1").fetchone()["id_barberia"]
    lista = []
    for n in range(1, 5):
        e = db.execute(
            "insert into empleado (id_barberia, nombres, apellidos, telefono, correo, rol, activo) "
            "values (%s, %s, 'Prueba', '+593991119999', %s, 'BARBERO', true) returning id_empleado",
            (id_barberia, f"Cd{n}", f"cd{n}@barb.app")).fetchone()["id_empleado"]
        db.execute("insert into horario_barbero (id_empleado, dia_semana, hora_inicio, hora_fin) "
                   "select %s, d, time '09:00', time '18:00' from generate_series(1, 5) d", (e,))
        lista.append(str(e))
    yield lista
    db.execute("update empleado set activo = false where id_empleado = any(%s::uuid[])", (lista,))


@pytest.fixture()
def dia(fechas):
    return fechas[next(_dia)]


@pytest.fixture()
def yo(client, request):
    return iniciar_sesion(client, f"cd-{request.node.name}@ejemplo.com")


def res(client, h, ids, fecha, hhmm, barbero, alias=None, servicio="Corte de cabello"):
    cuerpo = {"id_servicio": ids["servicio"][servicio], "id_empleado": barbero, "inicio": hora(fecha, hhmm)}
    if alias is not None:
        cuerpo["alias_cliente"] = alias
    return client.post("/citas", headers=h, json=cuerpo)


def bloqueadas(client, h, fecha, **params):
    r = client.get("/citas/horas-bloqueadas", params={"fecha": fecha.isoformat(), **params}, headers=h)
    assert r.status_code == 200, r.text
    return [(x["motivo"], x["inicio"][11:16], x["fin"][11:16]) for x in r.json()]


def test_misma_persona_no_puede_cruzarse_con_otro_barbero(client, yo, ids, dia, barberos):
    assert res(client, yo, ids, dia, "09:00", barberos[0]).status_code == 201
    r = res(client, yo, ids, dia, "09:00", barberos[1])
    assert r.status_code == 409 and r.json()["detail"] == YO


def test_cruce_parcial_tambien_se_bloquea(client, yo, ids, dia, barberos):
    assert res(client, yo, ids, dia, "11:00", barberos[0], servicio="Corte + barba").status_code == 201  # 11:00-11:50
    r = res(client, yo, ids, dia, "11:30", barberos[1])
    assert r.status_code == 409 and r.json()["detail"] == YO
    assert res(client, yo, ids, dia, "12:00", barberos[1]).status_code == 201                              # pegada, sin cruce


def test_para_otra_persona_a_la_misma_hora_si_se_puede(client, yo, ids, dia, barberos):
    assert res(client, yo, ids, dia, "09:00", barberos[0]).status_code == 201
    assert res(client, yo, ids, dia, "09:00", barberos[1], alias="Sofía").status_code == 201


def test_el_mismo_nombre_se_reconoce_sin_tildes_ni_mayusculas(client, yo, ids, dia, barberos):
    assert res(client, yo, ids, dia, "10:00", barberos[0], alias="Sofía").status_code == 201
    r = res(client, yo, ids, dia, "10:00", barberos[1], alias="  sofia ")
    assert r.status_code == 409 and r.json()["detail"] == "Ya reservaste para sofia a esta hora. Elige otro horario."
    assert res(client, yo, ids, dia, "10:00", barberos[1], alias="Camila").status_code == 201   # otra persona


def test_otra_cuenta_nunca_choca(client, yo, ids, dia, barberos):
    otra = iniciar_sesion(client, "cd-otra-cuenta@ejemplo.com")
    assert res(client, yo, ids, dia, "09:00", barberos[0]).status_code == 201
    assert res(client, otra, ids, dia, "09:00", barberos[1]).status_code == 201


def test_una_cita_cancelada_libera_a_la_persona(client, yo, ids, dia, barberos):
    c = res(client, yo, ids, dia, "11:00", barberos[0]).json()
    assert res(client, yo, ids, dia, "11:00", barberos[1]).status_code == 409
    assert client.post(f"/citas/{c['id_cita']}/cancelar", json={}, headers=yo).status_code == 200
    assert res(client, yo, ids, dia, "11:00", barberos[1]).status_code == 201


def test_tope_de_tres_citas_a_la_vez(client, yo, ids, dia, barberos):
    for b, nombre in zip(barberos, ("Ana", "Beto", "Carla")):
        assert res(client, yo, ids, dia, "09:00", b, alias=nombre).status_code == 201
    r = res(client, yo, ids, dia, "09:00", barberos[3], alias="Dani")
    assert r.status_code == 409 and r.json()["detail"] == TOPE
    # las horas llenas se le avisan a la app; un tramo con menos de 3 citas sigue libre
    assert bloqueadas(client, yo, dia, para="Dani") == [("tope", "09:00", "09:30")]
    assert res(client, yo, ids, dia, "09:30", barberos[3], alias="Dani").status_code == 201


def test_el_tope_cuenta_a_la_vez_no_en_total(client, yo, ids, dia, barberos):
    """Cuatro citas el mismo día pero una detrás de otra no es 'a la vez': se permite."""
    for n, hh in enumerate(("09:00", "09:30", "10:00", "10:30")):
        assert res(client, yo, ids, dia, hh, barberos[n], alias=f"P{n}").status_code == 201


def test_reprogramar_aplica_la_misma_regla(client, yo, ids, dia, barberos):
    a = res(client, yo, ids, dia, "09:00", barberos[0]).json()                 # para mí
    b = res(client, yo, ids, dia, "10:00", barberos[1]).json()                 # para mí
    r = client.post(f"/citas/{b['id_cita']}/reprogramar", json={"inicio": hora(dia, "09:00")}, headers=yo)
    assert r.status_code == 409 and r.json()["detail"] == YO
    # a un tramo libre sí; y la cita no se bloquea a sí misma
    r = client.post(f"/citas/{a['id_cita']}/reprogramar", json={"inicio": hora(dia, "09:30")}, headers=yo)
    assert r.status_code == 200, r.text


def test_doble_toque_no_crea_dos_citas(client, yo, ids, dia, barberos):
    def pedir(n):
        return res(client, yo, ids, dia, "09:00", barberos[n % 2]).status_code
    with ThreadPoolExecutor(4) as ex:
        codigos = sorted(ex.map(pedir, range(4)))
    assert codigos == [201, 409, 409, 409]


def test_horas_bloqueadas_para_mi_y_para_otra_persona(client, yo, ids, dia, barberos):
    res(client, yo, ids, dia, "09:00", barberos[0], servicio="Corte + barba")        # para mí 09:00-09:50
    res(client, yo, ids, dia, "14:00", barberos[1], alias="Sofía")
    assert bloqueadas(client, yo, dia) == [("persona", "09:00", "09:50")]
    assert bloqueadas(client, yo, dia, para="SOFIA") == [("persona", "14:00", "14:30")]
    assert bloqueadas(client, iniciar_sesion(client, "cd-nadie@ejemplo.com"), dia) == []


def test_horas_bloqueadas_al_reprogramar_no_incluye_la_propia(client, yo, ids, dia, barberos):
    c = res(client, yo, ids, dia, "09:00", barberos[0]).json()
    assert bloqueadas(client, yo, dia, excluir_cita=c["id_cita"]) == []
