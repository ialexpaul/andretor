"""Tool: registrar_pedido para el Agente LangChain.

Usa pedido_service con supabase-py v2 (sin async_session_factory).
El tool es síncrono externamente; la lógica async se ejecuta via ThreadPoolExecutor.
"""

import json
import asyncio
import concurrent.futures
from langchain_core.tools import tool
from app.services.pedido_service import registrar_pedido_con_idempotencia
from app.utils.constants import instrucciones_pago
from app.utils.logger import logger


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future = pool.submit(asyncio.run, coro)
            return future.result()
    else:
        return asyncio.run(coro)


async def _registrar_async(
    cliente: str,
    product_id: str,
    producto_nombre: str,
    cantidad: int,
    precio_unitario: float,
) -> str:
    pedido, fue_creado = await registrar_pedido_con_idempotencia(
        telefono=cliente,
        producto_id=product_id,
        producto_nombre=producto_nombre,
        cantidad=int(cantidad),
        precio_unitario=float(precio_unitario),
        accion="compra",
    )
    return json.dumps(
        {
            "pedido_id": pedido["pedido_id"],
            "cliente": pedido["telefono"],
            "product_id": pedido["producto_id"],
            "producto_nombre": pedido["producto_nombre"],
            "cantidad": pedido["cantidad"],
            "precio_unitario": float(pedido["precio_unitario"]),
            "total": float(pedido["total"]),
            "estado": pedido["estado"],
            "idempotency_key": pedido["idempotency_key"],
            "nuevo_registro": fue_creado,
            "instrucciones_pago": instrucciones_pago(),
        },
        ensure_ascii=False,
    )


@tool
def registrar_pedido(
    cliente: str,
    product_id: str,
    producto_nombre: str,
    cantidad: int,
    precio_unitario: float,
) -> str:
    """Inserta una nueva orden en Supabase con idempotencia SHA-256 cuando el cliente confirma la compra.

    Genera un pedido_id único (formato PED-<timestamp>) con estado 'Pendiente de pago'.
    Si la misma solicitud se repite, devuelve el pedido original sin duplicar.
    """
    try:
        return _run_async(
            _registrar_async(cliente, product_id, producto_nombre, cantidad, precio_unitario)
        )
    except Exception as exc:
        logger.error(f"Error en tool registrar_pedido: {exc}")
        return json.dumps({"error": str(exc)})
