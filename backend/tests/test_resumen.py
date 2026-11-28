"""Resumen del barbero ("Mi resumen"): solo ve lo suyo."""

from datetime import date, timedelta

RANGO = {"desde": date.today().replace(day=1).isoformat(), "hasta": (date.today() + timedelta(days=60)).isoformat()}


def _del_barbero(db, nombre):
    # solo el rango que el barbero puede ver (este mes en adelante)
    return db.execute(
        "select count(*) filter (where c.estado = 'ATENDIDO') as a, count(*) filter (where c.estado = 'NO_ASISTIO') as n, "
        "coalesce(sum(c.precio_final) filter (where c.estado = 'ATENDIDO'), 0) as t "
        "from cita c join empleado e on e.id_empleado = c.id_empleado where e.nombres = %s "
        "and c.fecha_hora_inicio >= date_trunc('month', now() at time zone 'America/Guayaquil') "
        "and (c.fecha_hora_inicio at time zone 'America/Guayaquil')::date <= %s", (nombre, RANGO["hasta"])).fetchone()


def test_resumen_coincide_con_la_base(client, mateo, db):
    r = client.get("/personal/resumen", headers=mateo, params=RANGO)
    assert r.status_code == 200, r.text
    d = r.json()
    esperado = _del_barbero(db, "Mateo")
    assert d["atendidas"] == esperado["a"] and d["no_asistio"] == esperado["n"]
    assert float(d["cobrado"]) == float(esperado["t"])
    assert sum(x["atendidas"] for x in d["por_dia"]) == d["atendidas"]


def test_cada_barbero_ve_solo_lo_suyo(client, mateo, diego):
    def citas(h):
        r = client.get("/personal/resumen/citas", headers=h, params={**RANGO, "estado": "ATENDIDO"}).json()
        return {c["id_cita"] for dia in r["dias"] for c in dia["citas"]}
    assert not (citas(mateo) & citas(diego))


def test_por_defecto_es_este_mes(client, mateo):
    d = client.get("/personal/resumen", headers=mateo).json()
    assert d["desde"][8:] == "01"


def test_el_jefe_y_el_cliente_no_usan_este_resumen(client, jefe, laura):
    assert client.get("/personal/resumen", headers=jefe).status_code == 403
    assert client.get("/personal/resumen", headers=laura).status_code == 403
    assert client.get("/personal/resumen", params={"desde": "2026-02-01", "hasta": "2026-01-01"}).status_code in (401, 403)


def test_mes_pasado_solo_la_primera_semana(client, mateo, db):
    hoy = db.execute("select (now() at time zone 'America/Guayaquil')::date as h").fetchone()["h"]
    pasado = (hoy.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()
    r = client.get("/personal/resumen", headers=mateo, params={"desde": pasado, "hasta": hoy.isoformat()})
    if hoy.day <= 7:
        assert r.status_code == 200 and r.json()["mes_pasado_hasta"] == hoy.replace(day=7).isoformat()
    else:
        assert r.status_code == 422
        assert client.get("/personal/resumen", headers=mateo).json()["mes_pasado_hasta"] is None


def test_mis_citas_por_dia_con_estados_y_paginas(client, mateo, db):
    r = client.get("/personal/resumen/citas", headers=mateo, params={**RANGO, "estado": "NO_ASISTIO"})
    assert r.status_code == 200
    assert client.get("/personal/resumen/citas", headers=mateo, params={**RANGO, "estado": "XX"}).status_code == 422
    a = client.get("/personal/resumen/citas", headers=mateo, params={**RANGO, "estado": "ATENDIDO"}).json()
    assert len(a["dias"]) <= 5
    fechas = [d["fecha"] for d in a["dias"]]
    assert fechas == sorted(fechas, reverse=True)
    for d in a["dias"]:
        assert d["total"] == len(d["citas"]) and all(c["estado"] == "ATENDIDO" for c in d["citas"])
        assert float(d["monto"]) == sum(float(c["precio"]) for c in d["citas"])
