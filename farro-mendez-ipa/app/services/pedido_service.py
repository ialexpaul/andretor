"""Servicio para registro de pedidos con garantía de idempotencia.

Usa el SDK oficial supabase-py v2 con upsert on_conflict='idempotency_key'.
"""

import time
import asyncio
from decimal import Decimal
from typing import Tuple
from app.database import supabase_client
from app.services.idempotencia import generar_clave_idempotencia
from app.utils.logger import logger


def _registrar_pedido_sync(
    telefono: str,
    producto_id: str,
    producto_nombre: str,
    cantidad: int,
    precio_unitario: float,
    accion: str = "compra",
) -> Tuple[dict, bool]:
    """Inserta o recupera un pedido con idempotencia estricta SHA-256 via upsert."""
    idempotency_key = generar_clave_idempotencia(
        accion=accion,
        producto=producto_id,
        cliente=telefono,
        cantidad=cantidad,
    )

    total = round(float(cantidad) * float(precio_unitario), 2)
    timestamp_ms = int(time.time() * 1000)
    nuevo_pedido_id = f"PED-{timestamp_ms}"

    nuevo_registro = {
        "pedido_id": nuevo_pedido_id,
        "telefono": telefono,
        "producto_id": producto_id,
        "producto_nombre": producto_nombre,
        "cantidad": cantidad,
        "precio_unitario": float(precio_unitario),
        "total": total,
        "estado": "Pendiente de pago",
        "idempotency_key": idempotency_key,
    }

    # Upsert — si la clave ya existe, no duplica (retorna el existente)
    res = (
        supabase_client.table("pedidos")
        .upsert(nuevo_registro, on_conflict="idempotency_key")
        .execute()
    )

    pedido = res.data[0] if res.data else nuevo_registro
    fue_creado = pedido.get("pedido_id") == nuevo_pedido_id

    if not fue_creado:
        logger.info(
            f"[IDEMPOTENCIA ACTIVADA] Solicitud duplicada. "
            f"Clave={idempotency_key[:16]}..., Pedido original={pedido.get('pedido_id')}"
        )

    return pedido, fue_creado


async def registrar_pedido_con_idempotencia(
    telefono: str,
    producto_id: str,
    producto_nombre: str,
    cantidad: int,
    precio_unitario,
    accion: str = "compra",
) -> Tuple[dict, bool]:
    """Registra un pedido en Supabase con garantía de idempotencia SHA-256.

    Returns:
        Tuple[dict, bool]: (pedido_dict, True si fue creado ahora / False si ya existía).
    """
    return await asyncio.to_thread(
        _registrar_pedido_sync,
        telefono,
        producto_id,
        producto_nombre,
        int(cantidad),
        float(precio_unitario),
        accion,
    )
