"""Tool: buscar_producto_semantico para el Agente LangChain.

Implementa RAG (Retrieval Augmented Generation) sobre el catálogo de productos
usando Supabase pgvector + Google Gemini embeddings.

Permite al agente entender descripciones vagas del cliente:
  "algo para pesar" → Balanza Analítica Digital (similitud: 0.92)
  "equipo de temperatura" → Termómetro Infrarrojo Digital (similitud: 0.88)
"""

import json
import asyncio
import concurrent.futures
from langchain_core.tools import tool
from app.services.vector_service import buscar_producto_semantico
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


async def _buscar_async(consulta: str) -> str:
    productos = await buscar_producto_semantico(consulta, k=3)

    if not productos:
        return json.dumps(
            {
                "mensaje": f"No se encontraron productos similares a '{consulta}'",
                "productos": [],
                "metodo": "busqueda_semantica_pgvector",
            },
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "productos": [
                {
                    "product_id": p["codigo"],
                    "nombre": p["nombre"],
                    "precio": float(p["precio"]),
                    "stock": p["stock"],
                    "similitud_semantica": p["similitud"],
                }
                for p in productos
            ],
            "metodo": "busqueda_semantica_pgvector",
            "total_encontrados": len(productos),
        },
        ensure_ascii=False,
    )


@tool
def buscar_producto_semantico_tool(consulta: str) -> str:
    """Busca productos en el catálogo por similitud semántica usando RAG y pgvector.

    Úsala cuando el cliente describe el producto con palabras vagas o descriptivas
    (ej: 'algo para medir temperatura', 'equipo para pesar poca cantidad').
    Retorna los productos más similares con su precio, stock y puntuación de similitud.
    Es complementaria a consultar_stock_y_precio (que busca por nombre/código exacto).
    """
    try:
        return _run_async(_buscar_async(consulta))
    except Exception as exc:
        logger.error(f"Error en tool buscar_producto_semantico_tool: {exc}")
        return json.dumps({
            "error": str(exc),
            "productos": [],
            "metodo": "busqueda_semantica_pgvector",
        })

