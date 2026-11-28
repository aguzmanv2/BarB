"""Teléfono de contacto (opcional): se guarda en formato E.164."""
import re

from fastapi import HTTPException

_E164 = re.compile(r"^\+[1-9][0-9]{7,14}$")


def normalizar_telefono(valor: str) -> str:
    """Devuelve el teléfono en formato E.164. Asume Ecuador (+593) si no hay prefijo."""
    t = re.sub(r"[\s\-().]", "", valor or "")
    if t.startswith("00"):
        t = "+" + t[2:]
    if not t.startswith("+"):
        if t.startswith("0") and len(t) == 10:      # 0991234567
            t = "+593" + t[1:]
        elif t.startswith("9") and len(t) == 9:     # 991234567
            t = "+593" + t
        elif t.startswith("593"):
            t = "+" + t
    if not _E164.match(t):
        raise HTTPException(422, "Ingresa un número de teléfono válido.")
    return t
