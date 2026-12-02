"""Tool: registrar_venta para el Agente LangChain.

Usa venta_service con supabase-py v2 (sin async_session_factory).
"""

import json
import asyncio
import concurrent.futures
from langchain_core.tools import tool
from app.services.venta_service import registrar_venta_y_actualizar_stock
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


async def _registrar_venta_async(
    pedido_id: str, cliente: str, monto: float, operacion: str
) -> str:
    try:
        venta, nuevo_stock = await registrar_venta_y_actualizar_stock(
            pedido_id=pedido_id,
            telefono=cliente,
            monto=float(monto),
            operacion=operacion,
        )
        return json.dumps(
            {
                "venta_id": venta["venta_id"],
                "pedido_id": venta["pedido_id"],
                "cliente": venta["telefono"],
                "monto": float(venta["monto"]),
                "operacion": venta["operacion"],
                "estado": venta["estado"],
                "nuevo_stock": nuevo_stock,
                "exito": True,
            },
            ensure_ascii=False,
        )
    except Exception as exc:
        return json.dumps({"exito": False, "error": str(exc)}, ensure_ascii=False)


@tool
def registrar_venta(
    pedido_id: str,
    cliente: str,
    monto: float,
    operacion: str,
) -> str:
    """Inserta el registro definitivo de la venta en Supabase cuando el comprobante es válido.

    Actualiza el estado del pedido a 'Pagado' y descuenta automáticamente el stock en inventario.
    """
    try:
        return _run_async(_registrar_venta_async(pedido_id, cliente, monto, operacion))
    except Exception as exc:
        logger.error(f"Error en tool registrar_venta: {exc}")
        return json.dumps({"exito": False, "error": str(exc)})
