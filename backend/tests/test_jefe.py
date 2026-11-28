"""Versión 3: el panel del jefe (reportes, servicios, estilos, equipo, horarios, días cerrados)."""
import base64
from datetime import datetime, timedelta

import pytest

from .conftest import ZONA, hora, iniciar_sesion, reservar
from .test_personal import mover_a_hoy

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()
JPG = base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 64).decode()


import itertools

_alias = itertools.count()


def dia_lejano(k: int):
    """Días hábiles lejanos (hoy+15…) que ningún otro test usa."""
    d = datetime.now(ZONA).date() + timedelta(days=15)
    n = -1
    while True:
        if d.weekday() < 5:
            n += 1
            if n == k:
                return d
        d += timedelta(days=1)


def hacer_barbero(client, jefe, correo, nombres="Pablo"):
    r = client.post("/jefe/equipo", json={"nombres": nombres, "apellidos": "Prueba", "correo": correo}, headers=jefe)
    assert r.status_code == 201, r.text
    return r.json()


def id_servicio(client, laura, nombre="Corte de cabello"):
    cat = client.get("/catalogo", headers=laura).json()
    return next(s["id_servicio"] for s in cat["servicios"] if s["nombre"] == nombre)


def reservar_con(client, headers, id_emp, id_srv, fecha, hhmm):
    # alias único: estas pruebas reservan muchas veces con la misma cuenta y no deben chocar entre sí
    # (una misma persona no puede tener dos citas a la vez)
    return client.post("/citas", headers=headers,
                       json={"id_servicio": id_srv, "id_empleado": id_emp, "inicio": hora(fecha, hhmm),
                             "alias_cliente": f"Prueba {next(_alias)}"})


# Permisos
@pytest.mark.parametrize("ruta", ["/jefe/reportes", "/jefe/servicios", "/jefe/estilos", "/jefe/equipo",
                                  "/jefe/dias-cerrados"])
def test_solo_el_jefe_entra(client, laura, mateo, ruta):
    assert client.get(ruta).status_code in (401, 403)
    assert client.get(ruta, headers=laura).status_code == 403
    assert client.get(ruta, headers=mateo).status_code == 403


# Reportes
def test_reporte_cuenta_solo_lo_atendido(client, db, jefe, laura, ids, fechas):
    nuevo = hacer_barbero(client, jefe, "reporte@barb.app", "Rita")
    sesion = iniciar_sesion(client, "reporte@barb.app")
    srv = id_servicio(client, laura)
    fecha = dia_lejano(0)
    r = reservar_con(client, laura, nuevo["id_empleado"], srv, fecha, "10:00")
    assert r.status_code == 201, r.text
    id_cita = r.json()["id_cita"]
    mover_a_hoy(db, id_cita, minutos_desde_ahora=-100)
    assert client.post(f"/personal/citas/{id_cita}/atender", json={"metodo_pago": "EFECTIVO"}, headers=sesion).status_code == 200

    rep = client.get("/jefe/reportes", headers=jefe).json()
    assert rep["citas"]["atendidas"] >= 1
    assert float(rep["ingresos"]) >= 0
    mio = next(b for b in rep["por_barbero"] if b["id_empleado"] == nuevo["id_empleado"])
    assert mio["atendidas"] == 1
    assert any(s["servicio"] == "Corte de cabello" for s in rep["por_servicio"])
    # un día sin ventas igual aparece (con 0): el gráfico no tiene huecos
    dias = rep["por_dia"]
    assert len(dias) == (datetime.fromisoformat(rep["hasta"]) - datetime.fromisoformat(rep["desde"])).days + 1


def test_reporte_rango_invalido(client, jefe):
    r = client.get("/jefe/reportes", headers=jefe, params={"desde": "2030-02-01", "hasta": "2030-01-01"})
    assert r.status_code == 422
    r = client.get("/jefe/reportes", headers=jefe, params={"desde": "2020-01-01", "hasta": "2030-01-01"})
    assert r.status_code == 422


# Servicios
def test_servicios_crear_editar_desactivar(client, jefe, laura):
    r = client.post("/jefe/servicios", headers=jefe, json={
        "nombre": "Perfilado", "duracion_minutos": 20, "precio": "5.50", "incluye_barba": True})
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["activo"] and float(s["precio"]) == 5.5
    assert client.post("/jefe/servicios", headers=jefe, json={
        "nombre": "Perfilado", "duracion_minutos": 20, "precio": "5", "incluye_barba": True}).status_code == 409
    # Sin marcar zona también es válido: el cliente ya elige los servicios que quiera, sueltos o en combo.
    assert client.post("/jefe/servicios", headers=jefe, json={"precio": "5", "nombre": "Sin duración"}).status_code == 422
    r2 = client.post("/jefe/servicios", headers=jefe, json={"nombre": "Mascarilla", "duracion_minutos": 20, "precio": "5"})
    assert r2.status_code == 201
    client.patch(f"/jefe/servicios/{r2.json()['id_servicio']}", headers=jefe, json={"activo": False})

    r = client.patch(f"/jefe/servicios/{s['id_servicio']}", headers=jefe, json={"precio": "6.00", "duracion_minutos": 25})
    assert r.status_code == 200 and float(r.json()["precio"]) == 6 and r.json()["duracion_minutos"] == 25

    cat = client.get("/catalogo", headers=laura).json()
    assert any(x["nombre"] == "Perfilado" for x in cat["servicios"])
    r = client.patch(f"/jefe/servicios/{s['id_servicio']}", headers=jefe, json={"activo": False})
    assert r.status_code == 200 and not r.json()["activo"]
    cat = client.get("/catalogo", headers=laura).json()
    assert not any(x["nombre"] == "Perfilado" for x in cat["servicios"])
    assert any(x["nombre"] == "Perfilado" for x in client.get("/jefe/servicios", headers=jefe).json())


def test_servicio_personalizado_no_cambia_precio(client, jefe):
    otro = next(s for s in client.get("/jefe/servicios", headers=jefe).json() if s["personalizado"])
    r = client.patch(f"/jefe/servicios/{otro['id_servicio']}", headers=jefe, json={"precio": "9"})
    assert r.status_code == 422
    r = client.patch(f"/jefe/servicios/{otro['id_servicio']}", headers=jefe, json={"duracion_minutos": 45})
    assert r.status_code == 200
    client.patch(f"/jefe/servicios/{otro['id_servicio']}", headers=jefe, json={"duracion_minutos": otro["duracion_minutos"]})


def test_servicio_inexistente(client, jefe):
    assert client.patch("/jefe/servicios/00000000-0000-0000-0000-000000000000", headers=jefe,
                        json={"precio": "1"}).status_code == 404


# Estilos y fotos
def test_estilo_con_foto(client, jefe, laura, mateo):
    r = client.post("/jefe/estilos", headers=jefe, json={"nombre": "Fade alto", "zona": "CABELLO"})
    assert r.status_code == 201, r.text
    e = r.json()
    assert not e["tiene_imagen"] and e["imagen_url"] is None
    assert client.post("/jefe/estilos", headers=jefe, json={"nombre": "Fade alto", "zona": "CABELLO"}).status_code == 409

    # firma falsa: dice PNG pero no lo es
    assert client.put(f"/jefe/estilos/{e['id_estilo']}/imagen", headers=jefe,
                      json={"tipo": "image/png", "datos_base64": JPG}).status_code == 422
    assert client.put(f"/jefe/estilos/{e['id_estilo']}/imagen", headers=jefe,
                      json={"tipo": "image/png", "datos_base64": "###"}).status_code == 422
    grande = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 600_000).decode()
    assert client.put(f"/jefe/estilos/{e['id_estilo']}/imagen", headers=jefe,
                      json={"tipo": "image/png", "datos_base64": grande}).status_code in (413, 422)

    r = client.put(f"/jefe/estilos/{e['id_estilo']}/imagen", headers=jefe, json={"tipo": "image/png", "datos_base64": PNG})
    assert r.status_code == 200 and r.json()["tiene_imagen"]
    url = r.json()["imagen_url"]
    assert url.startswith(f"/estilos/{e['id_estilo']}/imagen")

    # el cliente la ve en el catálogo y la descarga sin necesidad de cabeceras especiales
    cat = client.get("/catalogo", headers=laura).json()
    est = next(x for x in cat["estilos"] if x["id_estilo"] == e["id_estilo"])
    assert est["imagen_url"] == url
    img = client.get(url)
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert img.content.startswith(b"\x89PNG")

    r = client.delete(f"/jefe/estilos/{e['id_estilo']}/imagen", headers=jefe)
    assert r.status_code == 200 and not r.json()["tiene_imagen"]
    assert client.get(url).status_code == 404

    # desactivar lo saca del catálogo del cliente
    client.patch(f"/jefe/estilos/{e['id_estilo']}", headers=jefe, json={"activo": False})
    cat = client.get("/catalogo", headers=laura).json()
    assert not any(x["id_estilo"] == e["id_estilo"] for x in cat["estilos"])


def test_barbero_no_sube_fotos(client, mateo):
    assert client.post("/jefe/estilos", headers=mateo, json={"nombre": "X1", "zona": "CABELLO"}).status_code == 403


# Equipo
def test_equipo_crear_y_editar(client, jefe):
    b = hacer_barbero(client, jefe, "nuevo1@barb.app", "Nico")
    assert b["activo"] and b["dias_trabaja"] == [1, 2, 3, 4, 5] and b["citas_pendientes"] == 0
    dup = client.post("/jefe/equipo", headers=jefe,
                      json={"nombres": "Otro", "apellidos": "Mas", "correo": "NUEVO1@barb.app"})
    assert dup.status_code == 409
    assert client.post("/jefe/equipo", headers=jefe,
                       json={"nombres": "Otro", "apellidos": "Mas", "correo": "no-es-correo"}).status_code == 422
    r = client.patch(f"/jefe/equipo/{b['id_empleado']}", headers=jefe, json={"nombres": "Nicolás"})
    assert r.status_code == 200 and r.json()["nombres"] == "Nicolás"
    # el nuevo barbero ya puede entrar con su Google y cae en rol barbero
    s = iniciar_sesion(client, "nuevo1@barb.app")
    assert client.get("/personal/yo", headers=s).json()["rol"] == "BARBERO"


def test_no_se_toca_al_jefe_por_la_ruta_de_equipo(client, jefe, db):
    id_jefe = db.execute("select id_empleado from empleado where rol = 'JEFE' limit 1").fetchone()["id_empleado"]
    assert client.patch(f"/jefe/equipo/{id_jefe}", headers=jefe, json={"nombres": "Xavier"}).status_code == 404
    assert client.post(f"/jefe/equipo/{id_jefe}/desactivar", headers=jefe, json={}).status_code == 404


def test_desactivar_barbero_pide_confirmar_y_avisa(client, db, jefe, laura, otro):
    b = hacer_barbero(client, jefe, "se_va@barb.app", "Sergio")
    sesion = iniciar_sesion(client, "se_va@barb.app")
    srv = id_servicio(client, laura)
    f = dia_lejano(1)
    c1 = reservar_con(client, laura, b["id_empleado"], srv, f, "10:00").json()
    c2 = reservar_con(client, otro, b["id_empleado"], srv, f, "11:00").json()

    pend = client.get(f"/jefe/equipo/{b['id_empleado']}/pendientes", headers=jefe).json()
    assert {p["id_cita"] for p in pend} == {c1["id_cita"], c2["id_cita"]}

    # sin confirmar, no pasa nada
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/desactivar", headers=jefe, json={})
    assert r.status_code == 409
    assert client.get(f"/citas/{c1['id_cita']}", headers=laura).json()["estado"] == "POR_ATENDER"

    r = client.post(f"/jefe/equipo/{b['id_empleado']}/desactivar", headers=jefe, json={"cancelar_citas": True})
    assert r.status_code == 200 and r.json()["canceladas"] == 2

    c = client.get(f"/citas/{c1['id_cita']}", headers=laura).json()
    assert c["estado"] == "CANCELADA" and c["cancelada_por"] == "EMPLEADO"
    assert c["motivo_cancelacion"] == "El barbero ya no está disponible. Elige otro barbero y otro horario."

    # el cliente recibe el aviso con los datos para reagendar; el barbero ya no está disponible
    av = [a for a in client.get("/citas/avisos", headers=laura).json() if a["id_cita"] == c1["id_cita"]]
    assert av and av[0]["barbero_disponible"] is False and av[0]["id_servicio"] == srv
    assert av[0]["id_empleado"] == b["id_empleado"]

    # no sale en el catálogo, no se puede reservar, y su sesión deja de valer
    cat = client.get("/catalogo", headers=laura).json()
    assert not any(x["id_empleado"] == b["id_empleado"] for x in cat["barberos"])
    assert reservar_con(client, laura, b["id_empleado"], srv, f, "15:00").status_code == 422
    assert client.get("/personal/agenda", headers=sesion).status_code == 401
    # historial y auditoría quedaron escritos
    assert db.execute("select count(*) n from historial_cita where id_cita = %s and tipo_evento = 'CANCELACION'",
                      (c1["id_cita"],)).fetchone()["n"] == 1
    assert db.execute("select count(*) n from auditoria where tipo_accion = 'BARBERO_DESACTIVADO' and id_registro_afectado = %s",
                      (b["id_empleado"],)).fetchone()["n"] == 1

    # se puede reactivar
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/reactivar", headers=jefe)
    assert r.status_code == 200 and r.json()["activo"]
    assert client.post(f"/jefe/equipo/{b['id_empleado']}/reactivar", headers=jefe).status_code == 409


def test_desactivar_sin_citas_no_pide_confirmacion(client, jefe):
    b = hacer_barbero(client, jefe, "libre@barb.app", "Leo")
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/desactivar", headers=jefe, json={})
    assert r.status_code == 200 and r.json()["canceladas"] == 0


# Horarios
def test_horario_ver_y_cambiar_sin_afectar(client, jefe):
    b = hacer_barbero(client, jefe, "horario1@barb.app", "Hugo")
    h = client.get(f"/jefe/equipo/{b['id_empleado']}/horario", headers=jefe).json()
    assert [d["dia_semana"] for d in h["dias"]] == [1, 2, 3, 4, 5] and h["dias"][0]["hora_inicio"] == "09:00"
    nuevo = [{"dia_semana": d, "hora_inicio": "10:00", "hora_fin": "16:00"} for d in (2, 4, 6)]
    r = client.put(f"/jefe/equipo/{b['id_empleado']}/horario", headers=jefe, json={"dias": nuevo})
    assert r.status_code == 200 and r.json()["canceladas"] == 0
    h = client.get(f"/jefe/equipo/{b['id_empleado']}/horario", headers=jefe).json()
    assert [d["dia_semana"] for d in h["dias"]] == [2, 4, 6]


@pytest.mark.parametrize("dias", [
    [{"dia_semana": 1, "hora_inicio": "12:00", "hora_fin": "10:00"}],
    [{"dia_semana": 1, "hora_inicio": "09:00", "hora_fin": "12:00"}, {"dia_semana": 1, "hora_inicio": "13:00", "hora_fin": "17:00"}],
    [{"dia_semana": 8, "hora_inicio": "09:00", "hora_fin": "12:00"}],
    [{"dia_semana": 1, "hora_inicio": "25:00", "hora_fin": "26:00"}],
])
def test_horario_invalido(client, jefe, dias):
    b = hacer_barbero(client, jefe, f"hinv{abs(hash(str(dias)))}@barb.app", "Ivo")
    assert client.put(f"/jefe/equipo/{b['id_empleado']}/horario", headers=jefe, json={"dias": dias}).status_code == 422


def test_horario_que_deja_citas_fuera(client, jefe, laura):
    b = hacer_barbero(client, jefe, "horario2@barb.app", "Hector")
    srv = id_servicio(client, laura)
    f = dia_lejano(2)
    dentro = reservar_con(client, laura, b["id_empleado"], srv, f, "10:00").json()
    fuera = reservar_con(client, laura, b["id_empleado"], srv, f, "16:00").json()
    # nuevo horario: ese día solo hasta las 12
    nuevo = [{"dia_semana": f.isoweekday(), "hora_inicio": "09:00", "hora_fin": "12:00"}]

    r = client.post(f"/jefe/equipo/{b['id_empleado']}/horario/afectadas", headers=jefe, json={"dias": nuevo})
    assert [a["id_cita"] for a in r.json()] == [fuera["id_cita"]]

    r = client.put(f"/jefe/equipo/{b['id_empleado']}/horario", headers=jefe, json={"dias": nuevo})
    assert r.status_code == 409
    assert len(client.get(f"/jefe/equipo/{b['id_empleado']}/horario", headers=jefe).json()["dias"]) == 5   # no cambió

    r = client.put(f"/jefe/equipo/{b['id_empleado']}/horario", headers=jefe,
                   json={"dias": nuevo, "cancelar_afectadas": True})
    assert r.status_code == 200 and r.json()["canceladas"] == 1
    assert client.get(f"/citas/{fuera['id_cita']}", headers=laura).json()["estado"] == "CANCELADA"
    assert client.get(f"/citas/{dentro['id_cita']}", headers=laura).json()["estado"] == "POR_ATENDER"


# Días libres de un barbero
def test_dia_libre_de_un_barbero(client, jefe, laura, db):
    b = hacer_barbero(client, jefe, "libre1@barb.app", "Lalo")
    srv = id_servicio(client, laura)
    f = dia_lejano(3)
    c = reservar_con(client, laura, b["id_empleado"], srv, f, "10:00").json()

    q = {"fecha": f.isoformat()}
    assert [a["id_cita"] for a in client.get(f"/jefe/equipo/{b['id_empleado']}/dias-libres/afectadas",
                                             headers=jefe, params=q).json()] == [c["id_cita"]]
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/dias-libres", headers=jefe, json={"fecha": f.isoformat()})
    assert r.status_code == 409
    r = client.post(f"/jefe/equipo/{b['id_empleado']}/dias-libres", headers=jefe,
                    json={"fecha": f.isoformat(), "motivo": "Vacaciones", "cancelar_afectadas": True})
    assert r.status_code == 201 and r.json()["canceladas"] == 1
    assert client.get(f"/citas/{c['id_cita']}", headers=laura).json()["motivo_cancelacion"] == \
        "Tu barbero no estará disponible ese día. Elige otro barbero u otro horario."

    # el catálogo lo publica para que la app muestre "Barbero no disponible"
    cat = client.get("/catalogo", headers=laura).json()
    mio = next(x for x in cat["barberos"] if x["id_empleado"] == b["id_empleado"])
    assert f.isoformat() in mio["dias_libres"]
    # ese día no ofrece horarios y reservar falla
    disp = client.get("/disponibilidad", headers=laura,
                      params={"id_empleado": b["id_empleado"], "id_servicio": srv, "fecha": f.isoformat()}).json()
    assert not any(h["disponible"] for h in disp["horarios"])
    assert reservar_con(client, laura, b["id_empleado"], srv, f, "11:00").status_code == 409
    # otro barbero del equipo sí atiende ese día
    assert reservar(client, laura, {"servicio": {"Corte de cabello": srv},
                                    "barbero": {"Diego": client.get("/catalogo", headers=laura).json()["barberos"][0]["id_empleado"]}},
                    f, "12:00", barbero="Diego").status_code in (201, 409)

    assert client.post(f"/jefe/equipo/{b['id_empleado']}/dias-libres", headers=jefe,
                       json={"fecha": f.isoformat()}).status_code == 409           # ya estaba
    h = client.get(f"/jefe/equipo/{b['id_empleado']}/horario", headers=jefe).json()
    assert [d["fecha"] for d in h["dias_libres"]] == [f.isoformat()]

    assert client.delete(f"/jefe/equipo/{b['id_empleado']}/dias-libres/{f.isoformat()}", headers=jefe).status_code == 204
    assert client.delete(f"/jefe/equipo/{b['id_empleado']}/dias-libres/{f.isoformat()}", headers=jefe).status_code == 404
    assert reservar_con(client, laura, b["id_empleado"], srv, f, "11:00").status_code == 201


def test_dia_libre_en_el_pasado(client, jefe):
    b = hacer_barbero(client, jefe, "libre2@barb.app", "Lino")
    ayer = (datetime.now(ZONA).date() - timedelta(days=1)).isoformat()
    assert client.post(f"/jefe/equipo/{b['id_empleado']}/dias-libres", headers=jefe,
                       json={"fecha": ayer}).status_code == 422


# Días cerrados
def test_cerrar_un_dia_de_toda_la_barberia(client, jefe, laura, otro):
    b = hacer_barbero(client, jefe, "cierre1@barb.app", "Cesar")
    srv = id_servicio(client, laura)
    f = dia_lejano(4)
    c = reservar_con(client, laura, b["id_empleado"], srv, f, "10:00").json()

    assert [a["id_cita"] for a in client.get("/jefe/dias-cerrados/afectadas", headers=jefe,
                                             params={"fecha": f.isoformat()}).json()
            if a["id_cita"] == c["id_cita"]] == [c["id_cita"]]
    assert client.post("/jefe/dias-cerrados", headers=jefe, json={"fecha": f.isoformat()}).status_code == 409
    r = client.post("/jefe/dias-cerrados", headers=jefe,
                    json={"fecha": f.isoformat(), "motivo": "Mantenimiento", "cancelar_afectadas": True})
    assert r.status_code == 201 and r.json()["canceladas"] >= 1
    cita = client.get(f"/citas/{c['id_cita']}", headers=laura).json()
    assert cita["estado"] == "CANCELADA" and cita["motivo_cancelacion"] == \
        "La barbería no atenderá ese día. Elige otro día."

    assert f.isoformat() in client.get("/catalogo", headers=laura).json()["dias_no_laborables"]
    assert f.isoformat() in [d["fecha"] for d in client.get("/jefe/dias-cerrados", headers=jefe).json()]
    assert reservar_con(client, otro, b["id_empleado"], srv, f, "11:00").status_code == 409
    assert client.post("/jefe/dias-cerrados", headers=jefe, json={"fecha": f.isoformat()}).status_code == 409

    assert client.delete(f"/jefe/dias-cerrados/{f.isoformat()}", headers=jefe).status_code == 204
    assert client.delete(f"/jefe/dias-cerrados/{f.isoformat()}", headers=jefe).status_code == 404
    assert reservar_con(client, otro, b["id_empleado"], srv, f, "11:00").status_code == 201


def test_cerrar_dia_pasado(client, jefe):
    ayer = (datetime.now(ZONA).date() - timedelta(days=1)).isoformat()
    assert client.post("/jefe/dias-cerrados", headers=jefe, json={"fecha": ayer}).status_code == 422


def test_barbero_no_cierra_dias(client, mateo):
    assert client.post("/jefe/dias-cerrados", headers=mateo, json={"fecha": dia_lejano(5).isoformat()}).status_code == 403


# Varios
def test_hoy_y_foto_en_la_cita_del_barbero(client, db, jefe, laura, mateo):
    hoy = client.get("/jefe/hoy", headers=jefe).json()["hoy"]
    assert hoy == datetime.now(ZONA).date().isoformat()
    assert client.get("/jefe/hoy", headers=laura).status_code == 403

    e = client.post("/jefe/estilos", headers=jefe, json={"nombre": "Con foto", "zona": "CABELLO"}).json()
    client.put(f"/jefe/estilos/{e['id_estilo']}/imagen", headers=jefe, json={"tipo": "image/jpeg", "datos_base64": JPG})
    srv = id_servicio(client, laura)
    cat = client.get("/catalogo", headers=laura).json()
    mateo_id = next(b["id_empleado"] for b in cat["barberos"] if b["nombres"] == "Mateo")
    f = dia_lejano(6)
    r = client.post("/citas", headers=laura, json={"id_servicio": srv, "id_empleado": mateo_id,
                                                   "inicio": hora(f, "12:00"), "id_estilo": e["id_estilo"]})
    assert r.status_code == 201, r.text
    d = client.get(f"/personal/citas/{r.json()['id_cita']}", headers=mateo).json()
    assert d["estilo"] == "Con foto" and d["estilo_imagen_url"].startswith(f"/estilos/{e['id_estilo']}/imagen")
    assert client.get(d["estilo_imagen_url"]).status_code == 200


# Reportes por barbero (cambio 1)
def test_reporte_filtra_por_barbero_y_el_ranking_trae_a_todos(client, jefe, ids):
    todos = client.get("/jefe/reportes", headers=jefe).json()
    assert todos["id_empleado"] is None and todos["barbero"] is None
    mateo_id = ids["barbero"]["Mateo"]
    uno = client.get("/jefe/reportes", headers=jefe, params={"id_empleado": mateo_id}).json()
    assert uno["id_empleado"] == mateo_id and uno["barbero"] == "Mateo"
    # el ranking sigue trayendo a todos los barberos activos (sirve para "#1 de N" y para comparar)
    assert {b["id_empleado"] for b in uno["por_barbero"]} == {b["id_empleado"] for b in todos["por_barbero"]}
    assert len(uno["por_barbero"]) >= 2
    # los totales del filtro son los de ese barbero en el ranking
    fila = next(b for b in uno["por_barbero"] if b["id_empleado"] == mateo_id)
    assert uno["citas"]["atendidas"] == fila["atendidas"] and float(uno["ingresos"]) == float(fila["ingresos"])
    assert all(k in fila for k in ("canceladas", "ticket_promedio"))
    # el ranking viene ordenado por ingresos (mayor primero)
    ing = [float(b["ingresos"]) for b in todos["por_barbero"]]
    assert ing == sorted(ing, reverse=True)


def test_reporte_un_barbero_ajeno_o_inexistente(client, jefe):
    r = client.get("/jefe/reportes", headers=jefe, params={"id_empleado": "00000000-0000-0000-0000-000000000000"})
    assert r.status_code == 404


def test_reporte_por_hora_y_dias_laborables(client, db, jefe, laura, ids):
    nuevo = hacer_barbero(client, jefe, "porhora@barb.app", "Hora")
    sesion = iniciar_sesion(client, "porhora@barb.app")
    srv = id_servicio(client, laura)
    r = reservar_con(client, laura, nuevo["id_empleado"], srv, dia_lejano(7), "10:00")
    assert r.status_code == 201, r.text
    mover_a_hoy(db, r.json()["id_cita"], minutos_desde_ahora=-100)
    assert client.post(f"/personal/citas/{r.json()['id_cita']}/atender", json={"metodo_pago": "EFECTIVO"}, headers=sesion).status_code == 200
    rep = client.get("/jefe/reportes", headers=jefe, params={"id_empleado": nuevo["id_empleado"]}).json()
    assert sum(h["atendidas"] for h in rep["por_hora"]) == 1 and rep["citas"]["atendidas"] == 1
    assert all(0 <= h["hora"] <= 23 for h in rep["por_hora"])
    hoy = next(d for d in rep["por_dia"] if d["atendidas"] == 1)
    assert hoy["laborable"] is True               # un día con ventas nunca sale como "no laborable"
    assert any(d["laborable"] is False for d in client.get("/jefe/reportes", headers=jefe, params={
        "desde": (datetime.now(ZONA).date() - timedelta(days=13)).isoformat()}).json()["por_dia"])  # fines de semana


def test_reporte_citas_del_barbero(client, jefe, ids):
    mateo_id = ids["barbero"]["Mateo"]
    rango = {"desde": (datetime.now(ZONA).date() - timedelta(days=300)).isoformat(),
             "hasta": (datetime.now(ZONA).date() + timedelta(days=60)).isoformat()}
    todas = client.get("/jefe/reportes/citas", headers=jefe, params=rango).json()
    suyas = client.get("/jefe/reportes/citas", headers=jefe, params={**rango, "id_empleado": mateo_id}).json()
    assert suyas and len(suyas) <= len(todas) and all(c["barbero"] == "Mateo" for c in suyas)
    assert {"id_cita", "fecha", "hora_inicio", "cliente", "servicio", "estado", "precio"} <= set(suyas[0])
    assert client.get("/jefe/reportes/citas", headers={}).status_code in (401, 403)
