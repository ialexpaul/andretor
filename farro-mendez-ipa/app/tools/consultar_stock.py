"""Tool: consultar_stock_y_precio para el Agente LangChain.

Usa supabase-py v2 a través de inventario_service (sin async_session_factory).
El tool es síncrono externamente pero delega a funciones async via ThreadPoolExecutor.
"""

import json
import asyncio
import concurrent.futures
from langchain_core.tools import tool
from app.services.inventario_service import consultar_producto, listar_catalogo
from app.utils.logger import logger


def _run_async(coro):
    """Ejecuta una corrutina desde un contexto síncrono (loop existente o nuevo)."""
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


async def _consultar_async(termino: str) -> str:
    if termino and termino.strip():
        producto = await consultar_producto(termino)
        if producto:
            return json.dumps(
                {
                    "productos": [
                        {
                            "product_id": producto["codigo"],
                            "nombre": producto["nombre"],
                            "precio": float(producto["precio"]),
                            "stock": producto["stock"],
                        }
                    ]
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {"mensaje": f"No se encontraron productos con '{termino}'", "productos": []},
            ensure_ascii=False,
        )
    else:
        catalogo = await listar_catalogo()
        productos = [
            {
                "product_id": p["codigo"],
                "nombre": p["nombre"],
                "precio": float(p["precio"]),
                "stock": p["stock"],
            }
            for p in catalogo
        ]
        return json.dumps({"productos": productos}, ensure_ascii=False)


@tool
def consultar_stock_y_precio(producto: str = "") -> str:
    """Consulta la base de datos de productos e inventario en Supabase.

    Devuelve los productos con product_id, nombre, precio y stock disponible.
    Úsala para verificar disponibilidad y precio de lo que pide el cliente.
    Si producto está vacío, devuelve el catálogo completo.
    """
    try:
        return _run_async(_consultar_async(producto))
    except Exception as exc:
        logger.error(f"Error en tool consultar_stock_y_precio: {exc}")
        return json.dumps({"error": str(exc), "productos": []})
