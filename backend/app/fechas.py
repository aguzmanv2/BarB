from datetime import date, datetime
from zoneinfo import ZoneInfo

DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def a_local(dt: datetime, zona: str) -> datetime:
    return dt.astimezone(ZoneInfo(zona))


def fecha_local(dt: datetime, zona: str) -> date:
    return a_local(dt, zona).date()


def hhmm(dt: datetime, zona: str) -> str:
    return a_local(dt, zona).strftime("%H:%M")


def etiqueta_corta(dt: datetime, zona: str) -> str:
    """'vie 16 oct, 10:00' (para avisos)."""
    d = a_local(dt, zona)
    return f"{DIAS[d.weekday()]} {d.day} {MESES[d.month - 1]}, {d:%H:%M}"
