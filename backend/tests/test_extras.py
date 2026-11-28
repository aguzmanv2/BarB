"""Versión 3.5: el barbero agrega servicios extra, cobra dentro del rango sumado y genera Estilo IA."""
from decimal import Decimal

import pytest

from .conftest import iniciar_sesion


# Preparación
@pytest.fixture(scope="module")
def ana(client, jefe, db):
    """Barbera de prueba con horario de 00:00 a 23:59 todos los días (así 'hoy' siempre cae en su jornada)."""
    r = client.post("/jefe/equipo", headers=jefe,
                    json={"nombres": "Ana", "apellidos": "Extras", "correo": "ana.extras@barb.app"})
    assert r.status_code == 201, r.text
    id_emp = r.json()["id_empleado"]
    dias = [{"dia_semana": d, "hora_inicio": "00:00", "hora_fin": "23:59"} for d in range(1, 8)]
    assert client.put(f"/jefe/equipo/{id_emp}/horario", headers=jefe, json={"dias": dias}).status_code == 200
    yield {"id": id_emp, "h": iniciar_sesion(client, "ana.extras@barb.app")}
    db.execute("update empleado set activo = false where id_empleado = %s", (id_emp,))


@pytest.fixture(autouse=True)
def libera_la_agenda_de_ana(db, ana):
    """Cada prueba arranca con la agenda de Ana libre (las citas por atender que dejó la anterior se cancelan)."""
    yield
    db.execute("update cita set estado = 'CANCELADA', cancelada_por = 'SISTEMA' "
               "where id_empleado = %s and estado = 'POR_ATENDER'", (ana["id"],))


def cita_en_db(db, id_emp, minutos, servicios=("Corte + barba",), correo="laura@ejemplo.com", dias=0):
    """Inserta una cita por POR_ATENDER para ese barbero, que empieza `minutos` desde ahora (puede ser negativo)."""
    cli = db.execute("select id_cliente from cliente where correo = %s", (correo,)).fetchone()["id_cliente"]
    bar = db.execute("select id_barberia from barberia limit 1").fetchone()["id_barberia"]
    filas = {f["nombre"]: f for f in db.execute(
        "select * from servicio where nombre = any(%s)", (list(servicios),)).fetchall()}
    lista = [filas[n] for n in servicios]
    dur = sum(x["duracion_minutos"] for x in lista)
    precio = sum(x["precio_actual"] for x in lista)
    c = db.execute(
        """insert into cita (id_barberia, id_cliente, telefono_contacto, id_empleado, id_servicio,
                             fecha_hora_inicio, fecha_hora_fin, duracion_aplicada_minutos, precio_final)
           values (%s, %s, '+593990004521', %s, %s,
                   date_trunc('minute', now()) + make_interval(mins => %s) + make_interval(days => %s),
                   date_trunc('minute', now()) + make_interval(mins => %s + %s) + make_interval(days => %s),
                   %s, %s) returning id_cita""",
        (bar, cli, id_emp, lista[0]["id_servicio"], minutos, dias, minutos, dur, dias, dur, precio)).fetchone()
    for n, x in enumerate(lista, start=1):
        db.execute(
            "insert into cita_servicio (id_cita, id_servicio, orden, nombre, duracion_minutos, precio, precio_min, "
            "precio_max) values (%s,%s,%s,%s,%s,%s,%s,%s)",
            (c["id_cita"], x["id_servicio"], n, x["nombre"], x["duracion_minutos"], x["precio_actual"],
             x["precio_min"], x["precio_max"]))
    return str(c["id_cita"])


def id_srv(db, nombre):
    return str(db.execute("select id_servicio from servicio where nombre = %s", (nombre,)).fetchone()["id_servicio"])


def ver(client, h, id_cita):
    r = client.get(f"/personal/citas/{id_cita}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# Lista de extras
def test_los_extras_salen_solo_del_catalogo_del_jefe(client, db, ana):
    c = cita_en_db(db, ana["id"], -60)
    r = client.get(f"/personal/citas/{c}/extras", headers=ana["h"])
    assert r.status_code == 200, r.text
    nombres = sorted(o["nombre"] for o in r.json()["opciones"])
    # Corte y barba ya vienen en el combo; el combo, "Otro" y la simulación con IA no son extras manuales.
    assert nombres == ["Diseño de barba", "Diseño en el cabello", "Mascarilla facial", "Perfilado de cejas"]
    assert r.json()["libre_tipo"] == "JORNADA" and r.json()["libre_minutos"] > 60
    assert all(o["cabe"] for o in r.json()["opciones"])


def test_un_extra_alarga_la_cita_suma_el_rango_y_avisa_al_cliente(client, db, ana, laura):
    c = cita_en_db(db, ana["id"], -60)
    antes = ver(client, ana["h"], c)
    assert (float(antes["precio_min"]), float(antes["precio_max"])) == (8, 10) and antes["duracion_minutos"] == 50

    r = client.post(f"/personal/citas/{c}/extras", headers=ana["h"], json={"id_servicio": id_srv(db, "Perfilado de cejas")})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["duracion_minutos"] == 65
    assert (float(d["precio_min"]), float(d["precio_max"])) == (9.5, 12.5)
    extra = d["servicios"][-1]
    assert extra["nombre"] == "Perfilado de cejas" and extra["es_extra"] and extra["agregado"]
    assert not d["servicios"][0]["es_extra"]
    # La cita crece 15 minutos
    assert (db.execute("select fecha_hora_fin - fecha_hora_inicio as t from cita where id_cita = %s", (c,))
            .fetchone()["t"].total_seconds() == 65 * 60)
    # Ya no se ofrece de nuevo
    ops = client.get(f"/personal/citas/{c}/extras", headers=ana["h"]).json()["opciones"]
    assert "Perfilado de cejas" not in [o["nombre"] for o in ops]

    # El cliente ve el aviso, con la hora de fin y el rango nuevos
    avisos = [a for a in client.get("/citas/avisos-extra", headers=laura).json() if a["id_cita"] == c]
    assert len(avisos) == 1
    a = avisos[0]
    assert a["tipo"] == "EXTRA_AGREGADO" and a["servicio"] == "Perfilado de cejas" and a["barbero"] == "Ana"
    assert (float(a["precio_cita_min"]), float(a["precio_cita_max"])) == (9.5, 12.5)
    assert a["hora_fin"] == d["hora_fin"]
    assert client.post(f"/citas/avisos-extra/{a['id_aviso']}/leer", headers=laura).status_code == 204
    assert not [x for x in client.get("/citas/avisos-extra", headers=laura).json() if x["id_cita"] == c]
    # Queda en el historial y la auditoría
    assert db.execute("select count(*) as n from historial_cita where id_cita = %s and tipo_evento = 'CAMBIO_SERVICIO'",
                      (c,)).fetchone()["n"] == 1
    assert db.execute("select count(*) as n from auditoria where id_registro_afectado = %s and tipo_accion = 'EXTRA_AGREGADO'",
                      (c,)).fetchone()["n"] == 1


def test_el_extra_no_cabe_si_choca_con_la_proxima_cita(client, db, ana):
    c = cita_en_db(db, ana["id"], -90, servicios=("Corte de cabello",))     # termina 60 min antes de ahora
    cita_en_db(db, ana["id"], -35, servicios=("Corte de cabello",))         # empieza 25 min después de que termina la primera
    d = ver(client, ana["h"], c)
    assert d["libre_minutos"] == 25 and d["libre_tipo"] == "CITA"
    ops = {o["nombre"]: o for o in client.get(f"/personal/citas/{c}/extras", headers=ana["h"]).json()["opciones"]}
    assert ops["Perfilado de cejas"]["cabe"] and ops["Mascarilla facial"]["cabe"]
    assert not ops["Diseño de barba"]["cabe"]                                 # dura 30 y quedan 25
    r = client.post(f"/personal/citas/{c}/extras", headers=ana["h"], json={"id_servicio": id_srv(db, "Diseño de barba")})
    assert r.status_code == 409 and "No alcanza el tiempo" in r.json()["detail"]
    # Nada cambió
    assert ver(client, ana["h"], c)["duracion_minutos"] == 30


def test_extras_que_no_se_permiten(client, db, ana, mateo, laura):
    c = cita_en_db(db, ana["id"], -60)
    url = f"/personal/citas/{c}/extras"
    post = lambda nombre_o_id, h=ana["h"]: client.post(url, headers=h, json={"id_servicio": nombre_o_id})
    assert post(id_srv(db, "Corte de cabello")).status_code == 422        # ya viene dentro del combo
    assert post(id_srv(db, "Corte + barba")).status_code == 422           # un combo no es extra
    assert post(id_srv(db, "Otro / personalizado")).status_code == 422    # "Otro" ya no es extra
    assert post(id_srv(db, "Simulación de corte con IA")).status_code == 422   # solo la suma Estilo IA
    assert post("00000000-0000-0000-0000-000000000000").status_code == 422
    # Un barbero ajeno ni la ve; un cliente no entra
    assert client.get(url, headers=mateo).status_code == 404
    assert post(id_srv(db, "Mascarilla facial"), h=mateo).status_code == 404
    assert client.get(url, headers=laura).status_code == 403


def test_no_se_agregan_extras_a_otro_dia_ni_a_una_cita_cerrada(client, db, ana):
    manana = cita_en_db(db, ana["id"], 0, dias=2)
    assert client.get(f"/personal/citas/{manana}/extras", headers=ana["h"]).status_code == 409
    c = cita_en_db(db, ana["id"], -200, servicios=("Corte de cabello",))     # estas quedan ATENDIDAS: cada una usa su hora
    assert client.post(f"/personal/citas/{c}/atender", headers=ana["h"], json={}).status_code == 200
    r = client.post(f"/personal/citas/{c}/extras", headers=ana["h"], json={"id_servicio": id_srv(db, "Mascarilla facial")})
    assert r.status_code == 409


def test_quitar_un_extra(client, db, ana, laura):
    c = cita_en_db(db, ana["id"], -60)
    cejas = id_srv(db, "Perfilado de cejas")
    client.post(f"/personal/citas/{c}/extras", headers=ana["h"], json={"id_servicio": cejas})
    # El cliente aún no vio el aviso: al quitarlo, el aviso de "agregó" desaparece y no llega otro
    d = client.delete(f"/personal/citas/{c}/extras/{cejas}", headers=ana["h"]).json()
    assert d["duracion_minutos"] == 50 and (float(d["precio_min"]), float(d["precio_max"])) == (8, 10)
    assert len(d["servicios"]) == 1 and not any(x["es_extra"] for x in d["servicios"])
    assert not [a for a in client.get("/citas/avisos-extra", headers=laura).json() if a["id_cita"] == c]
    # Si el cliente ya lo había visto, se le avisa que se quitó
    client.post(f"/personal/citas/{c}/extras", headers=ana["h"], json={"id_servicio": cejas})
    for a in client.get("/citas/avisos-extra", headers=laura).json():
        if a["id_cita"] == c:
            client.post(f"/citas/avisos-extra/{a['id_aviso']}/leer", headers=laura)
    client.delete(f"/personal/citas/{c}/extras/{cejas}", headers=ana["h"])
    quitado = [a for a in client.get("/citas/avisos-extra", headers=laura).json() if a["id_cita"] == c]
    assert [a["tipo"] for a in quitado] == ["EXTRA_QUITADO"]
    # Lo que vino en la reserva no se quita
    corte = id_srv(db, "Corte de cabello")
    assert client.delete(f"/personal/citas/{c}/extras/{corte}", headers=ana["h"]).status_code == 404


# Cobro
def test_el_cobro_va_dentro_del_rango_sumado(client, db, ana):
    c = cita_en_db(db, ana["id"], -500)
    client.post(f"/personal/citas/{c}/extras", headers=ana["h"], json={"id_servicio": id_srv(db, "Perfilado de cejas")})
    url = f"/personal/citas/{c}/atender"
    assert client.post(url, headers=ana["h"], json={"precio": 13}).status_code == 422       # pasa el máximo (12.50)
    r = client.post(url, headers=ana["h"], json={"precio": 9.49})                            # bajo el mínimo (9.50)
    assert r.status_code == 422 and "9.50" in r.json()["detail"] and "12.50" in r.json()["detail"]
    assert client.post(url, headers=ana["h"], json={"metodo_pago": "TRANSFERENCIA", "precio": 11}).status_code == 422
    r = client.post(url, headers=ana["h"], json={"precio": 12.5})                            # el máximo exacto vale
    assert r.status_code == 200, r.text
    assert r.json()["estado"] == "ATENDIDO" and float(r.json()["precio"]) == 12.5
    # Lo cobrado se reparte entre las líneas: los reportes por servicio suman lo mismo que los ingresos
    suma = db.execute("select sum(precio) as s from cita_servicio where id_cita = %s", (c,)).fetchone()["s"]
    assert suma == Decimal("12.50")
    assert db.execute("select metodo_pago::text as m from cita where id_cita = %s", (c,)).fetchone()["m"] == "EFECTIVO"


def test_sin_monto_se_cobra_el_promedio(client, db, ana):
    c = cita_en_db(db, ana["id"], -700)
    client.post(f"/personal/citas/{c}/extras", headers=ana["h"], json={"id_servicio": id_srv(db, "Perfilado de cejas")})
    r = client.post(f"/personal/citas/{c}/atender", headers=ana["h"], json={})
    assert r.status_code == 200 and float(r.json()["precio"]) == 11.0                        # (9.50 + 12.50) / 2


# Estilo IA del barbero
BODY = {"tipo_cabello": "LISO", "textura_cabello": "1A"}


def _foto_barbero(client, h, c, consentimiento=True):
    from .conftest import foto_ia
    return client.post("/personal/ia/analisis", headers=h, json={**foto_ia(), "id_cita": c, "consentimiento": consentimiento})


def _generar_barbero(client, h, c):
    a = _foto_barbero(client, h, c)
    assert a.status_code == 201, a.text
    return client.post("/personal/ia/generar", headers=h, json={**BODY, "id_analisis": a.json()["id_analisis"], "id_cita": c})


def test_ia_del_barbero_cobra_la_simulacion_una_sola_vez(client, db, ana, otro):
    from .conftest import esperar_ia
    c = cita_en_db(db, ana["id"], -60, servicios=("Corte de cabello",), correo="otro@ejemplo.com")
    # Sin consentimiento no se analiza ni se cobra nada
    assert _foto_barbero(client, ana["h"], c, consentimiento=False).status_code == 422
    assert db.execute("select count(*) as n from cita_servicio where id_cita = %s", (c,)).fetchone()["n"] == 1
    # El análisis (paso 1) todavía no cobra
    a = _foto_barbero(client, ana["h"], c)
    assert a.status_code == 201 and a.json()["forma_detectada"] == "OVALADO"
    assert db.execute("select count(*) as n from cita_servicio where id_cita = %s", (c,)).fetchone()["n"] == 1

    r = client.post("/personal/ia/generar", headers=ana["h"], json={**BODY, "id_analisis": a.json()["id_analisis"], "id_cita": c})
    assert r.status_code == 202, r.text
    d = r.json()
    assert d["analisis"]["total"] == 3 and d["analisis"]["textura_cabello"] == "1A"
    assert d["extra_ia"]["nombre"] == "Simulación de corte con IA" and d["extra_ia_nuevo"] is True
    assert d["extra_ia"]["duracion_minutos"] == 0 and d["extra_ia"]["es_extra"]
    # La cita no se alarga (0 min) y el rango sube $1–$2 respecto al corte ($5–$7)
    assert d["cita"]["duracion_minutos"] == 30
    assert (float(d["cita"]["precio_min"]), float(d["cita"]["precio_max"])) == (6, 9)
    # Quedó como análisis del BARBERO, a nombre del cliente, y se guardó el consentimiento
    an = db.execute("select tipo_origen::text as o, id_empleado from analisis_ia where id_analisis = %s",
                    (a.json()["id_analisis"],)).fetchone()
    assert an["o"] == "BARBERO" and str(an["id_empleado"]) == ana["id"]
    assert db.execute("select consentimiento_fotos_en from cliente where correo = 'otro@ejemplo.com'").fetchone()[
        "consentimiento_fotos_en"] is not None
    # El barbero consulta el avance hasta que están las 3 imágenes
    est = esperar_ia(client, ana["h"], f"/personal/citas/{c}/ia/{a.json()['id_analisis']}")
    assert est["estado"] == "COMPLETADO" and est["listas"] == 3
    # El cliente se entera del cobro
    avisos = [x for x in client.get("/citas/avisos-extra", headers=otro).json() if x["id_cita"] == c]
    assert [x["servicio"] for x in avisos] == ["Simulación de corte con IA"]

    # Si vuelve a generar, no se cobra otra vez
    r2 = client.post("/personal/ia/generar", headers=ana["h"], json={**BODY, "id_analisis": a.json()["id_analisis"], "id_cita": c})
    assert r2.status_code == 202 and r2.json()["extra_ia_nuevo"] is False
    assert db.execute("select count(*) as n from cita_servicio where id_cita = %s", (c,)).fetchone()["n"] == 2
    esperar_ia(client, ana["h"], f"/personal/citas/{c}/ia/{r2.json()['analisis']['id_analisis']}")

    # Guardar una propuesta en la cita
    rec = est["recomendaciones"][0]
    g = client.post(f"/personal/citas/{c}/propuesta", headers=ana["h"], json={"id_recomendacion": rec["id_recomendacion"]})
    assert g.status_code == 200, g.text
    assert g.json()["ia_estilo"] == rec["nombre"] and g.json()["ia_imagen_url"] == rec["imagen_url"]


def test_ia_del_barbero_reglas(client, db, ana, mateo, laura, otro):
    from .conftest import foto_ia, generar_ia
    c = cita_en_db(db, ana["id"], -60, servicios=("Corte de cabello",), correo="otro@ejemplo.com")
    # Solo clientes con cita HOY
    manana = cita_en_db(db, ana["id"], 0, servicios=("Corte de cabello",), correo="otro@ejemplo.com", dias=2)
    r = _foto_barbero(client, ana["h"], manana)
    assert r.status_code == 422 and "hoy" in r.json()["detail"]
    # Un barbero ajeno no puede trabajar sobre esa cita; el cliente y el jefe tampoco entran
    assert _foto_barbero(client, mateo, c).status_code == 404
    assert client.post("/personal/ia/analisis", headers=laura, json={**foto_ia(), "id_cita": c, "consentimiento": True}).status_code == 403
    # No se genera con un análisis hecho por el cliente (cada quien usa solo los suyos)
    propio = client.post("/ia/analisis", headers=otro, json=foto_ia()).json()["id_analisis"]
    r = client.post("/personal/ia/generar", headers=ana["h"], json={**BODY, "id_analisis": propio, "id_cita": c})
    assert r.status_code == 404
    # Una propuesta de otro cliente no se guarda en esta cita
    ajena = generar_ia(client, laura)[0]
    r = client.post(f"/personal/citas/{c}/propuesta", headers=ana["h"], json={"id_recomendacion": ajena["id_recomendacion"]})
    assert r.status_code == 422


def test_el_barbero_quita_la_foto_del_cliente_y_las_imagenes_se_quedan(client, db, ana, mateo, otro):
    from .conftest import esperar_ia, foto_ia
    c = cita_en_db(db, ana["id"], -60, servicios=("Corte de cabello",), correo="otro@ejemplo.com")
    propio = client.post("/ia/analisis", headers=otro, json=foto_ia()).json()["id_analisis"]       # selfie del propio cliente
    g = _generar_barbero(client, ana["h"], c)
    assert g.status_code == 202, g.text
    a = g.json()["analisis"]["id_analisis"]
    esperar_ia(client, ana["h"], f"/personal/citas/{c}/ia/{a}")
    fotos = "select count(*) as n from imagen_ia where tipo = 'ORIGINAL' and id_analisis = %s"
    assert db.execute(fotos, (a,)).fetchone()["n"] == 1
    # Un barbero ajeno no puede; el cliente tampoco entra
    assert client.delete(f"/personal/citas/{c}/ia/foto", headers=mateo).status_code == 404
    assert client.delete(f"/personal/citas/{c}/ia/foto", headers=otro).status_code == 403
    assert db.execute(fotos, (a,)).fetchone()["n"] == 1
    # La «X» del barbero borra su foto, pero no la selfie que el cliente tomó por su cuenta ni las imágenes generadas
    assert client.delete(f"/personal/citas/{c}/ia/foto", headers=ana["h"]).status_code == 204
    assert db.execute(fotos, (a,)).fetchone()["n"] == 0
    assert db.execute(fotos, (propio,)).fetchone()["n"] == 1
    est = client.get(f"/personal/citas/{c}/ia/{a}", headers=ana["h"]).json()
    assert est["listas"] == 3 and client.get(est["recomendaciones"][0]["imagen_url"]).status_code == 200
    # Sin foto no se puede generar otra vez con ese análisis
    r = client.post("/personal/ia/generar", headers=ana["h"], json={**BODY, "id_analisis": a, "id_cita": c})
    assert r.status_code == 410


def test_info_del_costo_de_la_simulacion(client, db, ana, laura):
    r = client.get("/personal/ia/info", headers=ana["h"])
    assert r.status_code == 200 and r.json()["costo"]["nombre"] == "Simulación de corte con IA"
    assert (float(r.json()["costo"]["precio_min"]), float(r.json()["costo"]["precio_max"])) == (1, 2)
    db.execute("update servicio set precio_min = 0, precio_max = 0 where es_simulacion_ia")      # el jefe no la cobra
    try:
        assert client.get("/personal/ia/info", headers=ana["h"]).json()["costo"] is None
    finally:
        db.execute("update servicio set precio_min = 1, precio_max = 2 where es_simulacion_ia")
    assert client.get("/personal/ia/info", headers=laura).status_code == 403


def test_sin_servicio_de_simulacion_no_se_cobra_pero_se_genera(client, db, ana):
    c = cita_en_db(db, ana["id"], -60, servicios=("Corte de cabello",), correo="otro@ejemplo.com")
    db.execute("update servicio set activo = false where es_simulacion_ia")
    try:
        r = _generar_barbero(client, ana["h"], c)
        assert r.status_code == 202 and r.json()["extra_ia"] is None and r.json()["analisis"]["total"] == 3
    finally:
        db.execute("update servicio set activo = true where es_simulacion_ia")


# El jefe y la simulación con IA
def test_el_cliente_no_reserva_la_simulacion(client, db, laura, ids, fechas):
    from .conftest import hora
    r = client.post("/citas", headers=laura, json={
        "id_servicio": id_srv(db, "Simulación de corte con IA"), "id_empleado": ids["barbero"]["Mateo"],
        "inicio": hora(fechas[10], "10:00")})
    assert r.status_code == 422
    assert "Simulación de corte con IA" not in [s["nombre"] for s in client.get("/catalogo", headers=laura).json()["servicios"]]


def test_jefe_solo_la_simulacion_puede_durar_cero_y_solo_hay_una(client, jefe):
    base = {"nombre": "Prueba cero", "precio_min": "1", "precio_max": "2"}
    assert client.post("/jefe/servicios", headers=jefe, json={**base, "duracion_minutos": 0}).status_code == 422
    assert client.post("/jefe/servicios", headers=jefe, json={**base, "duracion_minutos": 3}).status_code == 422
    r = client.post("/jefe/servicios", headers=jefe, json={**base, "duracion_minutos": 0, "simulacion_ia": True})
    assert r.status_code == 409 and "Solo puede haber uno" in r.json()["detail"]
    lista = client.get("/jefe/servicios", headers=jefe).json()
    ia = next(s for s in lista if s["simulacion_ia"])
    assert ia["nombre"] == "Simulación de corte con IA" and ia["duracion_minutos"] == 0
    # No puede ser un combo ni incluir corte o barba
    r = client.post("/jefe/servicios", headers=jefe, json={**base, "nombre": "Otra", "duracion_minutos": 0,
                                                            "simulacion_ia": True, "incluye_barba": True})
    assert r.status_code == 422
    corte = next(s for s in lista if s["nombre"] == "Corte de cabello")
    assert client.patch(f"/jefe/servicios/{corte['id_servicio']}", headers=jefe,
                        json={"simulacion_ia": True}).status_code == 422
    assert client.patch(f"/jefe/servicios/{corte['id_servicio']}", headers=jefe,
                        json={"duracion_minutos": 0}).status_code == 422
    # El jefe puede cambiarle el rango (por ejemplo $0 – $0 para no cobrarla)
    r = client.patch(f"/jefe/servicios/{ia['id_servicio']}", headers=jefe, json={"precio_min": "0", "precio_max": "0"})
    assert r.status_code == 200 and float(r.json()["precio_max"]) == 0
    client.patch(f"/jefe/servicios/{ia['id_servicio']}", headers=jefe, json={"precio_min": "1", "precio_max": "2"})
