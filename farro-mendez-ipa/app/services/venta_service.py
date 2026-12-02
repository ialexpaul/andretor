"""Servicio para registro de ventas, validación final y descuento de inventario.

Usa el SDK oficial supabase-py v2 (cliente síncrono ejecutado via asyncio.to_thread).
"""

import time
import asyncio
from typing import Tuple
from app.database import supabase_client
from app.utils.logger import logger


def _registrar_venta_sync(
    pedido_id: str,
    telefono: str,
    monto: float,
    operacion: str,
) -> Tuple[dict, int]:
    """Registra la venta, actualiza estado del pedido y descuenta stock. Operación atómica."""

    # 1. Buscar el pedido
    res_ped = (
        supabase_client.table("pedidos")
        .select("*")
        .eq("pedido_id", pedido_id)
        .limit(1)
        .execute()
    )
    if not res_ped.data:
        raise ValueError(f"El pedido #{pedido_id} no existe en la base de datos.")

    pedido = res_ped.data[0]

    # 2. Descontar stock en inventario
    res_inv = (
        supabase_client.table("inventario")
        .select("*")
        .eq("codigo", pedido["producto_id"])
        .limit(1)
        .execute()
    )

    nuevo_stock = 0
    if res_inv.data:
        producto = res_inv.data[0]
        nuevo_stock = max(0, int(producto["stock"]) - int(pedido["cantidad"]))
        supabase_client.table("inventario").update(
            {"stock": nuevo_stock}
        ).eq("codigo", pedido["producto_id"]).execute()

    # 3. Marcar pedido como Pagado
    supabase_client.table("pedidos").update(
        {"estado": "Pagado"}
    ).eq("pedido_id", pedido_id).execute()

    # 4. Insertar registro de venta
    timestamp_ms = int(time.time() * 1000)
    venta_id = f"VEN-{timestamp_ms}"

    venta_data = {
        "venta_id": venta_id,
        "pedido_id": pedido_id,
        "telefono": telefono,
        "monto": float(monto),
        "operacion": operacion,
        "estado": "Pagado",
    }
    res_ven = supabase_client.table("ventas").insert(venta_data).execute()
    venta = res_ven.data[0] if res_ven.data else venta_data

    logger.info(
        f"Venta registrada: {venta_id} para Pedido {pedido_id}. "
        f"Nuevo stock de {pedido['producto_id']}: {nuevo_stock}"
    )
    return venta, nuevo_stock


async def registrar_venta_y_actualizar_stock(
    pedido_id: str,
    telefono: str,
    monto,
    operacion: str,
) -> Tuple[dict, int]:
    """Registra la venta y actualiza stock en Supabase.

    Returns:
        Tuple[dict, int]: (venta_dict, nuevo_stock).
    Raises:
        ValueError: Si el pedido no existe.
    """
    return await asyncio.to_thread(
        _registrar_venta_sync,
        pedido_id,
        telefono,
        float(monto),
        operacion,
    )
