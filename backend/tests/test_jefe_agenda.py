"""Cambios de la ingeniera: el jefe ve las citas a detalle, las cancela y agenda para un cliente de mostrador
(solo servicios del catálogo, sin IA ni «personalizado»)."""
from .conftest import hora
from .test_jefe import dia_lejano

DIA = 8    # dia_lejano(8): ningún otro test lo usa (y cae dentro de los 30 días de reserva)


def agendar(client, jefe, ids_, fecha, hhmm, *, servicios=("Corte de cabello",), barbero="Mateo",
            cliente="Luis Andrade", telefono="0991234567"):
    return client.post("/jefe/citas", headers=jefe, json={
        "ids_servicio": [ids_["servicio"][s] for s in servicios], "id_empleado": ids_["barbero"][barbero],
        "inicio": hora(fecha, hhmm), "cliente": cliente, "telefono": telefono})


def test_catalogo_del_jefe_sin_ia_ni_personalizado(client, jefe, laura):
    c = client.get("/jefe/agendar/catalogo", headers=jefe).json()
    nombres = {s["nombre"] for s in c["servicios"]}
    assert {"Corte de cabello", "Barba", "Corte + barba", "Mascarilla facial"} <= nombres
    assert "Simulación de corte con IA" not in nombres and "Otro / personalizado" not in nombres
    assert c["categorias"] and all("categoria" in s for s in c["servicios"])
    assert {b["nombres"] for b in c["barberos"]} >= {"Mateo", "Diego"}
    assert client.get("/jefe/agendar/catalogo", headers=laura).status_code == 403
    # sí ve los tipos de corte del catálogo (la app muestra los de cabello)
    assert any(e["zona"] == "CABELLO" for e in c["estilos"])


def test_jefe_agenda_y_el_barbero_la_ve(client, jefe, mateo, ids):
    f = dia_lejano(DIA)
    r = agendar(client, jefe, ids, f, "09:00")
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["cliente"] == "Luis Andrade" and c["estado"] == "POR_ATENDER"
    assert c["es_para_otro"] is False and c["contacto"] == "+593991234567"
    assert c["barbero"] == "Mateo" and c["hora_inicio"] == "09:00"
    # el barbero la ve en su agenda y le llegó el aviso
    ag = client.get(f"/personal/agenda?fecha={f.isoformat()}", headers=mateo).json()
    assert any(x["id_cita"] == c["id_cita"] for x in ag["citas"])
    av = client.get("/personal/avisos", headers=mateo).json()
    assert any("Agendada por el jefe" in a["detalle"] for a in av["avisos"])


def test_el_jefe_ve_la_agenda_de_un_barbero_y_el_detalle(client, jefe, ids):
    f = dia_lejano(DIA)
    ag = client.get(f"/personal/agenda?fecha={f.isoformat()}&id_empleado={ids['barbero']['Mateo']}", headers=jefe)
    assert ag.status_code == 200
    id_cita = ag.json()["citas"][0]["id_cita"]
    assert client.get(f"/personal/citas/{id_cita}", headers=jefe).status_code == 200


def test_servicios_multiples_y_precio(client, jefe, ids):
    f = dia_lejano(DIA)
    r = agendar(client, jefe, ids, f, "10:00", servicios=("Corte de cabello", "Mascarilla facial"), cliente="Ana Ruiz")
    assert r.status_code == 201, r.text
    assert r.json()["duracion_minutos"] == 45 and len(r.json()["servicios"]) == 2


def test_no_se_agenda_en_horario_ocupado(client, jefe, ids):
    f = dia_lejano(DIA)
    r = agendar(client, jefe, ids, f, "09:00", cliente="Otro Cliente")
    assert r.status_code == 409


def test_mostrador_sin_regla_de_cita_doble(client, jefe, ids):
    # la regla "una persona / máx. 3 por cuenta" es del cliente en la app; el mostrador no se limita con ella
    f = dia_lejano(DIA)
    for barbero in ("Mateo", "Diego"):
        r = agendar(client, jefe, ids, f, "14:00", barbero=barbero, cliente="Mismo Nombre")
        assert r.status_code == 201, r.text


def test_rechazos(client, jefe, laura, mateo, ids):
    f = dia_lejano(DIA)
    # personalizado e IA no se agendan
    assert agendar(client, jefe, ids, f, "11:00", servicios=("Otro / personalizado",)).status_code == 422
    cat = client.get("/jefe/servicios", headers=jefe).json()
    sim = next(s["id_servicio"] for s in cat if s["nombre"] == "Simulación de corte con IA")
    r = client.post("/jefe/citas", headers=jefe, json={
        "ids_servicio": [sim], "id_empleado": ids["barbero"]["Mateo"], "inicio": hora(f, "11:00"),
        "cliente": "X Y", "telefono": "0991234567"})
    assert r.status_code == 422
    # teléfono inválido y permisos
    assert agendar(client, jefe, ids, f, "11:30", telefono="123").status_code == 422
    assert agendar(client, mateo, ids, f, "11:30").status_code == 403
    assert agendar(client, laura, ids, f, "11:30").status_code == 403


def test_el_jefe_cancela_pero_no_atiende(client, jefe, ids):
    f = dia_lejano(DIA)
    c = agendar(client, jefe, ids, f, "15:30", cliente="Para Cancelar").json()
    assert client.post(f"/personal/citas/{c['id_cita']}/atender", json={}, headers=jefe).status_code == 403
    assert client.post(f"/personal/citas/{c['id_cita']}/no-asistio", headers=jefe).status_code == 403
    assert client.get(f"/personal/citas/{c['id_cita']}/extras", headers=jefe).status_code == 403
    r = client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=jefe)
    assert r.status_code == 200 and r.json()["estado"] == "CANCELADA"


def test_el_cliente_mostrador_no_puede_entrar_ni_se_duplica(client, db):
    n = db.execute("select count(*) as n from cliente where correo = 'mostrador@barb.local'").fetchone()["n"]
    assert n == 1
    r = client.post("/auth/dev", json={"correo": "mostrador@barb.local"})
    assert r.status_code in (401, 403)


def test_agenda_del_dia_de_todos_los_barberos(client, jefe, ids):
    f = dia_lejano(DIA)
    r = client.get(f"/jefe/agenda?fecha={f.isoformat()}", headers=jefe)
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["fecha"] == f.isoformat() and a["es_hoy"] is False
    por = {b["nombres"]: b["citas"] for b in a["barberos"]}
    assert por["Mateo"] >= 2 and por["Diego"] >= 1
    assert {c["barbero"] for c in a["citas"]} >= {"Mateo", "Diego"}
    horas = [c["hora_inicio"] for c in a["citas"]]
    assert horas == sorted(horas)
    assert a["resumen"]["total"] == sum(por.values())
    assert client.get("/jefe/agenda", headers=jefe).status_code == 200    # hoy por defecto


def test_jefe_elige_tipo_de_corte(client, jefe, mateo, ids):
    f = dia_lejano(DIA)
    estilo = next(iter(ids["estilo"].values()))
    r = client.post("/jefe/citas", headers=jefe, json={
        "ids_servicio": [ids["servicio"]["Corte de cabello"]], "id_empleado": ids["barbero"]["Mateo"],
        "inicio": hora(f, "16:30"), "cliente": "Con Estilo", "telefono": "0991234567", "id_estilo": estilo})
    assert r.status_code == 201, r.text
    assert r.json()["estilo"] in ids["estilo"]
    # el barbero ve el tipo de corte en el detalle de su cita
    det = client.get(f"/personal/citas/{r.json()['id_cita']}", headers=mateo)
    assert det.status_code == 200 and det.json()["estilo"] == r.json()["estilo"]
    # un estilo inexistente se rechaza
    malo = client.post("/jefe/citas", headers=jefe, json={
        "ids_servicio": [ids["servicio"]["Corte de cabello"]], "id_empleado": ids["barbero"]["Mateo"],
        "inicio": hora(f, "17:00"), "cliente": "Sin Estilo", "telefono": "0991234567",
        "id_estilo": "00000000-0000-0000-0000-000000000000"})
    assert malo.status_code == 422
    # y sin estilo sigue funcionando
    assert agendar(client, jefe, ids, f, "17:00", cliente="Sin Estilo").json()["estilo"] is None


def test_jefe_cancela_una_cita_y_el_barbero_recibe_aviso(client, jefe, mateo, ids, db):
    f = dia_lejano(DIA)
    c = agendar(client, jefe, ids, f, "12:00", cliente="Aviso Cancelada").json()
    r = client.post(f"/personal/citas/{c['id_cita']}/cancelar", headers=jefe)
    assert r.status_code == 200 and r.json()["estado"] == "CANCELADA"
    # el cliente verá que la barbería canceló (no que el barbero no esté disponible)
    m = db.execute("select motivo_cancelacion from cita where id_cita = %s", (c["id_cita"],)).fetchone()
    assert m["motivo_cancelacion"].startswith("La barbería canceló")
    # el barbero recibe el aviso
    av = client.get("/personal/avisos", headers=mateo).json()["avisos"]
    assert any(a["titulo"] == "Cita cancelada por el jefe" and "Aviso Cancelada" in a["detalle"]
               and a["tipo"] == "CITA_CANCELADA" for a in av)
