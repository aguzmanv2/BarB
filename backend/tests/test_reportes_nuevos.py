"""Reportes del jefe: comparación con el periodo anterior, por mes (todo el año) y mapa de calor día × hora."""
from datetime import date
from decimal import Decimal

from app.servicios.jefe import periodo_anterior, variacion


def test_periodo_anterior_de_un_mes_y_de_otros_rangos():
    # «este mes» a la fecha: los mismos días del mes anterior
    assert periodo_anterior(date(2026, 11, 1), date(2026, 11, 12)) == (date(2026, 10, 1), date(2026, 10, 12))
    # un mes completo: el mes anterior completo
    assert periodo_anterior(date(2026, 10, 1), date(2026, 10, 31)) == (date(2026, 9, 1), date(2026, 9, 30))
    # el día 31 contra un mes de 30 días no se pasa
    assert periodo_anterior(date(2026, 5, 1), date(2026, 5, 31)) == (date(2026, 4, 1), date(2026, 4, 30))
    assert periodo_anterior(date(2026, 3, 1), date(2026, 3, 31)) == (date(2026, 2, 1), date(2026, 2, 28))
    # cualquier otro rango: el de igual largo justo antes (hoy → ayer; 7 días → los 7 anteriores)
    assert periodo_anterior(date(2026, 11, 12), date(2026, 11, 12)) == (date(2026, 11, 11), date(2026, 11, 11))
    assert periodo_anterior(date(2026, 11, 6), date(2026, 11, 12)) == (date(2026, 10, 30), date(2026, 11, 5))


def test_variacion():
    assert variacion(Decimal("112"), Decimal("100")) == 12
    assert variacion(Decimal("90"), Decimal("100")) == -10
    assert variacion(Decimal("50"), Decimal("0")) is None        # no hay con qué comparar


def test_reporte_trae_anterior_y_tendencia(client, jefe):
    r = client.get("/jefe/reportes", headers=jefe, params={"desde": "2026-11-01", "hasta": "2026-11-12"}).json()
    assert r["anterior"]["desde"] == "2026-10-01" and r["anterior"]["hasta"] == "2026-10-12"
    assert r["por_mes"] == []                                    # un solo mes: no hay vista por mes
    assert len(r["anterior"]["por_dia"]) == 12                  # un valor por cada día del periodo anterior
    for b in r["por_barbero"]:
        assert len(b["tendencia"]) == 7 and "variacion_pct" in b


def test_reporte_del_anio_trae_un_registro_por_mes(client, jefe, db):
    hoy = db.execute("select (now() at time zone 'America/Guayaquil')::date as h").fetchone()["h"]
    r = client.get("/jefe/reportes", headers=jefe, params={"desde": f"{hoy.year}-01-01", "hasta": hoy.isoformat()}).json()
    meses = r["por_mes"]
    assert len(meses) == hoy.month and meses[0]["mes"] == f"{hoy.year}-01-01"
    assert [m["en_curso"] for m in meses] == [False] * (hoy.month - 1) + [True]
    assert abs(sum(float(m["ingresos"]) for m in meses) - float(r["ingresos"])) < 0.01


def test_mapa_de_calor_es_promedio_por_dia_de_atencion(client, jefe):
    r = client.get("/jefe/reportes", headers=jefe, params={"desde": "2026-01-01", "hasta": "2026-12-31"}).json()
    for c in r["por_dia_hora"]:
        assert 1 <= c["dia"] <= 7 and 0 <= c["hora"] <= 23 and c["dias"] >= 1
        assert abs(float(c["promedio"]) - c["citas"] / c["dias"]) < 0.01
