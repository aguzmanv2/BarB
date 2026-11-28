"""Versión 3.2: varios servicios por cita, combos y su administración por el jefe."""
from .conftest import hora


def _cuerpo(ids, fecha, hhmm, nombres, barbero="Diego", **extra):
    return {"ids_servicio": [ids["servicio"][n] for n in nombres], "id_empleado": ids["barbero"][barbero],
            "inicio": hora(fecha, hhmm), **extra}


def test_varios_servicios_suman_duracion_y_precio(client, laura, ids, fechas):
    r = client.post("/citas", headers=laura, json=_cuerpo(ids, fechas[10], "09:00", ["Corte de cabello", "Barba"]))
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["duracion_minutos"] == 50 and float(c["precio"]) == 10
    assert [s["nombre"] for s in c["servicios"]] == ["Corte de cabello", "Barba"]
    assert c["servicio"] == "Corte de cabello + Barba" and c["hora_fin"] == "09:50"


def test_combo_ahorro_en_catalogo(client, laura):
    serv = {s["nombre"]: s for s in client.get("/catalogo", headers=laura).json()["servicios"]}
    combo = serv["Corte + barba"]
    assert combo["combo"] is True and len(combo["incluye"]) == 2
    suelto = float(serv["Corte de cabello"]["precio"]) + float(serv["Barba"]["precio"])
    assert float(combo["ahorro"]) == suelto - float(combo["precio"])


def test_linea_de_combo_trae_lo_que_incluye(client, laura, diego, ids, fechas):
    r = client.post("/citas", headers=laura, json=_cuerpo(ids, fechas[12], "09:00", ["Corte + barba"]))
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["servicios"][0]["incluye"] == ["Barba", "Corte de cabello"]
    # El barbero ve lo mismo en su agenda; un servicio suelto no trae desglose.
    ag = client.get("/personal/agenda", headers=diego, params={"fecha": fechas[12].isoformat()}).json()
    mia = next(x for x in ag["citas"] if x["id_cita"] == c["id_cita"])
    assert mia["servicios"][0]["incluye"] == ["Barba", "Corte de cabello"]
    suelta = client.post("/citas", headers=laura, json=_cuerpo(ids, fechas[12], "10:30", ["Barba"]))
    assert suelta.status_code == 201, suelta.text
    assert suelta.json()["servicios"][0]["incluye"] == []


def test_combo_no_se_mezcla_con_sus_componentes(client, laura, ids, fechas):
    r = client.post("/citas", headers=laura, json=_cuerpo(ids, fechas[10], "11:00", ["Corte + barba", "Barba"]))
    assert r.status_code == 422


def test_personalizado_es_exclusivo_y_sin_repetidos(client, laura, ids, fechas):
    r = client.post("/citas", headers=laura, json=_cuerpo(
        ids, fechas[10], "11:00", ["Otro / personalizado", "Barba"], nota="algo especial"))
    assert r.status_code == 422
    r = client.post("/citas", headers=laura, json=_cuerpo(ids, fechas[10], "11:00", ["Barba", "Barba"]))
    assert r.status_code == 422


def test_disponibilidad_con_varios_servicios(client, laura, ids, fechas):
    base = {"id_empleado": ids["barbero"]["Diego"], "fecha": fechas[10].isoformat()}
    uno = client.get("/disponibilidad", headers=laura, params={**base, "id_servicio": ids["servicio"]["Barba"]})
    dos = client.get("/disponibilidad", headers=laura, params={
        **base, "ids_servicio": [ids["servicio"]["Corte de cabello"], ids["servicio"]["Barba"]]})
    assert uno.status_code == 200 and dos.status_code == 200, dos.text
    assert len(dos.json()) <= len(uno.json())


def test_reprogramar_conserva_los_servicios(client, laura, ids, fechas):
    c = client.post("/citas", headers=laura, json=_cuerpo(ids, fechas[11], "09:00", ["Corte de cabello", "Barba"],
                                                             alias_cliente="Prueba V")).json()
    r = client.post(f"/citas/{c['id_cita']}/reprogramar", headers=laura, json={"inicio": hora(fechas[11], "14:00")})
    assert r.status_code == 200, r.text
    assert [s["nombre"] for s in r.json()["servicios"]] == ["Corte de cabello", "Barba"]
    assert r.json()["duracion_minutos"] == 50


def test_jefe_crea_edita_combo(client, jefe, laura, ids):
    corte, barba = ids["servicio"]["Corte de cabello"], ids["servicio"]["Barba"]
    assert client.post("/jefe/servicios", headers=jefe, json={
        "nombre": "Combo solo", "precio": "5", "combo_de": [corte]}).status_code == 422
    r = client.post("/jefe/servicios", headers=jefe, json={"nombre": "Combo fiesta", "precio": "9", "combo_de": [corte, barba]})
    assert r.status_code == 201, r.text
    nuevo = r.json()
    assert nuevo["combo"] and nuevo["duracion_minutos"] == 50 and sorted(map(str, nuevo["incluye"])) == sorted([corte, barba])
    assert client.patch(f"/jefe/servicios/{nuevo['id_servicio']}", headers=jefe, json={"duracion_minutos": 10}).status_code == 422
    r = client.patch(f"/jefe/servicios/{nuevo['id_servicio']}", headers=jefe, json={"precio": "8.50"})
    assert r.status_code == 200 and float(r.json()["precio"]) == 8.5
    cat = {s["nombre"]: s for s in client.get("/catalogo", headers=laura).json()["servicios"]}
    assert float(cat["Combo fiesta"]["ahorro"]) == 1.5
    client.patch(f"/jefe/servicios/{nuevo['id_servicio']}", headers=jefe, json={"activo": False})


def test_combo_sigue_la_duracion_de_sus_componentes(client, jefe):
    r = client.post("/jefe/servicios", headers=jefe, json={"nombre": "Ceja", "duracion_minutos": 10, "precio": "2"}).json()
    s2 = client.post("/jefe/servicios", headers=jefe, json={"nombre": "Mascara", "duracion_minutos": 15, "precio": "3"}).json()
    combo = client.post("/jefe/servicios", headers=jefe, json={
        "nombre": "Combo facial", "precio": "4", "combo_de": [r["id_servicio"], s2["id_servicio"]]}).json()
    assert combo["duracion_minutos"] == 25
    client.patch(f"/jefe/servicios/{s2['id_servicio']}", headers=jefe, json={"duracion_minutos": 30})
    lista = {s["nombre"]: s for s in client.get("/jefe/servicios", headers=jefe).json()}
    assert lista["Combo facial"]["duracion_minutos"] == 40
    for s in (combo, r, s2):
        client.patch(f"/jefe/servicios/{s['id_servicio']}", headers=jefe, json={"activo": False})
