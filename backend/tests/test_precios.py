"""Versión 3.3: precios referenciales (rango mín–máx). Los reportes usan el promedio."""
from decimal import Decimal

from .conftest import hora


def _serv(client, headers):
    return {s["nombre"]: s for s in client.get("/catalogo", headers=headers).json()["servicios"]}


def test_catalogo_trae_rango_y_promedio(client, laura):
    corte = _serv(client, laura)["Corte de cabello"]
    assert (Decimal(corte["precio_min"]), Decimal(corte["precio_max"])) == (Decimal("5.00"), Decimal("7.00"))
    assert Decimal(corte["precio"]) == Decimal("6.00")          # promedio del rango


def test_cita_guarda_el_rango_y_suma_varios_servicios(client, laura, ids, fechas):
    r = client.post("/citas", headers=laura, json={
        "ids_servicio": [ids["servicio"]["Corte de cabello"], ids["servicio"]["Barba"]],
        "id_empleado": ids["barbero"]["Diego"], "inicio": hora(fechas[8], "15:00")})
    assert r.status_code == 201, r.text
    c = r.json()
    assert (Decimal(c["precio_min"]), Decimal(c["precio_max"]), Decimal(c["precio"])) == (
        Decimal("8.00"), Decimal("12.00"), Decimal("10.00"))
    assert {(s["nombre"], Decimal(s["precio_min"]), Decimal(s["precio_max"])) for s in c["servicios"]} == {
        ("Corte de cabello", Decimal("5.00"), Decimal("7.00")), ("Barba", Decimal("3.00"), Decimal("5.00"))}


def test_cita_vieja_conserva_su_rango_si_el_jefe_lo_cambia(client, laura, jefe, ids, fechas, db):
    r = client.post("/citas", headers=laura, json={
        "id_servicio": ids["servicio"]["Barba"], "id_empleado": ids["barbero"]["Diego"],
        "inicio": hora(fechas[8], "17:00")})
    assert r.status_code == 201, r.text
    id_cita = r.json()["id_cita"]
    try:
        r2 = client.patch(f"/jefe/servicios/{ids['servicio']['Barba']}", headers=jefe,
                          json={"precio_min": "4", "precio_max": "8"})
        assert r2.status_code == 200 and Decimal(r2.json()["precio"]) == Decimal("6.00")
        vista = client.get(f"/citas/{id_cita}", headers=laura).json()
        assert (Decimal(vista["precio_min"]), Decimal(vista["precio_max"])) == (Decimal("3.00"), Decimal("5.00"))
    finally:
        db.execute("update servicio set precio_min = 3.00, precio_max = 5.00 where nombre = 'Barba'")


def test_jefe_crea_servicio_con_rango(client, jefe):
    r = client.post("/jefe/servicios", headers=jefe, json={
        "nombre": "Degradado artístico", "duracion_minutos": 40, "precio_min": "8", "precio_max": "12"})
    assert r.status_code == 201, r.text
    s = r.json()
    assert (Decimal(s["precio_min"]), Decimal(s["precio_max"]), Decimal(s["precio"])) == (
        Decimal("8.00"), Decimal("12.00"), Decimal("10.00"))
    client.patch(f"/jefe/servicios/{s['id_servicio']}", headers=jefe, json={"activo": False})


def test_rango_invalido_se_rechaza(client, jefe):
    base = {"nombre": "Rango malo", "duracion_minutos": 20}
    assert client.post("/jefe/servicios", headers=jefe, json={**base, "precio_min": "9", "precio_max": "5"}).status_code == 422
    assert client.post("/jefe/servicios", headers=jefe, json={**base, "precio_min": "5"}).status_code == 422
    assert client.post("/jefe/servicios", headers=jefe, json=base).status_code == 422


def test_editar_un_solo_extremo_se_valida_contra_el_otro(client, jefe, ids):
    id_corte = ids["servicio"]["Corte de cabello"]              # 5 – 7
    r = client.patch(f"/jefe/servicios/{id_corte}", headers=jefe, json={"precio_min": "9"})
    assert r.status_code == 422
    r = client.patch(f"/jefe/servicios/{id_corte}", headers=jefe, json={"precio_max": "3"})
    assert r.status_code == 422
    r = client.patch(f"/jefe/servicios/{id_corte}", headers=jefe, json={"precio_max": "7"})
    assert r.status_code == 200 and Decimal(r.json()["precio_min"]) == Decimal("5.00")


def test_reporte_usa_el_promedio_del_rango(client, jefe, laura, diego, ids, fechas, db):
    r = client.post("/citas", headers=laura, json={
        "id_servicio": ids["servicio"]["Corte de cabello"], "id_empleado": ids["barbero"]["Diego"],
        "inicio": hora(fechas[8], "17:30")})
    assert r.status_code == 201, r.text
    c = r.json()
    assert Decimal(c["precio"]) == Decimal("6.00")              # lo que sumarán los reportes
    fila = db.execute("select precio_final from cita where id_cita = %s", (c["id_cita"],)).fetchone()
    assert fila["precio_final"] == Decimal("6.00")
