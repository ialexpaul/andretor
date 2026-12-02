"""Servicio para registrar solicitudes en la cola de fallidos y casos escalados.

Usa el SDK oficial supabase-py v2 (cliente síncrono ejecutado via asyncio.to_thread).
"""

import time
import asyncio
from typing import Optional, Any
from app.database import supabase_client
from app.utils.logger import logger


def _registrar_fallido_sync(
    telefono: str,
    mensaje_original: Optional[str],
    motivo: str,
    carga_original: Optional[Any],
) -> dict:
    """Inserta un registro en la tabla cola_fallidos."""
    data = {
        "telefono": telefono,
        "mensaje_original": mensaje_original or "",
        "motivo": motivo,
        "carga_original": carga_original,
        "estado": "pendiente",
    }
    res = supabase_client.table("cola_fallidos").insert(data).execute()
    registro = res.data[0] if res.data else data
    logger.warning(
        f"[COLA FALLIDOS] Incidente registrado id={registro.get('id', '?')} "
        f"tel={telefono}, motivo='{motivo}'"
    )
    return registro


def _registrar_escalado_sync(
    telefono: str,
    pedido_id: Optional[str],
    motivo: str,
) -> dict:
    """Inserta un registro en la tabla casos_escalados."""
    timestamp_ms = int(time.time() * 1000)
    caso_id = f"CASO-{timestamp_ms}"
    data = {
        "caso_id": caso_id,
        "telefono": telefono,
        "pedido_id": pedido_id or "N/A",
        "motivo": motivo,
    }
    res = supabase_client.table("casos_escalados").insert(data).execute()
    caso = res.data[0] if res.data else data
    logger.warning(
        f"[CASO ESCALADO] Caso {caso_id} generado tel={telefono}, motivo='{motivo}'"
    )
    return caso


async def registrar_en_cola_fallidos(
    telefono: str,
    mensaje_original: Optional[str],
    motivo: str,
    carga_original: Optional[Any] = None,
) -> dict:
    """Registra una solicitud inválida o no comprendida en cola_fallidos para auditoría."""
    return await asyncio.to_thread(
        _registrar_fallido_sync, telefono, mensaje_original, motivo, carga_original
    )


async def registrar_caso_escalado(
    telefono: str,
    pedido_id: Optional[str],
    motivo: str,
) -> dict:
    """Registra una derivación a asesor humano en la tabla casos_escalados."""
    return await asyncio.to_thread(
        _registrar_escalado_sync, telefono, pedido_id, motivo
    )
