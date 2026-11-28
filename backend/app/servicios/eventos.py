"""Historial de citas, auditoría y avisos para los barberos.

Las tres cosas se escriben en la MISMA transacción que el cambio de la cita:
si algo falla, no queda un cambio sin rastro ni un rastro sin cambio.
"""
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb


async def historial(
    conn: AsyncConnection,
    *,
    id_cita: UUID,
    tipo_evento: str,
    id_cliente: UUID | None = None,
    id_empleado: UUID | None = None,
    anteriores: dict | None = None,
    nuevos: dict | None = None,
    motivo: str | None = None,
) -> None:
    actor = "EMPLEADO" if id_empleado else "CLIENTE"
    await conn.execute(
        """insert into historial_cita
             (id_cita, tipo_actor, id_cliente_actor, id_empleado_actor, tipo_evento,
              valores_anteriores, valores_nuevos, motivo, fecha_evento)
           values (%s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp())""",
        (id_cita, actor, id_cliente, id_empleado, tipo_evento,
         Jsonb(anteriores) if anteriores is not None else None,
         Jsonb(nuevos) if nuevos is not None else None, motivo),
    )


async def auditoria(
    conn: AsyncConnection,
    *,
    id_barberia: UUID,
    accion: str,
    id_registro: UUID,
    id_cliente: UUID | None = None,
    id_empleado: UUID | None = None,
    anteriores: dict | None = None,
    nuevos: dict | None = None,
    motivo: str | None = None,
    entidad: str = "cita",
) -> None:
    actor = "EMPLEADO" if id_empleado else "CLIENTE"
    await conn.execute(
        """insert into auditoria
             (id_barberia, tipo_actor, id_cliente, id_empleado, tipo_accion, entidad,
              id_registro_afectado, valores_anteriores, valores_nuevos, motivo, fecha_evento)
           values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp())""",
        (id_barberia, actor, id_cliente, id_empleado, accion, entidad, id_registro,
         Jsonb(anteriores) if anteriores is not None else None,
         Jsonb(nuevos) if nuevos is not None else None, motivo),
    )


async def avisar_empleado(
    conn: AsyncConnection,
    *,
    id_empleado: UUID,
    id_cita: UUID,
    tipo: str,
    titulo: str,
    detalle: str,
) -> None:
    """Guarda el aviso (pantalla Avisos). Queda PENDIENTE de push: `servicios.push` lo manda cuando la cita ya se confirmó."""
    await conn.execute(
        """insert into notificacion (id_empleado, id_cita, tipo, titulo, detalle, fecha_creacion)
           values (%s, %s, %s, %s, %s, clock_timestamp())""",
        (id_empleado, id_cita, tipo, titulo, detalle),
    )


# Título y cierre del aviso al cliente según por qué se le canceló la cita.
AVISOS_CLIENTE = {
    "BARBERIA_CERRADA": ("La barbería no atenderá ese día", "Elige otro día."),
    "BARBERO_AUSENTE": ("Tu barbero no estará ese día", "Elige otro barbero u otro día."),
    "CITA_CANCELADA": ("Tu cita fue cancelada", "Elige otro barbero u otro horario."),
}


async def avisar_cliente(
    conn: AsyncConnection,
    *,
    id_cliente: UUID | None,
    id_cita: UUID,
    tipo: str,
    servicio: str,
    barbero: str,
    cuando: str,
) -> None:
    """Aviso al cliente de que la barbería le canceló la cita. Igual que `avisar_empleado`, queda PENDIENTE de push."""
    if id_cliente is None:      # cita sin cuenta (la agendó el personal): no hay a quién avisar
        return
    titulo, cierre = AVISOS_CLIENTE[tipo]
    await conn.execute(
        """insert into notificacion_cliente (id_cliente, id_cita, tipo, titulo, detalle, fecha_creacion)
           values (%s, %s, %s, %s, %s, clock_timestamp())""",
        (id_cliente, id_cita, tipo, titulo, f"{servicio} con {barbero} · {cuando}. {cierre}"),
    )
