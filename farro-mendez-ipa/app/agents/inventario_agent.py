"""Subagente Deep Agent: Consultor de Inventario y Catálogo.

══════════════════════════════════════════════════════════════════════════════
FARRO MENDEZ CORPORATION S.A.C. — Plataforma IPA Multi-Minimarket
Deep Agent 1 — Inventario Specialist
══════════════════════════════════════════════════════════════════════════════

¿QUÉ ES UN DEEP AGENT?
─────────────────────
Un Deep Agent (o subagente) es un agente LangGraph COMPILADO DE FORMA INDEPENDIENTE
que el Agente Orquestador principal puede invocar como una herramienta (@tool).

Diferencia con un nodo simple:
  - Nodo simple:  función Python dentro del mismo StateGraph del orquestador.
  - Deep Agent:   StateGraph propio, compilado por separado (grafo_inventario),
                  con su propio estado tipado (EstadoInventario),
                  su propio LLM + prompt especializado,
                  y su propia lógica de razonamiento autónomo.

RESPONSABILIDAD DE ESTE SUBAGENTE:
───────────────────────────────────
Especialista en consultas de inventario para la plataforma multi-minimarket.
Recibe una consulta en lenguaje natural del cliente y:
  1. Razona con Gemini sobre qué buscar (semántica).
  2. Consulta el inventario exacto del minimarket específico en Supabase.
  3. Realiza búsqueda semántica RAG (pgvector) si la consulta es descriptiva.
  4. Devuelve un resumen estructurado con disponibilidad, precio y stock.

INVOCACIÓN POR EL ORQUESTADOR:
───────────────────────────────
El orquestador principal llama a este subagente a través de la tool
`consultar_inventario_minimarket`, que ejecuta internamente `grafo_inventario`.

Flujo completo:
  Orquestador → @tool consultar_inventario_minimarket
              → grafo_inventario.invoke({consulta, minimarket_id})
              → [nodo_analizar_consulta] → LCEL análisis semántico
              → [nodo_buscar_inventario] → Supabase + RAG pgvector
              → Respuesta estructurada → Orquestador → Cliente WhatsApp
"""

import asyncio
import json
from typing import Annotated, TypedDict, List, Optional, Dict, Any, Literal

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

from app.config import settings
from app.services.inventario_service import consultar_producto, listar_catalogo
from app.utils.logger import logger


# ════════════════════════════════════════════════════════════════════════════
# ESTADO PROPIO DEL SUBAGENTE DE INVENTARIO
# (Independiente del EstadoAgente del orquestador principal)
# ════════════════════════════════════════════════════════════════════════════
class EstadoInventario(TypedDict):
    """Estado interno del Deep Agent de Inventario.

    Este estado es INDEPENDIENTE del estado del orquestador.
    Permite al subagente razonar autónomamente sobre la consulta.

    Campos:
        messages:       Historial de razonamiento interno del subagente.
        consulta:       Texto libre del cliente (ej: "algo para medir temperatura").
        minimarket_id:  ID del minimarket activo (soporte multi-empresa).
        producto_buscado: Término normalizado extraído por el LLM del subagente.
        resultado_final:  Respuesta estructurada lista para devolver al orquestador.
    """
    messages: Annotated[List[BaseMessage], add_messages]
    consulta: str
    minimarket_id: str
    producto_buscado: str
    resultado_final: str


# ════════════════════════════════════════════════════════════════════════════
# LLM ESPECIALIZADO DEL SUBAGENTE
# ════════════════════════════════════════════════════════════════════════════
def _llm_inventario() -> ChatGoogleGenerativeAI:
    """LLM propio del subagente de inventario — temperatura baja para precisión."""
    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.1,  # Más determinista que el orquestador (0.2)
    )


# ════════════════════════════════════════════════════════════════════════════
# PROMPT ESPECIALIZADO DEL SUBAGENTE (Estructura de Prompt Seguro — Sesión 11)
#
# Estructura recomendada por el docente para prompts de Deep Agents:
#   1. ROL      — qué es el agente y qué NO es
#   2. CONTEXTO — información de negocio relevante
#   3. TAREA    — qué debe hacer exactamente
#   4. FORMATO  — cómo debe responder
#   5. LÍMITES  — qué no debe hacer (seguridad)
# ════════════════════════════════════════════════════════════════════════════
PROMPT_ANALISIS_INVENTARIO = ChatPromptTemplate.from_messages([
    (
        "system",
        # ── ROL ──────────────────────────────────────────────────────────
        "Eres el Subagente Especialista en Inventario de la Plataforma IPA Multi-Minimarket.\n"
        "Tu ÚNICA responsabilidad es interpretar consultas de productos de clientes de minimarkets\n"
        "y extraer el término de búsqueda más preciso posible.\n"
        "NO eres el asistente de ventas (eso es el agente principal).\n"
        "NO respondes al cliente directamente.\n\n"

        # ── CONTEXTO DE NEGOCIO ───────────────────────────────────────────
        "CONTEXTO: Plataforma IPA que atiende múltiples minimarkets en Perú.\n"
        "Minimarket activo: {minimarket_id}\n"
        "Catálogo de referencia general: balanzas, termómetros, mascarillas, alcohol, equipos de medición.\n\n"

        # ── TAREA ─────────────────────────────────────────────────────────
        "TAREA: Analiza la consulta del cliente y extrae el término de búsqueda.\n"
        "Normaliza sinónimos: 'pesar' → 'balanza', 'temperatura' → 'termómetro', etc.\n"
        "Si la consulta menciona un código (P001, P002), úsalo directamente.\n\n"

        # ── FORMATO DE RESPUESTA ──────────────────────────────────────────
        "FORMATO DE RESPUESTA — responde SOLO esta línea:\n"
        "BUSCAR: <término normalizado o código> | TIPO: <exacto|semantico>\n"
        "- 'exacto': nombre o código claro del producto.\n"
        "- 'semantico': descripción vaga que requiere búsqueda semántica RAG.\n\n"

        # ── LÍMITES DE SEGURIDAD ──────────────────────────────────────────
        "LÍMITES:\n"
        "- NO inventes precios ni disponibilidad.\n"
        "- NO respondas fuera del formato indicado.\n"
        "- Si no puedes interpretar la consulta, responde: BUSCAR: desconocido | TIPO: semantico"
    ),
    ("human", "Consulta del cliente para el minimarket {minimarket_id}: \"{consulta}\""),
])

# ── Pipeline LCEL del subagente ──────────────────────────────────────────────
# Composición: Prompt especializado → LLM propio → Parser de texto
cadena_analisis_inventario = (
    PROMPT_ANALISIS_INVENTARIO
    | _llm_inventario()
    | StrOutputParser()
)


# ════════════════════════════════════════════════════════════════════════════
# NODO 1 DEL SUBAGENTE — Análisis Semántico de la Consulta (LCEL)
# ════════════════════════════════════════════════════════════════════════════
async def nodo_analizar_consulta(state: EstadoInventario) -> Dict[str, Any]:
    """Nodo 1 del Subagente: análisis semántico con LCEL pipeline propio.

    Usa cadena_analisis_inventario (LCEL: prompt | llm | parser) para
    normalizar la consulta y determinar el tipo de búsqueda a realizar.
    """
    consulta = state.get("consulta", "")
    minimarket_id = state.get("minimarket_id", "DEFAULT")

    logger.info(f"[SUBAGENTE INVENTARIO] Analizando consulta: '{consulta}' (minimarket={minimarket_id})")

    try:
        # Invocación del Pipeline LCEL especializado del subagente
        analisis = await cadena_analisis_inventario.ainvoke({
            "consulta": consulta,
            "minimarket_id": minimarket_id,
        })
        logger.info(f"[SUBAGENTE INVENTARIO] Análisis LCEL: {analisis}")

        # Parsear la respuesta del subagente
        producto_buscado = consulta  # fallback
        if "BUSCAR:" in analisis:
            partes = analisis.split("|")
            producto_buscado = partes[0].replace("BUSCAR:", "").strip()

        return {
            "messages": [AIMessage(content=f"Análisis completado: {analisis}")],
            "producto_buscado": producto_buscado,
        }

    except Exception as exc:
        logger.warning(f"[SUBAGENTE INVENTARIO] Fallback heurístico en análisis: {exc}")
        return {
            "messages": [AIMessage(content=f"Fallback: usando consulta original")],
            "producto_buscado": consulta,
        }


# ════════════════════════════════════════════════════════════════════════════
# NODO 2 DEL SUBAGENTE — Búsqueda en Inventario (Supabase + RAG)
# ════════════════════════════════════════════════════════════════════════════
async def nodo_buscar_inventario(state: EstadoInventario) -> Dict[str, Any]:
    """Nodo 2 del Subagente: búsqueda real en Supabase con soporte multi-minimarket.

    Consulta el inventario del minimarket específico usando:
    1. Búsqueda exacta/parcial por nombre/código (consultar_producto)
    2. Búsqueda semántica RAG (pgvector) si la exacta falla
    """
    termino = state.get("producto_buscado", "")
    minimarket_id = state.get("minimarket_id", "DEFAULT")

    logger.info(f"[SUBAGENTE INVENTARIO] Buscando '{termino}' en minimarket={minimarket_id}")

    # Búsqueda exacta/parcial en Supabase con filtro multi-minimarket
    # La función consultar_producto ahora acepta minimarket_id para filtrar
    # por empresa cuando la columna existe en BD (post-migración).
    producto = None
    try:
        producto = await consultar_producto(termino, minimarket_id)
    except Exception as exc:
        logger.warning(f"[SUBAGENTE INVENTARIO] Error en consulta exacta: {exc}")

    # ── Búsqueda semántica RAG si no encontró exacto ─────────────────────────
    if not producto:
        try:
            from app.services.vector_service import buscar_producto_semantico
            resultados_rag = await buscar_producto_semantico(termino, k=1)
            if resultados_rag:
                mejor = resultados_rag[0]
                resultado = json.dumps({
                    "encontrado": True,
                    "metodo": "semantico_rag",
                    "minimarket_id": minimarket_id,
                    "producto": {
                        "product_id": mejor["codigo"],
                        "nombre": mejor["nombre"],
                        "precio": mejor["precio"],
                        "stock": mejor["stock"],
                        "disponible": mejor["stock"] > 0,
                        "similitud_semantica": mejor["similitud"],
                    }
                }, ensure_ascii=False)
                return {
                    "messages": [AIMessage(content=resultado)],
                    "resultado_final": resultado,
                }
        except Exception as exc:
            logger.warning(f"[SUBAGENTE INVENTARIO] Error en RAG: {exc}")

    # ── Formato de respuesta final ───────────────────────────────────────────
    if producto:
        resultado = json.dumps({
            "encontrado": True,
            "metodo": "exacto_supabase",
            "minimarket_id": minimarket_id,
            "producto": {
                "product_id": producto["codigo"],
                "nombre": producto["nombre"],
                "precio": float(producto["precio"]),
                "stock": int(producto["stock"]),
                "disponible": int(producto["stock"]) > 0,
            }
        }, ensure_ascii=False)
    else:
        resultado = json.dumps({
            "encontrado": False,
            "minimarket_id": minimarket_id,
            "mensaje": f"No se encontró '{termino}' en el inventario del minimarket {minimarket_id}.",
        }, ensure_ascii=False)

    logger.info(f"[SUBAGENTE INVENTARIO] Resultado: {resultado[:200]}")
    return {
        "messages": [AIMessage(content=resultado)],
        "resultado_final": resultado,
    }


# ════════════════════════════════════════════════════════════════════════════
# COMPILACIÓN DEL SUBAGENTE (StateGraph independiente)
# ════════════════════════════════════════════════════════════════════════════
_builder_inventario = StateGraph(EstadoInventario)
_builder_inventario.add_node("analizar_consulta", nodo_analizar_consulta)
_builder_inventario.add_node("buscar_inventario", nodo_buscar_inventario)
_builder_inventario.add_edge(START, "analizar_consulta")
_builder_inventario.add_edge("analizar_consulta", "buscar_inventario")
_builder_inventario.add_edge("buscar_inventario", END)

# Grafo compilado del subagente — instancia independiente del orquestador
grafo_inventario = _builder_inventario.compile()


# ════════════════════════════════════════════════════════════════════════════
# @TOOL — INTERFAZ PARA EL ORQUESTADOR PRINCIPAL
#
# Esta función es la ÚNICA forma en que el orquestador invoca al subagente.
# El orquestador la ve como cualquier otra herramienta (@tool), pero internamente
# ejecuta un StateGraph completo e independiente.
# ════════════════════════════════════════════════════════════════════════════
def _run_async(coro):
    """Ejecuta una corrutina desde un contexto síncrono (compatibilidad con @tool)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


async def _invocar_subagente_inventario(consulta: str, minimarket_id: str) -> str:
    """Invoca el grafo_inventario de forma asíncrona."""
    resultado = await grafo_inventario.ainvoke({
        "messages": [HumanMessage(content=consulta)],
        "consulta": consulta,
        "minimarket_id": minimarket_id,
        "producto_buscado": "",
        "resultado_final": "",
    })
    return resultado.get("resultado_final", json.dumps({"encontrado": False, "mensaje": "Sin resultado"}))


@tool
def consultar_inventario_minimarket(consulta: str, minimarket_id: str = "DEFAULT") -> str:
    """[DEEP AGENT] Subagente especialista en inventario. Consulta productos por minimarket.

    Este tool invoca internamente un StateGraph de LangGraph independiente
    (grafo_inventario) que razona autónomamente sobre la consulta del cliente.

    Úsala para:
    - Verificar disponibilidad y precio de un producto.
    - Buscar por descripción vaga (RAG semántico).
    - Consultar el inventario de un minimarket específico.

    Args:
        consulta:      Texto del cliente (ej: "balanza analítica", "algo para pesar").
        minimarket_id: ID del minimarket activo (ej: "FARRO-001", "MINIMARKET-002").

    Returns:
        JSON string con {encontrado, metodo, minimarket_id, producto: {nombre, precio, stock}}.
    """
    try:
        return _run_async(_invocar_subagente_inventario(consulta, minimarket_id))
    except Exception as exc:
        logger.error(f"[DEEP AGENT INVENTARIO] Error invocando subagente: {exc}")
        return json.dumps({
            "encontrado": False,
            "error": str(exc),
            "minimarket_id": minimarket_id,
        })

