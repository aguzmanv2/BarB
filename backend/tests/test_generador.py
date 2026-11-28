"""Reintentos del generador con Replicate (sin red: se simula el cliente de Replicate)."""
import io
import sys
import types

import pytest
from PIL import Image

from app.ia_modelo import generador


class ModelError(Exception):
    """Igual que `replicate.exceptions.ModelError`: la predicción empezó y el modelo la dio por fallida."""


def _png() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (32, 32), (10, 20, 30)).save(b, "PNG")
    return b.getvalue()


def _replicate_falso(monkeypatch, errores: list):
    """Un `replicate` cuyo `run` lanza los errores de la lista (uno por llamada) y luego devuelve una imagen."""
    llamadas = []

    class Salida:
        def read(self):
            return _png()

    class Cliente:
        def __init__(self, api_token):
            pass

        def run(self, modelo, input):
            llamadas.append(modelo)
            if errores:
                raise errores.pop(0)
            return [Salida()]

    monkeypatch.setitem(sys.modules, "replicate", types.SimpleNamespace(Client=Cliente))
    monkeypatch.setattr(generador.time, "sleep", lambda s: None)
    return llamadas


def test_reintenta_si_replicate_interrumpe_la_prediccion(monkeypatch):
    llamadas = _replicate_falso(monkeypatch, [ModelError("Prediction interrupted; please retry (code: PA)")])
    out = generador.generar_imagen(_png(), "un corte", "token")
    assert out.startswith(b"\xff\xd8\xff") and len(llamadas) == 2


def test_reintenta_limites_de_tasa(monkeypatch):
    llamadas = _replicate_falso(monkeypatch, [RuntimeError("429 Too Many Requests"), RuntimeError("503 unavailable")])
    assert generador.generar_imagen(_png(), "un corte", "token").startswith(b"\xff\xd8\xff")
    assert len(llamadas) == 3


def test_si_el_modelo_sigue_fallando_se_rinde(monkeypatch):
    errores = [ModelError("Prediction interrupted; please retry (code: PA)") for _ in range(10)]
    llamadas = _replicate_falso(monkeypatch, errores)
    with pytest.raises(ModelError):
        generador.generar_imagen(_png(), "un corte", "token")
    assert len(llamadas) == generador.REINTENTOS_MODELO + 1      # no gasta de más


def test_un_error_que_no_es_pasajero_no_se_reintenta(monkeypatch):
    llamadas = _replicate_falso(monkeypatch, [RuntimeError("401 Unauthenticated")])
    with pytest.raises(RuntimeError):
        generador.generar_imagen(_png(), "un corte", "token")
    assert len(llamadas) == 1
