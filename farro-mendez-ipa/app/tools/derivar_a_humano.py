"""Tool: derivar_a_humano para el Agente LangChain.

Usa cola_fallidos_service con supabase-py v2 (sin async_session_factory).
"""

import json
import asyncio
import concurrent.futures
from langchain_core.tools import tool
from app.services.cola_fallidos_service import registrar_caso_escalado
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


async def _derivar_async(cliente: str, pedido_id: str, motivo: str) -> str:
    caso = await registrar_caso_escalado(
        telefono=cliente,
        pedido_id=pedido_id if pedido_id and pedido_id != "N/A" else None,
        motivo=motivo,
    )
    return json.dumps(
        {
            "caso_id": caso["caso_id"],
            "cliente": caso["telefono"],
            "pedido_id": caso.get("pedido_id"),
            "motivo": caso["motivo"],
            "escalado": True,
        },
        ensure_ascii=False,
    )


@tool
def derivar_a_humano(
    cliente: str,
    motivo: str,
    pedido_id: str = "N/A",
) -> str:
    """Escala la atención a un asesor humano registrando el caso en Supabase (tabla casos_escalados).

    Úsala cuando el comprobante falla dos veces consecutivas o ante solicitudes no soportadas.
    """
    try:
        return _run_async(_derivar_async(cliente, pedido_id, motivo))
    except Exception as exc:
        logger.error(f"Error en tool derivar_a_humano: {exc}")
        return json.dumps({"escalado": False, "error": str(exc)})
