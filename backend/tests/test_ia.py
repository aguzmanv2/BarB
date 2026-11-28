"""Estilo IA (modo simulado: mismo flujo que el real, pero sin MediaPipe ni Replicate)."""
import pytest

from .conftest import esperar_ia, foto_ia, generar_ia, hora, iniciar_sesion


def test_flujo_en_dos_pasos_devuelve_tres_propuestas(client, laura):
    a = client.post("/ia/analisis", headers=laura, json=foto_ia())
    assert a.status_code == 201, a.text
    assert a.json()["forma_detectada"] == "OVALADO" and a.json()["calvo"] is False
    g = client.post("/ia/generar", headers=laura, json={
        "id_analisis": a.json()["id_analisis"], "tipo_cabello": "RIZADO", "textura_cabello": "3B"})
    assert g.status_code == 202, g.text
    assert g.json()["total"] == 3 and g.json()["tipo_cabello"] == "RIZADO" and g.json()["textura_cabello"] == "3B"
    est = esperar_ia(client, laura, f"/ia/analisis/{a.json()['id_analisis']}")
    assert est["estado"] == "COMPLETADO" and est["listas"] == 3
    recs = est["recomendaciones"]
    assert len(recs) == 3 and len({x["nombre"] for x in recs}) == 3
    assert all(x["simulada"] and not x["pendiente"] and x["forma_rostro"] == "OVALADO" and x["textura_cabello"] == "3B"
               and x["descripcion"] and x["imagen_url"].startswith("/ia/imagenes/") and x["id_estilo"] is None for x in recs)


def test_la_imagen_generada_se_sirve_sin_sesion_y_la_original_nunca(client, laura, db):
    recs = generar_ia(client, laura)
    r = client.get(recs[0]["imagen_url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content.startswith(b"\xff\xd8\xff")
    original = db.execute("select id_imagen from imagen_ia where tipo = 'ORIGINAL' order by fecha_creacion desc limit 1").fetchone()
    assert client.get(f"/ia/imagenes/{original['id_imagen']}").status_code == 404
    assert client.get("/ia/imagenes/00000000-0000-0000-0000-000000000000").status_code == 404


def test_valores_invalidos(client, laura):
    a = client.post("/ia/analisis", headers=laura, json=foto_ia()).json()["id_analisis"]
    base = {"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"}
    assert client.post("/ia/generar", headers=laura, json={**base, "forma_rostro": "triangular"}).status_code == 422
    assert client.post("/ia/generar", headers=laura, json={**base, "textura_cabello": ""}).status_code == 422
    assert client.post("/ia/generar", headers=laura, json={**base, "textura_cabello": "5A"}).status_code == 422
    assert client.post("/ia/generar", headers=laura, json={**base, "textura_cabello": "3A"}).status_code == 422   # no es liso
    assert client.post("/ia/generar", headers=laura, json={**base, "tipo_cabello": "CALVO"}).status_code == 422


def test_foto_invalida(client, laura):
    mala = {"tipo": "image/jpeg", "datos_base64": "bm8gZXMgdW5hIGZvdG8="}               # «no es una foto»
    assert client.post("/ia/analisis", headers=laura, json=mala).status_code == 422
    assert client.post("/ia/analisis", headers=laura, json={"tipo": "image/jpeg", "datos_base64": "***"}).status_code == 422
    assert client.post("/ia/analisis", headers=laura, json={"tipo": "image/gif", "datos_base64": "AAAA"}).status_code == 422
    assert client.post("/ia/analisis", json=foto_ia()).status_code in (401, 403)


def test_la_forma_se_puede_corregir(client, laura):
    recs = generar_ia(client, laura, forma="CUADRADO")
    assert all(x["forma_rostro"] == "CUADRADO" for x in recs)


def test_no_se_genera_con_el_analisis_de_otro(client, laura, otro):
    a = client.post("/ia/analisis", headers=laura, json=foto_ia()).json()["id_analisis"]
    cuerpo = {"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"}
    assert client.post("/ia/generar", headers=otro, json=cuerpo).status_code == 404
    assert client.get(f"/ia/analisis/{a}", headers=otro).status_code == 404
    assert client.get(f"/ia/analisis/{a}", headers=laura).status_code == 200


def test_volver_a_generar_con_la_misma_foto(client, laura):
    a = client.post("/ia/analisis", headers=laura, json=foto_ia()).json()["id_analisis"]
    cuerpo = {"id_analisis": a, "tipo_cabello": "ONDULADO", "textura_cabello": "2A"}
    g1 = client.post("/ia/generar", headers=laura, json=cuerpo).json()
    assert g1["id_analisis"] == a
    esperar_ia(client, laura, f"/ia/analisis/{a}")
    g2 = client.post("/ia/generar", headers=laura, json={**cuerpo, "textura_cabello": "2C"})
    assert g2.status_code == 202, g2.text
    assert g2.json()["id_analisis"] != a and g2.json()["textura_cabello"] == "2C"       # copia con la misma selfie
    est = esperar_ia(client, laura, f"/ia/analisis/{g2.json()['id_analisis']}")
    assert est["estado"] == "COMPLETADO" and est["listas"] == 3
    # el primer análisis conserva lo suyo
    assert client.get(f"/ia/analisis/{a}", headers=laura).json()["textura_cabello"] == "2A"


def test_una_generacion_colgada_se_marca_como_error(client, laura, db):
    a = client.post("/ia/analisis", headers=laura, json=foto_ia()).json()["id_analisis"]
    g = client.post("/ia/generar", headers=laura, json={"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"})
    esperar_ia(client, laura, f"/ia/analisis/{a}")
    # Simula que el servidor se cayó a mitad: queda PENDIENTE con propuestas de hace rato
    db.execute("update analisis_ia set estado_analisis = 'PENDIENTE' where id_analisis = %s", (a,))
    db.execute("update recomendacion_ia set fecha_generacion = now() - interval '30 minutes' where id_analisis = %s", (a,))
    r = client.get(f"/ia/analisis/{a}", headers=laura).json()
    assert g.status_code == 202 and r["estado"] == "ERROR" and "tardó" in r["error"]


def test_cada_cliente_ve_solo_lo_suyo(client, laura, otro):
    generar_ia(client, laura)
    mias = {x["id_recomendacion"] for x in client.get("/ia/recomendaciones", headers=laura).json()}
    ajenas = {x["id_recomendacion"] for x in client.get("/ia/recomendaciones", headers=otro).json()}
    assert mias and not (mias & ajenas)


def test_reservar_con_recomendacion(client, laura, ids, fechas):
    rec = generar_ia(client, laura)[0]
    r = client.post("/citas", headers=laura, json={
        "ids_servicio": [ids["servicio"]["Corte de cabello"]], "id_empleado": ids["barbero"]["Diego"],
        "inicio": hora(fechas[13], "13:30"), "id_recomendacion_ia": rec["id_recomendacion"]})
    assert r.status_code == 201, r.text
    assert r.json()["ia_descripcion"] == rec["descripcion"]
    assert r.json()["ia_estilo"] == rec["nombre"] and r.json()["estilo_imagen_url"] == rec["imagen_url"]


def test_no_se_usa_la_recomendacion_de_otro(client, laura, otro, ids, fechas):
    rec = generar_ia(client, laura)[0]
    r = client.post("/citas", headers=otro, json={
        "ids_servicio": [ids["servicio"]["Corte de cabello"]], "id_empleado": ids["barbero"]["Diego"],
        "inicio": hora(fechas[13], "14:00"), "id_recomendacion_ia": rec["id_recomendacion"]})
    assert r.status_code in (403, 404, 422)


def test_el_barbero_ve_la_imagen_generada_de_la_recomendacion(client, laura, diego, ids, fechas):
    rec = generar_ia(client, laura)[0]
    r = client.post("/citas", headers=laura, json={
        "ids_servicio": [ids["servicio"]["Corte de cabello"]], "id_empleado": ids["barbero"]["Diego"],
        "inicio": hora(fechas[13], "14:30"), "id_recomendacion_ia": rec["id_recomendacion"]})
    assert r.status_code == 201, r.text
    ag = client.get("/personal/agenda", headers=diego, params={"fecha": fechas[13].isoformat()}).json()
    cita = next(c for c in ag["citas"] if c["id_cita"] == r.json()["id_cita"])
    assert cita["ia_estilo"] == rec["nombre"] and cita["ia_imagen_url"] == rec["imagen_url"]
    assert client.get(cita["ia_imagen_url"]).status_code == 200


def test_la_recomendacion_trae_el_rango_referencial_del_corte(client, laura, ids, db):
    """Cada propuesta muestra el precio referencial del corte de cabello (rango), igual que los servicios."""
    corte = ids["servicio"]["Corte de cabello"]
    antes = db.execute("select precio_min, precio_max from servicio where id_servicio = %s", (corte,)).fetchone()
    try:
        db.execute("update servicio set precio_min = 5, precio_max = 7 where id_servicio = %s", (corte,))
        recs = generar_ia(client, laura)
        assert all(float(x["precio_min"]) == 5 and float(x["precio_max"]) == 7 for x in recs)
        # las anteriores también, y siguen al día si el jefe cambia el rango
        db.execute("update servicio set precio_max = 9 where id_servicio = %s", (corte,))
        mias = client.get("/ia/recomendaciones", headers=laura).json()
        assert mias and all(float(x["precio_min"]) == 5 and float(x["precio_max"]) == 9 for x in mias)
    finally:
        db.execute("update servicio set precio_min = %s, precio_max = %s where id_servicio = %s",
                   (antes["precio_min"], antes["precio_max"], corte))


def test_sin_servicio_de_corte_activo_no_hay_rango(client, laura, ids, db):
    corte = ids["servicio"]["Corte de cabello"]
    try:
        db.execute("update servicio set activo = false where id_servicio = %s", (corte,))
        recs = generar_ia(client, laura)
        assert recs and all(x["precio_min"] is None and x["precio_max"] is None for x in recs)
    finally:
        db.execute("update servicio set activo = true where id_servicio = %s", (corte,))


def test_las_propuestas_sin_imagen_no_se_listan(client, otro, db):
    a = client.post("/ia/analisis", headers=otro, json=foto_ia()).json()["id_analisis"]
    client.post("/ia/generar", headers=otro, json={"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"})
    esperar_ia(client, otro, f"/ia/analisis/{a}")
    db.execute("delete from imagen_ia where tipo = 'GENERADA' and id_analisis = %s", (a,))
    est = client.get(f"/ia/analisis/{a}", headers=otro).json()
    assert est["total"] == 3 and est["listas"] == 0 and all(x["pendiente"] and x["imagen_url"] is None for x in est["recomendaciones"])
    mias = {x["id_recomendacion"] for x in client.get("/ia/recomendaciones", headers=otro).json()}
    assert not mias & {x["id_recomendacion"] for x in est["recomendaciones"]}


# Favoritos
def test_marcar_y_quitar_favorita(client, laura):
    rec = generar_ia(client, laura)[0]
    assert rec["favorita"] is False and rec["id_analisis"]
    r = client.put(f"/ia/recomendaciones/{rec['id_recomendacion']}/favorita", headers=laura, json={"favorita": True})
    assert r.status_code == 200 and r.json()["favorita"] is True
    lista = client.get("/ia/recomendaciones", headers=laura).json()
    assert next(x for x in lista if x["id_recomendacion"] == rec["id_recomendacion"])["favorita"] is True
    r = client.put(f"/ia/recomendaciones/{rec['id_recomendacion']}/favorita", headers=laura, json={"favorita": False})
    assert r.json()["favorita"] is False


def test_las_favoritas_viejas_siguen_en_la_lista(client, db):
    from .conftest import iniciar_sesion
    h = iniciar_sesion(client, "favoritas@ejemplo.com")        # cliente propio: sin generaciones de otras pruebas
    primera = generar_ia(client, h)
    fav = primera[0]["id_recomendacion"]
    assert client.put(f"/ia/recomendaciones/{fav}/favorita", headers=h, json={"favorita": True}).status_code == 200
    for _ in range(5):                                          # 5 generaciones más (15 propuestas): la primera ya sale del "limit 12"
        generar_ia(client, h)
    ids_ = [x["id_recomendacion"] for x in client.get("/ia/recomendaciones", headers=h).json()]
    assert fav in ids_                                          # ...pero la favorita se conserva
    assert not {x["id_recomendacion"] for x in primera[1:]} & set(ids_)


def test_nadie_marca_la_favorita_de_otro(client, laura, otro):
    rec = generar_ia(client, laura)[0]
    r = client.put(f"/ia/recomendaciones/{rec['id_recomendacion']}/favorita", headers=otro, json={"favorita": True})
    assert r.status_code == 404
    assert client.put(f"/ia/recomendaciones/{rec['id_recomendacion']}/favorita", json={"favorita": True}).status_code in (401, 403)


def test_limite_diario_de_analisis(client, db):
    from .conftest import iniciar_sesion
    h = iniciar_sesion(client, "limite@ejemplo.com")
    for _ in range(20):
        assert client.post("/ia/analisis", headers=h, json=foto_ia()).status_code == 201
    assert client.post("/ia/analisis", headers=h, json=foto_ia()).status_code == 429


def test_modo_real_sin_token_avisa_que_falta_configurar(client, laura, monkeypatch):
    from types import SimpleNamespace

    from app.servicios import ia as svc
    a = client.post("/ia/analisis", headers=laura, json=foto_ia()).json()["id_analisis"]
    monkeypatch.setattr(svc, "get_settings", lambda: SimpleNamespace(ia_modo="real", replicate_api_token=" ", ia_modelos_dir="x"))
    r = client.post("/ia/generar", headers=laura, json={"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"})
    assert r.status_code == 503 and "REPLICATE_API_TOKEN" in r.json()["detail"]


# Privacidad de la selfie
# Cada prueba usa clientes propios: así no gastan el límite diario de laura/otro, que comparten las demás pruebas.
@pytest.fixture
def yo(client, request):
    return iniciar_sesion(client, f"priv-{request.node.name[:40]}@ejemplo.com")


@pytest.fixture
def yo2(client, request):
    return iniciar_sesion(client, f"priv2-{request.node.name[:40]}@ejemplo.com")
def _selfies(db, id_analisis):
    return db.execute("select count(*) as n from imagen_ia where tipo = 'ORIGINAL' and id_analisis = %s",
                      (id_analisis,)).fetchone()["n"]


def _barrer_vencidas(monkeypatch) -> int:
    """Corre la limpieza del servidor (la misma que hace sola cada 5 min) con su propio pool."""
    import asyncio
    import os

    from psycopg.rows import dict_row
    from psycopg_pool import AsyncConnectionPool

    from app import db as app_db
    from app.servicios import ia as svc

    async def barrer():
        pool = AsyncConnectionPool(os.environ["DATABASE_URL"], min_size=1, open=False,
                                   kwargs={"row_factory": dict_row, "prepare_threshold": None})
        await pool.open(wait=True)
        monkeypatch.setattr(app_db, "_pool", pool)
        try:
            return await svc.limpiar_selfies_vencidas()
        finally:
            await pool.close()
    return asyncio.run(barrer())


def test_la_x_borra_la_selfie_y_ya_no_se_puede_generar_con_ella(client, yo, db):
    a = client.post("/ia/analisis", headers=yo, json=foto_ia()).json()["id_analisis"]
    assert _selfies(db, a) == 1
    assert client.delete("/ia/foto", headers=yo).status_code == 204
    assert _selfies(db, a) == 0
    g = client.post("/ia/generar", headers=yo, json={"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"})
    assert g.status_code == 410 and "foto" in g.json()["detail"]
    assert client.delete("/ia/foto", headers=yo).status_code == 204      # borrar de nuevo no falla
    assert client.delete("/ia/foto").status_code in (401, 403)


def test_las_imagenes_generadas_se_quedan_al_quitar_la_selfie(client, yo, db):
    recs = generar_ia(client, yo)
    assert client.delete("/ia/foto", headers=yo).status_code == 204
    assert db.execute("select count(*) as n from imagen_ia where tipo = 'ORIGINAL' and id_analisis = %s",
                      (recs[0]["id_analisis"],)).fetchone()["n"] == 0
    assert client.get(recs[0]["imagen_url"]).status_code == 200
    mias = {x["id_recomendacion"] for x in client.get("/ia/recomendaciones", headers=yo).json()}
    assert {x["id_recomendacion"] for x in recs} <= mias


def test_una_foto_nueva_reemplaza_a_la_anterior(client, yo, db):
    a1 = client.post("/ia/analisis", headers=yo, json=foto_ia()).json()["id_analisis"]
    a2 = client.post("/ia/analisis", headers=yo, json=foto_ia()).json()["id_analisis"]
    assert _selfies(db, a1) == 0 and _selfies(db, a2) == 1
    cuerpo = {"tipo_cabello": "LISO", "textura_cabello": "1A"}
    assert client.post("/ia/generar", headers=yo, json={**cuerpo, "id_analisis": a1}).status_code == 410
    assert client.post("/ia/generar", headers=yo, json={**cuerpo, "id_analisis": a2}).status_code == 202
    esperar_ia(client, yo, f"/ia/analisis/{a2}")


def test_volver_a_generar_deja_copias_y_la_x_las_borra_todas(client, yo, db):
    a = client.post("/ia/analisis", headers=yo, json=foto_ia()).json()["id_analisis"]
    cuerpo = {"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"}
    g1 = client.post("/ia/generar", headers=yo, json=cuerpo).json()
    esperar_ia(client, yo, f"/ia/analisis/{g1['id_analisis']}")
    g2 = client.post("/ia/generar", headers=yo, json={**cuerpo, "textura_cabello": "1B"}).json()
    assert g2["id_analisis"] != a                       # la segunda generación usa una copia de la selfie
    esperar_ia(client, yo, f"/ia/analisis/{g2['id_analisis']}")
    assert _selfies(db, a) + _selfies(db, g2["id_analisis"]) == 2
    client.delete("/ia/foto", headers=yo)
    assert _selfies(db, a) + _selfies(db, g2["id_analisis"]) == 0


def test_cada_quien_borra_solo_su_selfie(client, yo, yo2, db):
    la = client.post("/ia/analisis", headers=yo, json=foto_ia()).json()["id_analisis"]
    ot = client.post("/ia/analisis", headers=yo2, json=foto_ia()).json()["id_analisis"]
    client.delete("/ia/foto", headers=yo2)
    assert _selfies(db, ot) == 0 and _selfies(db, la) == 1


def test_la_selfie_vence_a_los_30_minutos_y_la_limpieza_la_borra(client, yo, db, monkeypatch):
    a = client.post("/ia/analisis", headers=yo, json=foto_ia()).json()["id_analisis"]
    minutos = db.execute("select extract(epoch from (vence_en - now())) / 60 as m from imagen_ia "
                         "where tipo = 'ORIGINAL' and id_analisis = %s", (a,)).fetchone()["m"]
    assert 29 < minutos <= 30
    # Vencida pero todavía sin barrer: no se puede usar
    db.execute("update imagen_ia set vence_en = now() - interval '1 minute' where tipo = 'ORIGINAL' and id_analisis = %s", (a,))
    g = client.post("/ia/generar", headers=yo, json={"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"})
    assert g.status_code == 410
    assert _selfies(db, a) == 1
    assert _barrer_vencidas(monkeypatch) >= 1           # la limpieza la borra
    assert _selfies(db, a) == 0


def test_la_limpieza_no_toca_selfies_vigentes_ni_imagenes_generadas(client, yo, db, monkeypatch):
    recs = generar_ia(client, yo)
    a = client.post("/ia/analisis", headers=yo, json=foto_ia()).json()["id_analisis"]       # selfie vigente
    _barrer_vencidas(monkeypatch)
    assert _selfies(db, a) == 1
    assert db.execute("select count(*) as n from imagen_ia where tipo = 'GENERADA' and id_analisis = %s",
                      (recs[0]["id_analisis"],)).fetchone()["n"] == 3


def test_generar_y_terminar_renuevan_el_plazo_de_la_selfie(client, yo, db):
    a = client.post("/ia/analisis", headers=yo, json=foto_ia()).json()["id_analisis"]
    db.execute("update imagen_ia set vence_en = now() + interval '1 minute' where tipo = 'ORIGINAL' and id_analisis = %s", (a,))
    g = client.post("/ia/generar", headers=yo, json={"id_analisis": a, "tipo_cabello": "LISO", "textura_cabello": "1A"})
    assert g.status_code == 202
    esperar_ia(client, yo, f"/ia/analisis/{a}")
    minutos = db.execute("select extract(epoch from (vence_en - now())) / 60 as m from imagen_ia "
                         "where tipo = 'ORIGINAL' and id_analisis = %s", (a,)).fetchone()["m"]
    assert minutos > 29
