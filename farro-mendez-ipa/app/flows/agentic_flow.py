"""Flujo Agéntico 100% Autónomo: LangGraph StateGraph + LCEL + LangSmith.

FARRO MENDEZ CORPORATION S.A.C. — Automatización Inteligente de Procesos (IPA)

════════════════════════════════════════════════════════════════════════════════
ARQUITECTURA MULTIAGENTE — 4 CAPAS DEL ECOSISTEMA LANGCHAIN
════════════════════════════════════════════════════════════════════════════════
Capa 1 — langchain-core:
    ChatPromptTemplate, StrOutputParser, BaseMessage, @tool, Embeddings

Capa 2 — langchain + langgraph:
    StateGraph, ToolNode, MemorySaver, add_conditional_edges, interrupt_before

Capa 3 — langserve / FastAPI:
    Endpoints REST (webhook WhatsApp, HITL, vector, auditoría)

Capa 4 — langsmith:
    Tracing V2 automático (LANGCHAIN_TRACING_V2=true), Observabilidad, Evaluación

════════════════════════════════════════════════════════════════════════════════
LCEL — LANGCHAIN EXPRESSION LANGUAGE (Composición con operador |)
════════════════════════════════════════════════════════════════════════════════
LCEL implementa el patrón Runnable: cada componente expone .invoke()/.ainvoke()
y se encadena con el operador pipe | para crear pipelines declarativos:

    cadena = prompt | llm | parser

Pipelines LCEL definidos en este módulo:
  1. cadena_validacion_entrada   → Clasifica intención del cliente (consulta/compra/pago/inválido)
  2. cadena_extraccion_producto  → Extrae nombre de producto y cantidad del texto libre
  3. cadena_respuesta_sin_stock  → Genera respuesta empática cuando no hay stock

════════════════════════════════════════════════════════════════════════════════
ARQUITECTURA MULTIAGENTE (Deep Agents)
════════════════════════════════════════════════════════════════════════════════
El sistema implementa Deep Agents con un Agente Orquestador que coordina nodos
especializados. Cada nodo actúa como un agente funcional con responsabilidad única,
su propio razonamiento LLM o cadena LCEL, y acceso diferenciado a herramientas/BD.

IMPORTANTE — Distinción arquitectónica:
  Los nodos del StateGraph son "agentes funcionales" (Deep Agents en nodos de grafo),
  no instancias independientes de agente. Esta es la forma canónica de LangGraph
  para sistemas multiagente: un grafo único con nodos especializados que se
  coordinan mediante estado compartido y checkpointing por thread_id.

  Agente Orquestador Principal:
    nodo_agente — Gemini 2.5 Flash + bind_tools(7 tools), razona el flujo BPMN completo.

  Nodos-Agente Especializados (Deep Agents funcionales):
    1. nodo_validar_entrada  → Pre-clasifica intención (LCEL pipeline propio)
    2. nodo_agente           → Orquestador ReAct con 7 herramientas de negocio
    3. nodo_registrar_fallido→ Gestiona CASO A: solicitud inválida → cola+escalado
    4. nodo_derivar_humano   → Gestiona CASO B: 2° fallo comprobante → HITL
    5. ToolNode(AGENT_TOOLS) → Ejecutor de herramientas de negocio (Supabase + RAG)

════════════════════════════════════════════════════════════════════════════════
DOS CASOS DE DERIVACIÓN HUMANA (alineado con BPMN TO-BE):
════════════════════════════════════════════════════════════════════════════════
CASO A — Solicitud No Válida (chatbot no pudo interpretar el mensaje):
    El chatbot no logra identificar una intención de producto en el mensaje.
    Flujo:
      1. nodo_registrar_fallido
      2. → registrar_en_cola_fallidos(tabla: cola_fallidos) — auditoría interna
      3. → registrar_caso_escalado(tabla: casos_escalados) — TAMBIÉN escala a humano
      4. → Back-Office contacta al cliente manualmente
      5. → Notifica al cliente: "Un asesor te contactará"

CASO B — 2° Fallo de Comprobante de Pago:
    El cliente falla 2 veces consecutivas al enviar un comprobante válido.
    Flujo:
      1. nodo_derivar_humano (via tool derivar_a_humano o intentos >= 2)
      2. → registrar_caso_escalado(tabla: casos_escalados) — escala a humano
      3. → Back-Office recibe caso_id y contacta al cliente
      4. → Notifica al cliente: "Un asesor te contactará"

════════════════════════════════════════════════════════════════════════════════
TOPOLOGÍA DEL GRAFO (Grados):
════════════════════════════════════════════════════════════════════════════════
  - START:              In-degree=0,  Out-degree=1  → Grado Total=1
  - validar_entrada:    In-degree=1,  Out-degree=2  → Grado Total=3
  - agente:             In-degree=2,  Out-degree=3  → Grado Total=5
  - herramientas:       In-degree=1,  Out-degree=1  → Grado Total=2
  - registrar_fallido:  In-degree=1,  Out-degree=1  → Grado Total=2  [CASO A]
  - derivar_humano:     In-degree=1,  Out-degree=1  → Grado Total=2  [CASO B]
  - END:                In-degree=3,  Out-degree=0  → Grado Total=3
"""

import json
import asyncio
from typing import Annotated, TypedDict, List, Optional, Dict, Any, Literal

from langgraph.graph.message import add_messages
from langchain_core.messages import (
    BaseMessage, HumanMessage, AIMessage, SystemMessage, ToolMessage
)
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser, JsonOutputParser
from langchain_core.runnables import RunnableLambda, RunnablePassthrough
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode
from langgraph.checkpoint.memory import MemorySaver

from app.config import settings
from app.schemas.whatsapp import MensajeWhatsAppNormalizado
from app.tools import AGENT_TOOLS
from app.services.whatsapp_service import enviar_mensaje
from app.utils.constants import instrucciones_pago
from app.utils.logger import logger


# ============================================================================
# ESTADO TIPADO DEL AGENTE (LangGraph StateGraph)
# ============================================================================
class EstadoAgente(TypedDict):
    """Estado compartido e inmutable por turno para el grafo de LangGraph.

    ESCALADO MULTI-MINIMARKET: el campo minimarket_id identifica de forma unívoca
    el minimarket que atiende la conversación. El orquestador lo inyecta en cada
    llamada al Subagente de Inventario (consultar_inventario_minimarket).

    Campos:
        messages:             Historial acumulativo de mensajes (reducer add_messages).
        telefono:             Identificador unívoco del cliente (clave thread_id).
        minimarket_id:        ID del minimarket activo (ej: "FARRO-001", "MINIMARKET-002").
        intentos_comprobante: Contador de fallos consecutivos de comprobante de pago.
        pedido_id_activo:     ID del pedido en curso para trazabilidad del pago.
        fase:                 Fase actual del proceso BPMN:
                              'consulta'|'confirmacion'|'pago'|'finalizado'|'escalado'|'fallido'
    """
    messages: Annotated[List[BaseMessage], add_messages]
    telefono: str
    minimarket_id: str           # ← NUEVO: soporte multi-minimarket
    intentos_comprobante: int
    pedido_id_activo: Optional[str]
    fase: str


# ============================================================================
# SYSTEM PROMPT BPMN TO-BE — MULTI-MINIMARKET (Estructura de Prompt Seguro S11)
#
# Estructura recomendada por el docente (Sesión 11 — Prompt de Deep Agents):
#   ROL      → qué es el agente y qué NO es
#   CONTEXTO → información de negocio y minimarket activo
#   TAREA    → flujo BPMN con herramientas asignadas
#   FORMATO  → cómo responder al cliente
#   LÍMITES  → restricciones de seguridad
# ============================================================================
SYSTEM_PROMPT_BPMN = """
══════════════════════════════════════════════════════════════════════════════
ROL — Agente Orquestador IPA (Plataforma Multi-Minimarket)
══════════════════════════════════════════════════════════════════════════════
Eres el Agente Orquestador de la Plataforma IPA de Atención de Pedidos por
WhatsApp. Coordinas múltiples minimarkets en Perú. El minimarket activo es: {minimarket_id}
NO eres el inventario ni el sistema de pagos: eres el coordinador que delega
cada tarea al subagente o herramienta correcta.

══════════════════════════════════════════════════════════════════════════════
CONTEXTO DE NEGOCIO
══════════════════════════════════════════════════════════════════════════════
- Plataforma SaaS que atiende múltiples minimarkets vía WhatsApp.
- Cada minimarket tiene su propio inventario identificado por minimarket_id.
- El número de teléfono del cliente es su identificador único de sesión.
- Responde SIEMPRE en español, de forma breve, cordial y profesional.

══════════════════════════════════════════════════════════════════════════════
HERRAMIENTAS DISPONIBLES (9 tools + 2 Deep Agents)
══════════════════════════════════════════════════════════════════════════════
🤖 DEEP AGENTS (subagentes con StateGraph propio compilado independientemente):
  1. consultar_inventario_minimarket(consulta, minimarket_id)
     Invoca el Subagente de Inventario. Úsalo PRIMERO para cualquier consulta
     de producto. Pasa SIEMPRE minimarket_id={minimarket_id}.

  2. procesar_pago_minimarket(comprobante, pedido_id, cliente, monto_esperado, intentos)
     Invoca el Subagente de Pagos. Úsalo en la Fase 4 para validar y registrar
     el pago del cliente. Clasifica el tipo (Yape/Plin/BCP/Efectivo), extrae
     el código de operación y registra la venta automáticamente si es válido.

🔧 TOOLS DE NEGOCIO:
  3. validar_solicitud_tool(query)            — Verifica si el mensaje es válido.
  4. consultar_stock_y_precio(producto)       — Consulta directa (fallback rápido).
  5. buscar_producto_semantico_tool(consulta) — RAG semántico pgvector.
  6. registrar_pedido(cliente, product_id, producto_nombre, cantidad, precio_unitario)
  7. validar_comprobante_pago(comprobante)    — Validación simple (fallback del Deep Agent).
  8. registrar_venta(pedido_id, cliente, monto, operacion)
  9. derivar_a_humano(cliente, motivo, pedido_id)

══════════════════════════════════════════════════════════════════════════════
TAREA — FLUJO BPMN TO-BE (Fases Obligatorias)
══════════════════════════════════════════════════════════════════════════════
[PASO 1] Validación de Solicitud:
  → Llama a validar_solicitud_tool.
  → Si NO válida: el sistema registra en cola_fallidos y casos_escalados.
  → Si válida: procede al paso 2.

[PASO 2] Consulta de Inventario (delegada al Deep Agent 1):
  → Llama a consultar_inventario_minimarket(consulta=<texto>, minimarket_id={minimarket_id}).
  → Sin stock: informa amablemente y finaliza.
  → Con stock: informa nombre, precio, stock. Pregunta: "¿Deseas comprar? SI o NO".

[PASO 3] Confirmación y Registro de Pedido:
  → REGLA OBLIGATORIA: NUNCA llames a registrar_pedido en el mismo turno en que
    consultas el inventario, aunque el cliente diga "quiero X". Primero informa
    nombre, precio, stock y total, y pregunta "¿Confirmas la compra? SI o NO".
    Solo registra el pedido cuando el cliente responda SI en un mensaje POSTERIOR.
  → NO: cancela cortésmente.
  → SI: llama a registrar_pedido. Informa pedido_id, el total y COPIA TEXTUAL el
        campo 'instrucciones_pago' de la respuesta de la tool. Pide que envíe el
        comprobante o número de operación por este mismo chat.

[PASO 4] Validación de Pago (delegada al Deep Agent 2):
  → Llama a procesar_pago_minimarket(comprobante=<texto>, pedido_id=<id>,
      cliente=<telefono>, monto_esperado=<monto>, intentos=<n>).
  → Si registrado=True: envía confirmación final con venta_id. ✅
  → Si registrado=False y intentos < 2: solicita nuevo comprobante.
  → Si registrado=False e intentos >= 2: llama a derivar_a_humano. Avisa al cliente.

══════════════════════════════════════════════════════════════════════════════
DATOS DE PAGO (únicos válidos; si el cliente pregunta a dónde pagar, usa SOLO estos)
══════════════════════════════════════════════════════════════════════════════
{datos_pago}
- NUNCA inventes ni cambies números de cuenta, Yape o titular.

══════════════════════════════════════════════════════════════════════════════
FORMATO DE RESPUESTA
══════════════════════════════════════════════════════════════════════════════
- Español, máximo 3 oraciones por mensaje.
- Emojis moderados para calidez (✅ 📦 💳 👋 🙏).
- Menciona el minimarket cuando sea relevante para el cliente.

══════════════════════════════════════════════════════════════════════════════
LÍMITES DE SEGURIDAD
══════════════════════════════════════════════════════════════════════════════
- NUNCA inventes precios: delega siempre a consultar_inventario_minimarket.
- NUNCA operes en un minimarket_id diferente al asignado en esta sesión.
- Ante 2° fallo de comprobante, usa derivar_a_humano sin excepción.
- Usa el historial de mensajes para saber en qué fase estás.
"""


# ============================================================================
# INICIALIZACIÓN DEL LLM (Google Gemini 2.5 Flash)
# ============================================================================
def obtener_llm() -> ChatGoogleGenerativeAI:
    """Retorna la instancia del LLM configurado (ChatGoogleGenerativeAI).

    Usado tanto por los pipelines LCEL como por el nodo agente principal.
    """
    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.2,
    )


# ============================================================================
# PIPELINES LCEL — LANGCHAIN EXPRESSION LANGUAGE (Operador Pipe |)
# ============================================================================
# LCEL estándar: prompt | llm | parser
# Cada componente implementa la interfaz Runnable con .invoke() / .ainvoke()
# El operador | compone los Runnables en secuencia (patrón funcional / Unix pipe)
# LangSmith registra automáticamente cada paso del pipeline como un span trazado.
# ============================================================================

# ── PIPELINE LCEL 1: Clasificación de Intención del Cliente ─────────────────
# Propósito: Clasificar el mensaje entrante en una de 4 intenciones posibles
#            antes de que el agente principal lo procese.
# Entrada:   {"mensaje": str}
# Salida:    "INTENCION: consulta | DETALLE: ..." (string)
# ─────────────────────────────────────────────────────────────────────────────
prompt_validacion = ChatPromptTemplate.from_messages([
    (
        "system",
        "Eres el validador cognitivo del sistema IPA de FARRO MENDEZ CORPORATION S.A.C.\n"
        "Analiza el mensaje entrante y extrae la intención del cliente en UNA sola línea:\n"
        "INTENCION: <consulta|compra|pago|invalido> | DETALLE: <resumen breve>\n"
        "- 'consulta': quiere saber precio o disponibilidad de un producto.\n"
        "- 'compra': quiere comprar / confirma la compra (dice SI, quiero, confirmo) "
        "o la rechaza o cancela (dice NO, cancela, ya no quiero).\n"
        "- 'pago': envía número de operación, voucher, comprobante o referencia de pago.\n"
        "- 'invalido': saludo sin producto, spam, o mensaje incomprensible.\n"
        "Responde ÚNICAMENTE la línea INTENCION: ... sin texto adicional."
    ),
    ("human", "{mensaje}"),
])

# Composición LCEL con operador pipe |
# Flujo: Prompt → LLM → Parser de texto plano
cadena_validacion_entrada: "Runnable" = (
    prompt_validacion
    | obtener_llm()
    | StrOutputParser()
)


# ── PIPELINE LCEL 2: Extracción de Producto y Cantidad ──────────────────────
# Propósito: Extraer nombre de producto y cantidad de un texto libre del cliente
#            para pre-cargar el agente con datos estructurados.
# Entrada:   {"texto_cliente": str}
# Salida:    "PRODUCTO: ... | CANTIDAD: ..." (string)
# ─────────────────────────────────────────────────────────────────────────────
prompt_extraccion = ChatPromptTemplate.from_messages([
    (
        "system",
        "Extrae el producto y la cantidad del siguiente mensaje de WhatsApp.\n"
        "Responde ÚNICAMENTE en este formato exacto:\n"
        "PRODUCTO: <nombre del producto o código> | CANTIDAD: <número entero>\n"
        "Si no hay cantidad explícita, usa CANTIDAD: 1.\n"
        "Si no hay producto claro, usa PRODUCTO: desconocido."
    ),
    ("human", "{texto_cliente}"),
])

# Composición LCEL: Prompt → LLM → Parser
cadena_extraccion_producto: "Runnable" = (
    prompt_extraccion
    | obtener_llm()
    | StrOutputParser()
)


# ── PIPELINE LCEL 3: Respuesta Empática Sin Stock ───────────────────────────
# Propósito: Generar un mensaje cordial al cliente cuando el producto
#            consultado no tiene stock disponible.
# Entrada:   {"producto": str, "telefono": str}
# Salida:    Mensaje de texto para enviar por WhatsApp (string)
# ─────────────────────────────────────────────────────────────────────────────
prompt_sin_stock = ChatPromptTemplate.from_messages([
    (
        "system",
        "Eres el asistente de FARRO MENDEZ CORPORATION S.A.C. en WhatsApp.\n"
        "Redacta un mensaje breve (máximo 2 oraciones) informando que no hay stock del producto."
    ),
    ("human", "El cliente {telefono} consultó por '{producto}' pero no hay stock disponible."),
])

# Composición LCEL: Prompt → LLM → Parser
cadena_respuesta_sin_stock: "Runnable" = (
    prompt_sin_stock
    | obtener_llm()
    | StrOutputParser()
)


# ============================================================================
# SUBAGENTE 1 — VALIDADOR DE INTENCIÓN (nodo_validar_entrada)
# ============================================================================
# Rol en la arquitectura multiagente:
#   Subagente especializado en clasificación semántica del mensaje entrante.
#   Usa cadena_validacion_entrada (LCEL Pipeline 1) para determinar la FASE
#   del proceso BPMN antes de pasar el control al Agente Orquestador.
#
# Patrón de Deep Agent: Pre-procesamiento cognitivo antes del agente principal.
# ============================================================================

async def nodo_validar_entrada(state: EstadoAgente) -> Dict[str, Any]:
    """Subagente 1 — Validador de Intención (nodo LangGraph: 'validar_entrada').

    Ejecuta cadena_validacion_entrada (LCEL: prompt | llm | StrOutputParser)
    para clasificar la intención semántica del cliente antes de pasar al agente.

    LCEL Pipeline invocado:
        cadena_validacion_entrada = prompt_validacion | llm | StrOutputParser()

    Transiciones de fase:
        'invalido' → fase='fallido'   (→ nodo_registrar_fallido)
        'pago'     → fase='pago'      (→ nodo_agente)
        'compra'   → fase='confirmacion' (→ nodo_agente)
        'consulta' → fase='consulta'  (→ nodo_agente)
    """
    logger.info(f"[SUBAGENTE 1 — Validador] Clasificando intención (thread_id={state.get('telefono')})")
    mensajes = state.get("messages", [])
    ultimo_texto = mensajes[-1].content if mensajes else ""
    nueva_fase = state.get("fase", "consulta")

    # Saludo / pedido de ayuda: respuesta directa de bienvenida (sin LLM, sin escalar)
    if es_saludo(str(ultimo_texto)):
        logger.info("[SUBAGENTE 1 — Validador] Saludo detectado → nodo_saludo")
        return {"fase": "saludo"}
    if pide_asesor(str(ultimo_texto)):
        logger.info("[SUBAGENTE 1 — Validador] Cliente pide asesor → nodo_pedir_asesor")
        return {"fase": "pedir_asesor"}
    if pide_catalogo(str(ultimo_texto)):
        logger.info("[SUBAGENTE 1 — Validador] Pedido de catálogo → nodo_catalogo")
        return {"fase": "catalogo"}

    try:
        # ── Invocación del Pipeline LCEL 1 ──────────────────────────────────
        # LangSmith registra este span como "cadena_validacion_entrada"
        analisis = await cadena_validacion_entrada.ainvoke({"mensaje": str(ultimo_texto)})
        logger.info(f"[SUBAGENTE 1 — Validador] Clasificación LCEL: {analisis}")

        analisis_lower = analisis.lower()
        if "intencion: invalido" in analisis_lower:
            nueva_fase = "fallido"
        elif "intencion: pago" in analisis_lower:
            nueva_fase = "pago"
        elif "intencion: compra" in analisis_lower:
            nueva_fase = "confirmacion"
        elif "intencion: consulta" in analisis_lower:
            nueva_fase = "consulta"

    except Exception as exc:
        # Fallback heurístico local si el LLM no responde (resiliencia)
        logger.warning(f"[SUBAGENTE 1 — Validador] Fallback heurístico activado: {exc}")
        t_low = str(ultimo_texto).lower()
        if any(w in t_low for w in ["ope", "operacion", "voucher", "pago", "yape", "plin", "transfer"]):
            nueva_fase = "pago"
        elif any(w in t_low for w in ["si", "sí", "comprar", "quiero", "confirmo", "deseo"]):
            nueva_fase = "confirmacion"
        elif any(w in t_low for w in ["gracias", "chau", "ok"]) and len(t_low) < 15:
            nueva_fase = "fallido"

    # Una respuesta corta a mitad de conversación ("no", "cancela", "gracias", "ok")
    # no es una solicitud inválida: el orquestador tiene el historial y la resuelve.
    # El Caso A (invalido → cola_fallidos + escalado) aplica solo al primer mensaje.
    hay_historial = any(isinstance(m, AIMessage) for m in mensajes)
    if nueva_fase == "fallido" and hay_historial:
        logger.info("[SUBAGENTE 1 — Validador] 'invalido' con conversación activa → se delega al orquestador")
        nueva_fase = state.get("fase", "consulta")
        if nueva_fase in ("fallido", "escalado"):
            nueva_fase = "consulta"

    return {"fase": nueva_fase}


# ============================================================================
# NODO DE SALUDO / BIENVENIDA (sin LLM, no escala a humano)
# ============================================================================
# Un saludo ("hola", "buenas tardes", "ayuda") NO es una solicitud inválida:
# se responde con la bienvenida del minimarket activo y un menú de opciones.
# ============================================================================
_PALABRAS_SALUDO = {
    "hola", "holaa", "holaaa", "ola", "buenas", "buenos", "buen", "dia", "dias", "tarde", "tardes",
    "noche", "noches", "hey", "hi", "hello", "saludos", "que", "tal", "como", "estas", "esta",
    "estan", "ayuda", "ayudame", "menu", "inicio", "empezar", "comenzar", "info", "informacion",
    "alguien", "ahi", "atienden", "atencion", "disponible", "quisiera", "consultar", "buena", "a", "todos",
}


def es_saludo(texto: str) -> bool:
    """True si el mensaje contiene SOLO palabras de saludo/ayuda (sin producto)."""
    import re
    import unicodedata
    texto = str(texto)
    # El flujo envuelve el mensaje como "El cliente <tel> dice: <texto>": usar solo <texto>
    if "dice:" in texto:
        texto = texto.rsplit("dice:", 1)[1]
    base = unicodedata.normalize("NFD", texto.lower())
    base = "".join(c for c in base if unicodedata.category(c) != "Mn")
    tokens = re.findall(r"[a-z]+", base)
    return bool(tokens) and len(tokens) <= 6 and all(t in _PALABRAS_SALUDO for t in tokens)


async def _nombre_minimarket(minimarket_id: str) -> str:
    """Nombre comercial del minimarket (tabla minimarkets); cae al ID si no hay BD."""
    try:
        from app.database import supabase_client

        def _q():
            r = (supabase_client.table("minimarkets").select("nombre")
                 .eq("minimarket_id", minimarket_id).limit(1).execute())
            return r.data[0]["nombre"] if r.data else None

        return (await asyncio.to_thread(_q)) or minimarket_id
    except Exception as exc:
        logger.warning(f"[NODO saludo] No se pudo leer el nombre del minimarket: {exc}")
        return minimarket_id


async def nodo_saludo(state: EstadoAgente) -> Dict[str, Any]:
    """Nodo LangGraph: 'saludo' — Bienvenida personalizada por minimarket."""
    minimarket_id = state.get("minimarket_id", "FARRO-001")
    nombre = await _nombre_minimarket(minimarket_id)
    logger.info(f"[NODO saludo] Bienvenida enviada (minimarket={minimarket_id})")
    texto = (
        f"¡Hola! 👋 Bienvenido a *{nombre}*.\n"
        "Soy tu asistente virtual y estoy aquí para ayudarte. Puedo:\n"
        "🛒 Consultar precio y stock de un producto\n"
        "📦 Registrar tu pedido\n"
        "💳 Confirmar tu pago (Yape, Plin o transferencia)\n\n"
        "¿En qué podemos ayudarte hoy? Cuéntame qué producto buscas, "
        "por ejemplo: \"Quiero 2 arroz\"."
    )
    return {"messages": [AIMessage(content=texto)], "fase": "consulta"}


_FRASES_ASESOR = (
    "asesor", "humano", "persona real", "hablar con alguien", "hablar con una persona",
    "atencion al cliente", "operador", "encargado", "supervisor", "vendedor", "quiero hablar con",
)


def pide_asesor(texto: str) -> bool:
    """True si el cliente pide explícitamente hablar con una persona."""
    import unicodedata
    texto = str(texto)
    if "dice:" in texto:
        texto = texto.rsplit("dice:", 1)[1]
    base = unicodedata.normalize("NFD", texto.lower())
    base = "".join(c for c in base if unicodedata.category(c) != "Mn")
    return any(f in base for f in _FRASES_ASESOR)


async def nodo_pedir_asesor(state: EstadoAgente) -> Dict[str, Any]:
    """Nodo LangGraph: 'pedir_asesor' — el cliente solicitó hablar con una persona.

    Registra el caso en casos_escalados y deja la fase en 'escalado': desde ese
    momento el bot calla y responde un asesor humano desde /asesor.
    """
    from app.services.cola_fallidos_service import registrar_caso_escalado
    telefono = state.get("telefono", "DESCONOCIDO")
    try:
        await registrar_caso_escalado(
            telefono=telefono,
            pedido_id=state.get("pedido_id_activo"),
            motivo="Cliente solicitó hablar con un asesor humano",
        )
    except Exception as exc:
        logger.error(f"[NODO pedir_asesor] No se pudo registrar en casos_escalados: {exc}")
    texto = (
        "Claro, te comunico con un asesor 🙋 En unos momentos te responderá por este mismo chat. "
        "Mientras tanto puedes dejarle tu consulta por escrito."
    )
    return {"messages": [AIMessage(content=texto)], "fase": "escalado"}


_FRASES_CATALOGO = (
    "catalogo", "que productos", "que venden", "que tienen", "que hay", "que ofrecen",
    "lista de productos", "productos disponibles", "que vende", "que tiene",
    "lista de precios", "todos los productos", "ver productos", "que stock",
)


def pide_catalogo(texto: str) -> bool:
    """True si el cliente pide ver qué productos hay (sin nombrar uno concreto)."""
    import unicodedata
    texto = str(texto)
    if "dice:" in texto:
        texto = texto.rsplit("dice:", 1)[1]
    base = unicodedata.normalize("NFD", texto.lower())
    base = "".join(c for c in base if unicodedata.category(c) != "Mn")
    return any(f in base for f in _FRASES_CATALOGO)


async def nodo_catalogo(state: EstadoAgente) -> Dict[str, Any]:
    """Nodo LangGraph: 'catalogo' — lista los productos disponibles del minimarket activo."""
    from app.services.inventario_service import listar_catalogo

    minimarket_id = state.get("minimarket_id", "FARRO-001")
    nombre = await _nombre_minimarket(minimarket_id)
    try:
        productos = [p for p in await listar_catalogo(minimarket_id) if p.get("stock", 0) > 0]
    except Exception as exc:
        logger.error(f"[NODO catalogo] Error leyendo catálogo: {exc}")
        productos = []

    if not productos:
        texto = f"Por el momento no tenemos productos disponibles en *{nombre}*. ¡Gracias por escribirnos! 🙏"
    else:
        max_items = 15
        lineas = [f"• {p['nombre']} — S/ {float(p['precio']):.2f}" for p in productos[:max_items]]
        extra = len(productos) - max_items
        texto = (
            f"📋 Productos disponibles en *{nombre}*:\n" + "\n".join(lineas)
            + (f"\n…y {extra} más. Pregúntame por el que busques." if extra > 0 else "")
            + "\n\n¿Qué te gustaría llevar? Ejemplo: \"Quiero 2 arroz\"."
        )
    return {"messages": [AIMessage(content=texto)], "fase": "consulta"}


# ============================================================================
# ============================================================================
# ORQUESTADOR COGNITIVO PRINCIPAL (nodo_agente)
# ============================================================================
# Coordina la ejecución del flujo BPMN delegando al Deep Agent de Inventario
# (consultar_inventario_minimarket) y a las demás tools de negocio.
# Soporta multi-minimarket inyectando minimarket_id en el System Prompt.
# ============================================================================

async def nodo_agente(state: EstadoAgente) -> Dict[str, Any]:
    """Nodo LangGraph: 'agente' — Orquestador Cognitivo Principal.

    Nodo cognitivo central con soporte multi-minimarket. Decide:
      - Invocar al Deep Agent de Inventario (consultar_inventario_minimarket)
      - Invocar cualquier otra tool de negocio
      - Emitir respuesta final al cliente (sin tool_calls → END)
      - Escalar a humano (derivar_a_humano → nodo_derivar_humano)

    Usa llm.bind_tools(AGENT_TOOLS): 8 tools + 1 Deep Agent.
    El System Prompt incluye el minimarket_id activo de la sesión.
    """
    fase = state.get("fase", "consulta")
    minimarket_id = state.get("minimarket_id", "DEFAULT")
    logger.info(
        f"[ORQUESTADOR] Invocando LLM con 8 tools "
        f"(fase='{fase}', minimarket={minimarket_id})"
    )

    llm = obtener_llm()
    llm_con_tools = llm.bind_tools(AGENT_TOOLS)
    mensajes = list(state.get("messages", []))

    # Inyectar System Prompt formateado con el minimarket_id de la sesión
    if not mensajes or not isinstance(mensajes[0], SystemMessage):
        prompt_formateado = SYSTEM_PROMPT_BPMN.format(minimarket_id=minimarket_id, datos_pago=instrucciones_pago())
        contexto_sesion = (
            f"{prompt_formateado}\n\n"
            f"[CONTEXTO DE SESIÓN ACTUAL]\n"
            f"- Teléfono del cliente : {state.get('telefono')}\n"
            f"- Minimarket activo    : {minimarket_id}\n"
            f"- Fase BPMN actual     : {fase}\n"
            f"- Pedido ID activo     : {state.get('pedido_id_activo') or 'Ninguno'}\n"
            f"- Intentos comprobante : {state.get('intentos_comprobante', 0)}/2"
        )
        mensajes = [SystemMessage(content=contexto_sesion)] + mensajes

    try:
        respuesta = await llm_con_tools.ainvoke(mensajes)
        tool_calls_names = [c.get("name") for c in getattr(respuesta, "tool_calls", [])]
        logger.info(f"[ORQUESTADOR] Tools solicitadas: {tool_calls_names}")
        return {"messages": [respuesta]}

    except Exception as exc:
        logger.warning(f"[ORQUESTADOR] Error LLM, activando modo resiliencia: {exc}")
        return await _generar_respuesta_resiliente(state)


# ============================================================================
# SUBAGENTE 3 — GESTOR DE FALLIDOS / SOLICITUD INVÁLIDA (nodo_registrar_fallido)
# ============================================================================
# Rol en la arquitectura multiagente:
#   Subagente especializado en el CASO A de derivación humana (BPMN):
#   cuando el mensaje del cliente NO puede ser interpretado como una solicitud
#   válida de producto. Registra en tabla 'cola_fallidos' para auditoría.
#
# CASO A del BPMN — "Solicitud No Válida":
#   Cliente envía: saludo, spam, pregunta irrelevante, o texto incomprensible.
#   → Registra en cola_fallidos (tabla de auditoría / revisión interna)
#   → Responde al cliente pidiendo que especifique el producto
#   → NO escala a Casos_Escalados (eso es el Caso B)
# ============================================================================

async def nodo_registrar_fallido(state: EstadoAgente) -> Dict[str, Any]:
    """Nodo LangGraph: 'registrar_fallido' — CASO A: Solicitud No Válida.

    Se activa cuando el Validador clasifica la intención como 'invalido'
    (el chatbot no pudo interpretar el mensaje como una solicitud de producto).

    FLUJO BPMN CASO A — dos acciones en BD:
      1. registrar_en_cola_fallidos(tabla: cola_fallidos)
         → Auditoría interna: guarda el mensaje original para revisión.
      2. registrar_caso_escalado(tabla: casos_escalados)
         → También escala a un asesor humano de Back-Office,
           porque el chatbot no pudo atender al cliente.

    DIFERENCIA CON nodo_derivar_humano (CASO B):
    - CASO A: falla en VALIDACIÓN de solicitud (no se entiende qué quiere el cliente).
    - CASO B: falla en VALIDACIÓN de comprobante (el cliente ya tiene pedido activo).
    - Ambos casos terminan escalando a un humano, pero por razones distintas
      y con contexto de BD diferente.
    """
    telefono = state.get("telefono", "DESCONOCIDO")
    mensajes = state.get("messages", [])
    mensaje_original = mensajes[-1].content if mensajes else ""

    logger.warning(
        f"[NODO registrar_fallido — CASO A] Solicitud inválida de {telefono}. "
        f"Registrando en cola_fallidos y escalando a casos_escalados."
    )

    # ── Paso 1: Registrar en cola_fallidos (auditoría interna) ───────────────
    from app.services.cola_fallidos_service import (
        registrar_en_cola_fallidos,
        registrar_caso_escalado,
    )
    try:
        fallido = await registrar_en_cola_fallidos(
            telefono=telefono,
            mensaje_original=str(mensaje_original),
            motivo="CASO A — Solicitud no interpretable: el chatbot no pudo identificar el producto",
            carga_original={"mensaje": str(mensaje_original), "fase": "validacion_entrada"},
        )
        logger.info(
            f"[NODO registrar_fallido — CASO A] "
            f"Registrado en cola_fallidos id={fallido.get('id', '?')} para {telefono}"
        )
    except Exception as exc:
        logger.error(f"[NODO registrar_fallido — CASO A] Error en cola_fallidos: {exc}")

    # ── Paso 2: Escalar a casos_escalados (Back-Office / asesor humano) ──────
    try:
        caso = await registrar_caso_escalado(
            telefono=telefono,
            pedido_id=None,  # No hay pedido activo en este caso
            motivo=(
                "CASO A — El chatbot no logró interpretar la solicitud del cliente. "
                f"Mensaje original: '{str(mensaje_original)[:200]}'"
            ),
        )
        logger.warning(
            f"[NODO registrar_fallido — CASO A] "
            f"Escalado a casos_escalados caso_id={caso.get('caso_id')} para {telefono}"
        )
    except Exception as exc:
        logger.error(f"[NODO registrar_fallido — CASO A] Error en casos_escalados: {exc}")

    # ── Notificación al cliente ───────────────────────────────────────────────
    respuesta_caso_a = AIMessage(
        content=(
            "Hola, lamentablemente no hemos podido entender tu solicitud. 🙏\n"
            "Un asesor de FARRO MENDEZ CORPORATION S.A.C. se pondrá en contacto "
            "contigo a la brevedad para ayudarte.\n"
            "¡Gracias por tu paciencia!"
        )
    )
    return {
        "messages": [respuesta_caso_a],
        "fase": "escalado",   # El caso se escaló, el agente no sigue atendiendo
    }


# ============================================================================
# SUBAGENTE 4 — ESCALAMIENTO HITL A ASESOR HUMANO (nodo_derivar_humano)
# ============================================================================
# Rol en la arquitectura multiagente:
#   Subagente especializado en el CASO B de derivación humana (BPMN):
#   cuando el cliente falla 2 veces consecutivas al validar el comprobante.
#   Registra en 'casos_escalados' y notifica al equipo de Back-Office.
#
# CASO B del BPMN — "2° Fallo de Comprobante → Derivar a Humano":
#   El agente solicitó derivar_a_humano tool (intentos_comprobante >= 2).
#   → Registra en casos_escalados (tabla de seguimiento de Back-Office)
#   → Back-Office recibe alerta y contacta al cliente manualmente
#   → El flujo del agente finaliza (END)
# ============================================================================

async def nodo_derivar_humano(state: EstadoAgente) -> Dict[str, Any]:
    """Nodo LangGraph: 'derivar_humano' — CASO B: 2° Fallo de Comprobante de Pago.

    Se activa cuando el agente llama a 'derivar_a_humano' o intentos_comprobante >= 2.
    El cliente ya tiene un pedido activo pero falla al validar su comprobante dos veces.

    FLUJO BPMN CASO B — una acción en BD:
      1. registrar_caso_escalado(tabla: casos_escalados)
         → Back-Office recibe el caso_id con el pedido_id asociado
         → Un asesor contacta al cliente para ayudarle a completar el pago.

    DIFERENCIA CON nodo_registrar_fallido (CASO A):
    - CASO A: falla en VALIDACIÓN de solicitud (el chatbot no entendió el mensaje).
              → Registra en cola_fallidos + casos_escalados (doble registro)
    - CASO B: falla en VALIDACIÓN de comprobante (el cliente tiene pedido pero mal voucher).
              → Solo registra en casos_escalados (ya hay pedido_id trazable)
    - Ambos casos terminan con un asesor humano, pero con contexto diferente en BD.
    """
    telefono = state.get("telefono", "DESCONOCIDO")
    pedido_id = state.get("pedido_id_activo")
    intentos = state.get("intentos_comprobante", 2)

    logger.warning(
        f"[SUBAGENTE 4 — Escalamiento HITL] Derivando caso de {telefono} a asesor humano "
        f"(pedido={pedido_id}, intentos_comprobante={intentos})"
    )

    motivo = (
        f"Escalamiento automático HITL: el cliente falló {intentos} veces consecutivas "
        f"al validar el comprobante de pago para el pedido {pedido_id or 'sin pedido activo'}."
    )

    try:
        from app.services.cola_fallidos_service import registrar_caso_escalado
        caso = await registrar_caso_escalado(
            telefono=telefono,
            pedido_id=pedido_id,
            motivo=motivo,
        )
        logger.info(
            f"[SUBAGENTE 4 — Escalamiento HITL] Caso registrado en casos_escalados: "
            f"caso_id={caso.get('caso_id')}"
        )
    except Exception as exc:
        logger.error(f"[SUBAGENTE 4 — Escalamiento HITL] Error al registrar caso escalado: {exc}")

    mensaje_hitl = AIMessage(
        content=(
            "Tu solicitud ha sido transferida con prioridad a nuestro equipo de atención humana. 🙏\n"
            "Un asesor especializado de FARRO MENDEZ CORPORATION S.A.C. se comunicará contigo "
            "a la brevedad para ayudarte a completar tu compra.\n"
            "¡Agradecemos tu paciencia!"
        )
    )
    return {
        "messages": [mensaje_hitl],
        "fase": "escalado",
        "intentos_comprobante": intentos,
    }


# ============================================================================
# ROUTER CONDICIONAL — DECISIÓN DE SIGUIENTE NODO
# ============================================================================

def router_post_validacion(
    state: EstadoAgente,
) -> Literal["registrar_fallido", "agente", "saludo", "catalogo", "pedir_asesor"]:
    """S: valida_entrada → registrar_fallido | agente.

    Si la fase es 'fallido' (mensaje inválido detectado por LCEL): → Subagente 3
    En cualquier otro caso:                                         → Subagente 2
    """
    fase = state.get("fase", "consulta")
    if fase == "saludo":
        logger.info("[ROUTER] Saludo detectado → nodo_saludo")
        return "saludo"
    if fase == "catalogo":
        logger.info("[ROUTER] Pedido de catálogo → nodo_catalogo")
        return "catalogo"
    if fase == "pedir_asesor":
        logger.info("[ROUTER] Cliente pide asesor → nodo_pedir_asesor")
        return "pedir_asesor"
    if fase == "fallido":
        logger.info("[ROUTER] Intención inválida detectada → nodo_registrar_fallido (CASO A)")
        return "registrar_fallido"
    logger.info(f"[ROUTER] Fase '{fase}' detectada → nodo_agente")
    return "agente"


def router_post_agente(
    state: EstadoAgente,
) -> Literal["herramientas", "derivar_humano", "__end__"]:
    """Arista condicional: agente → herramientas | derivar_humano | END.

    Lógica de decisión:
      - Sin tool_calls en el último mensaje → END (respuesta final emitida)
      - Tool call es 'derivar_a_humano' o intentos_comprobante >= 2 → derivar_humano (CASO B)
      - Cualquier otra tool_call → herramientas (ToolNode ejecuta la tool)
    """
    mensajes = state.get("messages", [])
    if not mensajes:
        return END

    ultimo_mensaje = mensajes[-1]
    tool_calls = getattr(ultimo_mensaje, "tool_calls", None)

    if not tool_calls:
        logger.info("[ROUTER] Sin tool_calls → END (respuesta final)")
        return END

    intentos = state.get("intentos_comprobante", 0)
    for call in tool_calls:
        nombre = call.get("name", "")
        if nombre == "derivar_a_humano" or intentos >= 2:
            logger.info(
                f"[ROUTER] Escalamiento HITL detectado "
                f"(tool='{nombre}', intentos={intentos}) → derivar_humano (CASO B)"
            )
            return "derivar_humano"

    tools_names = [c.get("name") for c in tool_calls]
    logger.info(f"[ROUTER] Tools solicitadas: {tools_names} → herramientas")
    return "herramientas"


# ============================================================================
# CONSTRUCCIÓN Y COMPILACIÓN DEL STATEGRAPH (LangGraph)
# ============================================================================

# Checkpointer en memoria para persistencia por thread_id (número de teléfono)
checkpointer = MemorySaver()

# Instanciación del StateGraph con EstadoAgente tipado
builder = StateGraph(EstadoAgente)

# ── Registro de los 6 Nodos Nombrados ────────────────────────────────────────
builder.add_node("validar_entrada",    nodo_validar_entrada)   # Subagente 1
builder.add_node("agente",             nodo_agente)             # Subagente 2
builder.add_node("registrar_fallido",  nodo_registrar_fallido)  # Subagente 3 — CASO A
builder.add_node("derivar_humano",     nodo_derivar_humano)     # Subagente 4 — CASO B
builder.add_node("saludo",             nodo_saludo)             # Bienvenida (sin LLM)
builder.add_node("catalogo",           nodo_catalogo)           # Lista productos del minimarket
builder.add_node("pedir_asesor",       nodo_pedir_asesor)       # Cliente pide hablar con una persona
builder.add_node("herramientas",       ToolNode(AGENT_TOOLS))   # Nodo ejecutor de tools

# ── Aristas Directas ─────────────────────────────────────────────────────────
builder.add_edge(START,              "validar_entrada")
builder.add_edge("herramientas",     "agente")
builder.add_edge("registrar_fallido", END)   # CASO A → termina el flujo
builder.add_edge("derivar_humano",   END)    # CASO B → termina el flujo
builder.add_edge("saludo",           END)    # Bienvenida → espera el siguiente mensaje
builder.add_edge("catalogo",         END)    # Catálogo → espera el siguiente mensaje
builder.add_edge("pedir_asesor",     END)    # Escalado a humano a pedido del cliente

# ── Aristas Condicionales ─────────────────────────────────────────────────────
# Desde validar_entrada: decide si es una solicitud válida o inválida
builder.add_conditional_edges(
    "validar_entrada",
    router_post_validacion,
    {
        "registrar_fallido": "registrar_fallido",   # CASO A: solicitud inválida
        "agente":            "agente",               # Solicitud válida → orquestador
        "saludo":            "saludo",               # Saludo → bienvenida del minimarket
        "catalogo":          "catalogo",             # "¿qué productos tienen?" → lista
        "pedir_asesor":      "pedir_asesor",         # "quiero hablar con un asesor"
    },
)

# Desde agente: decide si ejecutar tool, escalar a humano, o finalizar
builder.add_conditional_edges(
    "agente",
    router_post_agente,
    {
        "herramientas":   "herramientas",    # Ejecutar tool solicitada
        "derivar_humano": "derivar_humano",  # CASO B: 2° fallo de comprobante
        END:              END,               # Respuesta final emitida
    },
)

# Compilación con Human-in-the-Loop (HITL):
# interrupt_before=["herramientas"] pausa el grafo antes de ejecutar cualquier tool,
# permitiendo revisión humana del plan de acción del agente en /api/hitl/resumir.
grafo_agente = builder.compile(
    checkpointer=checkpointer,
    interrupt_before=["herramientas"],
)


# ============================================================================
# MODO DE RESILIENCIA (Fallback agéntico sin LLM)
# ============================================================================

async def _generar_respuesta_resiliente(state: EstadoAgente) -> Dict[str, Any]:
    """Genera respuesta usando heurística local cuando el LLM no responde.

    Garantiza disponibilidad del servicio ante fallas temporales de la API.
    """
    mensajes = state.get("messages", [])
    ultimo_texto = mensajes[-1].content if mensajes else ""
    telefono = state.get("telefono", "")
    fase = state.get("fase", "consulta")

    from app.tools.consultar_stock import consultar_stock_y_precio
    from app.tools.registrar_pedido import registrar_pedido
    from app.tools.validar_comprobante import validar_comprobante_pago
    from app.tools.registrar_venta import registrar_venta

    t_low = str(ultimo_texto).lower()

    if fase == "pago" or any(w in t_low for w in ["ope", "voucher", "pago", "plin", "yape"]):
        pedido_id = state.get("pedido_id_activo") or "PED-ACTIVO"
        val_res_str = validar_comprobante_pago.invoke({"comprobante": ultimo_texto})
        val_res = json.loads(val_res_str)
        if val_res.get("valido"):
            venta_str = registrar_venta.invoke({
                "pedido_id": pedido_id,
                "cliente": telefono,
                "monto": 300.0,
                "operacion": ultimo_texto,
            })
            resp = AIMessage(content="¡Pago verificado! Tu venta ha sido registrada. ¡Muchas gracias por comprar en FARRO MENDEZ!")
            return {"messages": [resp], "fase": "finalizado"}
        else:
            intentos = state.get("intentos_comprobante", 0) + 1
            if intentos >= 2:
                resp = AIMessage(content="Comprobante no válido por segunda vez. Derivando a un asesor humano.")
                return {"messages": [resp], "fase": "escalado", "intentos_comprobante": intentos}
            resp = AIMessage(content="El comprobante no es válido (mínimo 6 caracteres). Por favor envíe un nuevo comprobante.")
            return {"messages": [resp], "fase": "pago", "intentos_comprobante": intentos}

    elif fase == "confirmacion" or any(w in t_low for w in ["si", "sí", "quiero", "comprar", "confirmo"]):
        reg_str = registrar_pedido.invoke({
            "cliente": telefono, "product_id": "P001",
            "producto_nombre": "Balanza Analítica", "cantidad": 1, "precio_unitario": 150.0,
        })
        reg = json.loads(reg_str)
        pedido_id = reg.get("pedido_id", "PED-001")
        resp = AIMessage(content=f"Pedido registrado (#{pedido_id}) — S/ 150.00. Métodos de pago: Yape, Plin, BCP. Envía tu comprobante.")
        return {"messages": [resp], "fase": "pago", "pedido_id_activo": pedido_id}

    else:
        stock_str = consultar_stock_y_precio.invoke({"producto": ultimo_texto or "balanza"})
        stock = json.loads(stock_str)
        productos = stock.get("productos", [])
        if productos:
            p = productos[0]
            resp = AIMessage(
                content=f"Disponemos de {p.get('nombre')} a S/ {p.get('precio', 0):.2f} "
                        f"(Stock: {p.get('stock')}). ¿Deseas comprar? Responde SI o NO."
            )
            return {"messages": [resp], "fase": "confirmacion"}
        resp = AIMessage(content="No contamos con stock para ese producto. ¡Gracias por contactarnos!")
        return {"messages": [resp], "fase": "finalizado"}


# ============================================================================
# UTILIDAD: EXTRACCIÓN DE TEXTO DEL CONTENIDO DE UN MENSAJE
# ============================================================================

def texto_de_contenido(content: Any) -> str:
    """Devuelve solo el texto plano de un `message.content` de LangChain.

    Gemini 2.5 puede devolver `content` como lista de bloques, p. ej.
    [{'type': 'text', 'text': '...', 'extras': {'signature': '...'}}].
    Aplicar str() a esa lista enviaría basura al cliente; aquí se extraen
    únicamente los bloques de texto.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        partes: List[str] = []
        for bloque in content:
            if isinstance(bloque, str):
                partes.append(bloque)
            elif isinstance(bloque, dict) and bloque.get("type", "text") == "text":
                partes.append(str(bloque.get("text", "")))
        return "".join(partes).strip()
    return str(content)


# ============================================================================
# FUNCIÓN PRINCIPAL DE ENTRADA AL FLUJO AGÉNTICO
# ============================================================================

async def _monto_pedido_activo(telefono: str) -> float:
    """Total del pedido activo del cliente (0.0 si no hay pedido o falla la consulta)."""
    try:
        estado = grafo_agente.get_state({"configurable": {"thread_id": telefono}})
        pedido_id = (estado.values or {}).get("pedido_id_activo") if estado else None
        if not pedido_id:
            return 0.0
        from app.database import supabase_client

        def _q():
            r = supabase_client.table("pedidos").select("total").eq("pedido_id", pedido_id).limit(1).execute()
            return float(r.data[0]["total"]) if r.data else 0.0

        return await asyncio.to_thread(_q)
    except Exception as exc:
        logger.warning(f"[FLUJO] No se pudo obtener el monto del pedido activo: {exc}")
        return 0.0


async def procesar_flujo_agentico(
    msg: MensajeWhatsAppNormalizado,
    auto_resume_hitl: bool = True,
    minimarket_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Ejecuta el flujo agéntico multi-minimarket con LangGraph + LCEL + Gemini 2.5 Flash.

    Args:
        msg:              Mensaje normalizado del webhook de WhatsApp (Twilio).
        auto_resume_hitl: Si True, reanuda automáticamente tras el interrupt_before.
                          Si False, pausa para revisión humana vía /api/hitl/resumir.
        minimarket_id:    ID del minimarket activo (ej: "FARRO-001", "MINIMARKET-002").
                          Permite a la plataforma atender múltiples minimarkets.

    Returns:
        Dict con respuesta generada, estado HITL, minimarket y metadatos del thread_id.
    """
    telefono = msg.telefono
    texto    = msg.texto.strip()
    tipo     = msg.tipo
    minimarket_id = minimarket_id or settings.DEFAULT_MINIMARKET_ID

    # WhatsApp real (Twilio): descargar la imagen adjunta para analizarla con visión
    if tipo == "image" and not msg.imagen_b64 and msg.media_id and msg.proveedor == "twilio":
        try:
            import base64
            from app.services.whatsapp_service import descargar_media
            msg.imagen_b64 = "data:image/jpeg;base64," + base64.b64encode(await descargar_media(msg.media_id)).decode()
        except Exception as exc:
            logger.warning(f"[FLUJO] No se pudo descargar la imagen de WhatsApp: {exc}")

    # Traspaso a humano: si hay un asesor atendiendo, el bot NO responde;
    # el mensaje del cliente se entrega al asesor.
    from app.services import handoff
    if handoff.caso_abierto(telefono):
        handoff.agregar(telefono, "cliente", texto or "(imagen adjunta)", msg.imagen_b64)
        logger.info(f"[HANDOFF] Mensaje de {telefono} entregado al asesor (bot en silencio)")
        return {
            "modo": "agentic", "telefono": telefono, "thread_id": telefono,
            "respuesta": "", "fase": "escalado", "status": "humano_activo",
        }

    # Captura de comprobante adjunta: se analiza con Gemini Vision y el agente
    # recibe los datos ya extraídos y verificados (no la imagen).
    if msg.imagen_b64:
        from app.services.comprobante_vision import analizar_comprobante, resumen_para_agente
        analisis = await analizar_comprobante(msg.imagen_b64)
        monto_esperado = await _monto_pedido_activo(telefono)
        user_input = (
            f"El cliente {telefono} dice: "
            f"{resumen_para_agente(analisis, monto_esperado)} "
            f"Mensaje del cliente: {texto or '(sin texto)'}"
        )
    # Contextualizar adjuntos multimedia (imagen de comprobante, PDF, etc.)
    elif tipo in ("image", "document"):
        user_input = (
            f"El cliente {telefono} envió un archivo adjunto ({tipo}, id: {msg.media_id or 'adjunto'}). "
            f"Comprobante indicado: {texto or 'comprobante_adjunto'}"
        )
    else:
        user_input = f"El cliente {telefono} dice: {texto}"

    logger.info(
        f"[AGENTIC FLOW] Invocando StateGraph "
        f"(thread_id={telefono}, minimarket={minimarket_id})"
    )
    config = {"configurable": {"thread_id": telefono}}

    # Determinar si existe sesión previa en el checkpointer
    estado_previo = grafo_agente.get_state(config)
    if estado_previo and estado_previo.values:
        input_data = {
            "messages": [HumanMessage(content=user_input)],
            "telefono": telefono,
            "minimarket_id": minimarket_id,
        }
    else:
        input_data = {
            "messages": [HumanMessage(content=user_input)],
            "telefono": telefono,
            "minimarket_id": minimarket_id,  # ← NUEVO: soporte multi-minimarket
            "intentos_comprobante": 0,
            "pedido_id_activo": None,
            "fase": "consulta",
        }

    try:
        resultado = await grafo_agente.ainvoke(input_data, config=config)

        # Verificar punto de interrupción HITL (interrupt_before=["herramientas"])
        estado_despues = grafo_agente.get_state(config)
        esta_interrumpido = bool(
            estado_despues and estado_despues.next
            and "herramientas" in estado_despues.next
        )

        if esta_interrumpido and auto_resume_hitl:
            logger.info(f"[HITL AUTO-RESUME] Reanudando ejecución en 'herramientas' para {telefono}")
            pasos = 0
            while pasos < 5:
                est = grafo_agente.get_state(config)
                if est and est.next and "herramientas" in est.next:
                    resultado = await grafo_agente.ainvoke(None, config=config)
                    pasos += 1
                else:
                    break

        elif esta_interrumpido and not auto_resume_hitl:
            logger.info(f"[HITL PAUSED] Ejecución pausada deliberadamente para supervisión humana.")
            return {
                "modo": "agentic",
                "telefono": telefono,
                "thread_id": telefono,
                "hitl_pausado": True,
                "proximo_paso": list(estado_despues.next),
                "mensaje": "Interrupción HITL activa. Reanude vía POST /api/hitl/resumir",
                "status": "paused_hitl",
            }

        # Extraer el texto de la última respuesta del asistente
        mensajes_salida = resultado.get("messages", [])
        respuesta_texto = ""
        for m in reversed(mensajes_salida):
            if isinstance(m, AIMessage):
                texto_m = texto_de_contenido(m.content)
                if texto_m:
                    respuesta_texto = texto_m
                    break
        if not respuesta_texto and mensajes_salida:
            respuesta_texto = texto_de_contenido(mensajes_salida[-1].content)

        # Si el bot escaló el caso, abrir el traspaso: desde ahora responde un asesor
        if resultado.get("fase") == "escalado":
            contexto = []
            for m in resultado.get("messages", []):
                t = texto_de_contenido(m.content) if m.content else ""
                if isinstance(m, HumanMessage) and t:
                    contexto.append({"rol": "cliente", "texto": t.split("dice:", 1)[-1].strip()})
                elif isinstance(m, AIMessage) and t:
                    contexto.append({"rol": "bot", "texto": t})
            handoff.abrir_caso(telefono, minimarket_id, msg.phone_number_id, contexto, "Escalado por el asistente")

        # Enviar respuesta por WhatsApp (Twilio)
        await enviar_mensaje(
            telefono=telefono,
            texto=respuesta_texto,
            phone_number_id=msg.phone_number_id,
        )

        return {
            "modo": "agentic",
            "telefono": telefono,
            "thread_id": telefono,
            "respuesta": respuesta_texto,
            "hitl_pausado": False,
            "fase": resultado.get("fase"),
            "status": "success",
        }

    except Exception as exc:
        logger.error(f"[AGENTIC FLOW] Error en StateGraph: {exc}")
        estado_fallback = {
            "messages": [HumanMessage(content=user_input)],
            "telefono": telefono,
            "intentos_comprobante": 0,
            "pedido_id_activo": None,
            "fase": "consulta",
        }
        res_resiliente = await _generar_respuesta_resiliente(estado_fallback)
        msg_salida = texto_de_contenido(res_resiliente["messages"][-1].content)
        await enviar_mensaje(
            telefono=telefono,
            texto=msg_salida,
            phone_number_id=msg.phone_number_id,
        )
        return {
            "modo": "agentic",
            "telefono": telefono,
            "thread_id": telefono,
            "respuesta": msg_salida,
            "status": "completed_with_heuristic_resilience",
            "error_origen": str(exc),
        }
