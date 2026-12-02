"""Servicio de Base de Datos Vectorial — Supabase pgvector + LangChain Embeddings.

FARRO MENDEZ CORPORATION S.A.C. — IPA Platform
Capa 1 del Ecosistema LangChain: langchain-core + SupabaseVectorStore + langchain-google-genai

Implementa RAG (Retrieval Augmented Generation) sobre el catálogo de productos:
- GoogleGenerativeAIEmbeddings: clase nativa de LangChain con trazabilidad LangSmith completa
  (callbacks automáticos, aparece en LangSmith dashboard como nodo 'Embeddings')
- Modelo: models/gemini-embedding-001 (3072 dimensiones) via langchain-google-genai 4.4.x
  que internamente usa el SDK google-genai v2 (endpoint v1, NO v1beta)
- Almacena y busca por similitud coseno en Supabase pgvector (3072 dimensiones)

Flujo RAG con trazabilidad completa:
  Texto → GoogleGenerativeAIEmbeddings (LangChain) → LangSmith trace → pgvector → Productos relevantes
"""

import asyncio
from typing import List

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.vectorstores import SupabaseVectorStore
from langchain_core.documents import Document

from app.database import supabase_client
from app.config import settings
from app.utils.logger import logger


# ============================================================================
# DIMENSIÓN DEL MODELO DE EMBEDDINGS
# ============================================================================
_EMBED_DIM = 3072  # Dimensión de gemini-embedding-001


# ============================================================================
# FACTORY DE EMBEDDINGS (GoogleGenerativeAIEmbeddings — LangSmith nativo)
# ============================================================================

def _get_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Instancia GoogleGenerativeAIEmbeddings con trazabilidad LangSmith completa.

    GoogleGenerativeAIEmbeddings (langchain-google-genai >= 4.4.0):
    - Hereda langchain_core.embeddings.Embeddings → LangSmith la registra automáticamente
    - Internamente usa google-genai SDK v2 (endpoint v1, soporta gemini-embedding-001)
    - NO usa v1beta (el que fallaba con embedding-001 y text-embedding-004)
    """
    return GoogleGenerativeAIEmbeddings(
        model="models/gemini-embedding-001",
        google_api_key=settings.GEMINI_API_KEY,
    )


def _get_vector_store() -> SupabaseVectorStore:
    """Crea el SupabaseVectorStore apuntando a inventario_embeddings.

    LangChain usa la función SQL 'match_productos' para búsquedas de similitud.
    """
    return SupabaseVectorStore(
        client=supabase_client,
        embedding=_get_embeddings(),
        table_name="inventario_embeddings",
        query_name="match_productos",
    )


# ============================================================================
# CONSTRUCCIÓN DEL TEXTO DE CADA PRODUCTO
# ============================================================================

def _texto_producto(producto: dict) -> str:
    """Construye una descripción enriquecida del producto para el embedding."""
    return (
        f"Producto: {producto['nombre']}. "
        f"Código: {producto['codigo']}. "
        f"Precio: S/ {float(producto['precio']):.2f}. "
        f"Stock: {producto['stock']} unidades. "
        f"Categoría: instrumentos de medición y equipamiento comercial."
    )


# ============================================================================
# INDEXACIÓN (helpers síncronos — se ejecutan via asyncio.to_thread)
# ============================================================================

def _indexar_catalogo_sync(productos: List[dict]) -> int:
    """Genera embeddings e indexa el catálogo en Supabase pgvector.

    Usa GoogleGenerativeAIEmbeddings (LangChain) con gemini-embedding-001 (3072 dims).
    Limpia los embeddings anteriores antes de reinsertar.
    Cada llamada a embed aparece automáticamente en LangSmith con callbacks nativos.
    """
    if not productos:
        logger.warning("[VECTOR] Catálogo vacío — nada que indexar.")
        return 0

    # Limpiar embeddings anteriores
    supabase_client.table("inventario_embeddings").delete().neq("id", 0).execute()

    documentos = [
        Document(
            page_content=_texto_producto(p),
            metadata={
                "codigo": p["codigo"],
                "nombre": p["nombre"],
                "precio": float(p["precio"]),
                "stock":  int(p["stock"]),
            },
        )
        for p in productos
    ]

    vector_store = _get_vector_store()
    vector_store.add_documents(documentos)

    logger.info(f"[VECTOR] {len(documentos)} productos indexados en pgvector.")
    return len(documentos)


def _buscar_semantico_sync(consulta: str, k: int = 3) -> List[dict]:
    """Busca los k productos más similares a la consulta usando similitud coseno."""
    vector_store = _get_vector_store()
    resultados = vector_store.similarity_search_with_relevance_scores(consulta, k=k)

    productos = []
    for doc, score in resultados:
        if score >= 0.5:
            productos.append({
                "nombre":    doc.metadata.get("nombre"),
                "codigo":    doc.metadata.get("codigo"),
                "precio":    doc.metadata.get("precio"),
                "stock":     doc.metadata.get("stock"),
                "similitud": round(score, 4),
            })
    return productos


def _conteo_embeddings_sync() -> int:
    res = (
        supabase_client.table("inventario_embeddings")
        .select("id", count="exact")
        .execute()
    )
    return res.count or 0


# ============================================================================
# API PÚBLICA ASÍNCRONA
# ============================================================================

async def indexar_catalogo_vectorial(productos: List[dict]) -> int:
    """Indexa el catálogo en Supabase pgvector usando GoogleGenerativeAIEmbeddings (LangChain)."""
    return await asyncio.to_thread(_indexar_catalogo_sync, productos)


async def buscar_producto_semantico(consulta: str, k: int = 3) -> List[dict]:
    """Busca productos por similitud semántica con RAG sobre pgvector.

    Args:
        consulta: Descripción libre del cliente (ej: "algo para pesar poco").
        k: Máximo de resultados.
    """
    return await asyncio.to_thread(_buscar_semantico_sync, consulta, k)


async def verificar_indice_vectorial() -> dict:
    """Verifica el estado del índice vectorial en Supabase pgvector."""
    try:
        total = await asyncio.to_thread(_conteo_embeddings_sync)
        return {
            "indexado":          total > 0,
            "total_embeddings":  total,
            "modelo_embeddings": "models/gemini-embedding-001 (GoogleGenerativeAIEmbeddings — LangSmith nativo)",
            "dimensiones":       _EMBED_DIM,
            "estado":            "operativo" if total > 0 else "sin_indexar",
        }
    except Exception as exc:
        logger.error(f"[VECTOR] Error verificando índice: {exc}")
        return {
            "indexado":         False,
            "total_embeddings": 0,
            "estado":           f"error: {exc}",
        }
