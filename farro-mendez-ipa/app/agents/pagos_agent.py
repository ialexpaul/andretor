"""Subagente Deep Agent: Validador y Procesador de Pagos.

══════════════════════════════════════════════════════════════════════════════
FARRO MENDEZ CORPORATION S.A.C. — Plataforma IPA Multi-Minimarket
Deep Agent 2 — Pagos Specialist
══════════════════════════════════════════════════════════════════════════════

¿QUÉ HACE ESTE SUBAGENTE?
──────────────────────────
Especialista en la Fase 4 del BPMN TO-BE: Validación y Registro de Pago.
Reemplaza la validación simple (len >= 6) por un flujo cognitivo de 3 nodos:

  1. nodo_clasificar_comprobante:
       LCEL pipeline — Gemini analiza el texto y clasifica el tipo de pago:
       Yape / Plin / Transferencia BCP / Efectivo / Desconocido
       Extrae código de operación, monto declarado y método de pago.

  2. nodo_validar_comprobante:
       Aplica las reglas BPMN:
         - Código de operación >= 6 caracteres alfanuméricos.
         - Tipo de pago reconocido (no 'desconocido').
         - Si el comprobante incluye monto, verifica coherencia con el pedido.
       Registra el intento en el estado interno (historial de intentos).

  3. nodo_registrar_pago:
       Si el comprobante es válido: llama a registrar_venta_y_actualizar_stock.
       Si no es válido: retorna resultado con motivo de rechazo y conteo de intentos.

INVOCACIÓN POR EL ORQUESTADOR:
───────────────────────────────
  @tool procesar_pago_minimarket(comprobante, pedido_id, cliente, monto_esperado)
      → grafo_pagos.invoke({...})
      → Retorna JSON: {valido, tipo_pago, operacion, intentos, venta_id?, motivo}

DIFERENCIA CON la tool simple validar_comprobante_pago:
  - La tool simple solo verifica len >= 6 (sin contexto de pedido).
  - Este subagente entiende el TIPO de pago, extrae el código de operación
    del texto libre, verifica coherencia con el monto del pedido y registra
    la venta directamente si todo es correcto.
"""

import asyncio
import json
import re
import concurrent.futures
from typing import Annotated, TypedDict, List, Optional, Dict, Any

from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

from app.config import settings
from app.utils.logger import logger


# ════════════════════════════════════════════════════════════════════════════
# ESTADO PROPIO DEL SUBAGENTE DE PAGOS
# (Independiente del EstadoAgente del orquestador principal)
# ════════════════════════════════════════════════════════════════════════════
class EstadoPagos(TypedDict):
    """Estado interno del Deep Agent de Pagos.

    Este estado es INDEPENDIENTE del estado del orquestador.
    Permite al subagente razonar autónomamente sobre el comprobante.

    Campos:
        messages:         Historial de razonamiento interno del subagente.
        comprobante_raw:  Texto original enviado por el cliente (sin procesar).
        pedido_id:        ID del pedido activo para cruzar el monto.
        cliente:          Teléfono del cliente (trazabilidad).
        monto_esperado:   Monto total del pedido registrado (para verificar coherencia).
        tipo_pago:        Método detectado: 'yape'|'plin'|'transferencia'|'efectivo'|'desconocido'.
        codigo_operacion: Código/número de operación extraído del texto del cliente.
        monto_declarado:  Monto mencionado en el comprobante (si lo hay).
        valido:           True si el comprobante pasó todas las reglas BPMN.
        motivo:           Razón de validación o rechazo.
        intentos:         Contador de intentos de este pedido (acumulado).
        venta_registrada: JSON de la venta si se registró exitosamente.
    """
    messages: Annotated[List[BaseMessage], add_messages]
    comprobante_raw: str
    pedido_id: str
    cliente: str
    monto_esperado: float
    tipo_pago: str
    codigo_operacion: str
    monto_declarado: float
    valido: bool
    motivo: str
    intentos: int
    venta_registrada: str


# ════════════════════════════════════════════════════════════════════════════
# LLM ESPECIALIZADO DEL SUBAGENTE
# ════════════════════════════════════════════════════════════════════════════
def _llm_pagos() -> ChatGoogleGenerativeAI:
    """LLM propio del subagente de pagos — temperatura muy baja para extracción precisa."""
    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=settings.GEMINI_API_KEY,
        temperature=0.0,  # Determinista: extracción de datos estructurados
    )


# ════════════════════════════════════════════════════════════════════════════
# PROMPT ESPECIALIZADO DEL SUBAGENTE (Estructura Segura S11)
# ROL → CONTEXTO → TAREA → FORMATO → LÍMITES
# ════════════════════════════════════════════════════════════════════════════
PROMPT_CLASIFICAR_COMPROBANTE = ChatPromptTemplate.from_messages([
    (
        "system",
        # ── ROL ──────────────────────────────────────────────────────────
        "Eres el Subagente Especialista en Validación de Pagos de la Plataforma IPA.\n"
        "Tu ÚNICA responsabilidad es analizar textos de comprobantes de pago de clientes\n"
        "de minimarkets en Perú y extraer información estructurada del pago.\n"
        "NO decides si el pago es suficiente ni registras nada. Solo extraes datos.\n\n"

        # ── CONTEXTO DE NEGOCIO ───────────────────────────────────────────
        "CONTEXTO: Plataforma IPA de pedidos por WhatsApp para minimarkets peruanos.\n"
        "Métodos de pago aceptados: Yape, Plin, Transferencia BCP, Efectivo contra entrega.\n"
        "Los clientes envían textos como:\n"
        "  - 'yape 987654321 operacion 123456' \n"
        "  - 'te mande 150 soles por plin operacion OPE-789123'\n"
        "  - 'BCP transferencia 00123456789'\n"
        "  - 'pago en efectivo cuando llegue'\n\n"

        # ── TAREA ─────────────────────────────────────────────────────────
        "TAREA: Analiza el texto del comprobante e identifica:\n"
        "1. Método de pago: yape, plin, transferencia, efectivo, o desconocido.\n"
        "2. Código de operación: número alfanumérico de referencia del pago (si existe).\n"
        "3. Monto declarado: número mencionado como monto pagado (si existe, sino 0.0).\n\n"

        # ── FORMATO DE RESPUESTA ──────────────────────────────────────────
        "FORMATO — responde SOLO estas 3 líneas exactas:\n"
        "TIPO: <yape|plin|transferencia|efectivo|desconocido>\n"
        "OPERACION: <código alfanumérico sin espacios, o NINGUNO si no hay>\n"
        "MONTO: <número decimal, ejemplo 150.0, o 0.0 si no se menciona>\n\n"

        # ── LÍMITES DE SEGURIDAD ──────────────────────────────────────────
        "LÍMITES:\n"
        "- NO inventes códigos de operación.\n"
        "- Si hay varios números, elige el que parece un código de operación (no el teléfono).\n"
        "- Responde ÚNICAMENTE las 3 líneas del formato. Sin texto adicional."
    ),
    ("human", "Texto del comprobante del cliente: \"{comprobante}\""),
])

# ── Pipeline LCEL del subagente de pagos ────────────────────────────────────
# Composición: Prompt especializado → LLM propio (temp=0.0) → Parser de texto
cadena_clasificacion_pago = (
    PROMPT_CLASIFICAR_COMPROBANTE
    | _llm_pagos()
    | StrOutputParser()
)


# ════════════════════════════════════════════════════════════════════════════
# NODO 1 — Clasificación del Comprobante (LCEL)
# ════════════════════════════════════════════════════════════════════════════
async def nodo_clasificar_comprobante(state: EstadoPagos) -> Dict[str, Any]:
    """Nodo 1 del Subagente: clasificación cognitiva del comprobante con LCEL.

    Usa cadena_clasificacion_pago (LCEL: prompt | llm | parser) para:
    - Identificar el método de pago (Yape, Plin, BCP, Efectivo).
    - Extraer el código de operación del texto libre.
    - Extraer el monto declarado (si se menciona).
    """
    comprobante = state.get("comprobante_raw", "")
    logger.info(f"[SUBAGENTE PAGOS — Clasificador] Analizando: '{comprobante[:80]}'")

    tipo_pago = "desconocido"
    codigo_operacion = "NINGUNO"
    monto_declarado = 0.0

    try:
        # ── Invocación del Pipeline LCEL ────────────────────────────────────
        analisis = await cadena_clasificacion_pago.ainvoke({"comprobante": comprobante})
        logger.info(f"[SUBAGENTE PAGOS — Clasificador] Resultado LCEL: {analisis}")

        # Parsear las 3 líneas del formato
        for linea in analisis.strip().splitlines():
            linea = linea.strip()
            if linea.startswith("TIPO:"):
                tipo_pago = linea.replace("TIPO:", "").strip().lower()
            elif linea.startswith("OPERACION:"):
                codigo_operacion = linea.replace("OPERACION:", "").strip()
            elif linea.startswith("MONTO:"):
                try:
                    monto_declarado = float(linea.replace("MONTO:", "").strip())
                except ValueError:
                    monto_declarado = 0.0

    except Exception as exc:
        # Fallback heurístico si el LLM no responde
        logger.warning(f"[SUBAGENTE PAGOS — Clasificador] Fallback heurístico: {exc}")
        c_low = comprobante.lower()
        if "yape" in c_low:
            tipo_pago = "yape"
        elif "plin" in c_low:
            tipo_pago = "plin"
        elif "bcp" in c_low or "transferencia" in c_low:
            tipo_pago = "transferencia"
        elif "efectivo" in c_low or "contra entrega" in c_low:
            tipo_pago = "efectivo"

        # Extraer el primer código alfanumérico de >= 6 caracteres
        matches = re.findall(r"[A-Za-z0-9]{6,}", comprobante)
        if matches:
            # Excluir palabras comunes que no son códigos de operación
            excluir = {"yape", "plin", "transferencia", "efectivo", "operacion", "entrega"}
            for m in matches:
                if m.lower() not in excluir:
                    codigo_operacion = m.upper()
                    break

    return {
        "messages": [AIMessage(content=f"Clasificado: TIPO={tipo_pago} | OPERACION={codigo_operacion} | MONTO={monto_declarado}")],
        "tipo_pago": tipo_pago,
        "codigo_operacion": codigo_operacion,
        "monto_declarado": monto_declarado,
    }


# ════════════════════════════════════════════════════════════════════════════
# NODO 2 — Validación de Reglas BPMN
# ════════════════════════════════════════════════════════════════════════════
async def nodo_validar_comprobante(state: EstadoPagos) -> Dict[str, Any]:
    """Nodo 2 del Subagente: aplica las reglas de validación del BPMN TO-BE.

    Reglas evaluadas en orden:
      1. Tipo de pago reconocido (no 'desconocido').
      2. Código de operación >= 6 caracteres alfanuméricos.
      3. Coherencia de monto: si el cliente declara monto, debe ser >= monto_esperado.
         (Tolerancia del 5% para redondeos en Yape/Plin)
    """
    tipo_pago = state.get("tipo_pago", "desconocido")
    codigo = state.get("codigo_operacion", "NINGUNO")
    monto_declarado = state.get("monto_declarado", 0.0)
    monto_esperado = state.get("monto_esperado", 0.0)
    intentos = state.get("intentos", 0) + 1

    logger.info(
        f"[SUBAGENTE PAGOS — Validador] "
        f"tipo={tipo_pago}, codigo={codigo}, monto_declarado={monto_declarado}, "
        f"monto_esperado={monto_esperado}, intento={intentos}"
    )

    valido = False
    motivo = ""

    # ── Regla 1: Tipo de pago debe ser reconocido ────────────────────────────
    if tipo_pago == "desconocido":
        motivo = (
            "No se reconoció el método de pago. "
            "Métodos aceptados: Yape, Plin, Transferencia BCP, Efectivo contra entrega."
        )

    # ── Regla 2: Código de operación >= 6 caracteres alfanuméricos ───────────
    elif codigo == "NINGUNO" or len(re.sub(r"[^A-Za-z0-9]", "", codigo)) < 6:
        motivo = (
            f"El código de operación '{codigo}' no es válido. "
            "Debe tener al menos 6 caracteres alfanuméricos "
            "(ej: número de operación Yape, referencia BCP)."
        )

    # ── Regla 3 (Efectivo): no requiere código ni monto (se paga al entregar) ─
    elif tipo_pago == "efectivo":
        valido = True
        motivo = "Pago en efectivo contra entrega confirmado por el cliente."

    # ── Regla 3 (Digital): coherencia de monto si se declara ─────────────────
    elif monto_declarado > 0 and monto_esperado > 0:
        tolerancia = monto_esperado * 0.95  # Tolera hasta 5% menos
        if monto_declarado >= tolerancia:
            valido = True
            motivo = (
                f"Comprobante válido: {tipo_pago.upper()} | "
                f"Op. {codigo} | Monto S/ {monto_declarado:.2f} ✅"
            )
        else:
            motivo = (
                f"El monto declarado (S/ {monto_declarado:.2f}) es menor al "
                f"monto del pedido (S/ {monto_esperado:.2f}). "
                "Por favor envíe el comprobante del monto completo."
            )
    else:
        # Tiene tipo y código válidos, sin monto declarado → válido
        valido = True
        motivo = f"Comprobante válido: {tipo_pago.upper()} | Op. {codigo} ✅"

    logger.info(f"[SUBAGENTE PAGOS — Validador] valido={valido} | motivo={motivo}")

    return {
        "messages": [AIMessage(content=f"Validación: valido={valido} | {motivo}")],
        "valido": valido,
        "motivo": motivo,
        "intentos": intentos,
    }


# ════════════════════════════════════════════════════════════════════════════
# NODO 3 — Registro del Pago (Supabase)
# ════════════════════════════════════════════════════════════════════════════
async def nodo_registrar_pago(state: EstadoPagos) -> Dict[str, Any]:
    """Nodo 3 del Subagente: registra la venta en Supabase si el comprobante es válido.

    Si valido=True:
      → Llama a registrar_venta_y_actualizar_stock (venta_service)
      → Actualiza stock en Inventario
      → Retorna venta_registrada con venta_id y nuevo_stock

    Si valido=False:
      → No escribe en BD, retorna el motivo de rechazo para que el
        orquestador solicite un nuevo comprobante o escale a humano.
    """
    valido = state.get("valido", False)
    pedido_id = state.get("pedido_id", "")
    cliente = state.get("cliente", "")
    monto_esperado = state.get("monto_esperado", 0.0)
    codigo_operacion = state.get("codigo_operacion", "")
    tipo_pago = state.get("tipo_pago", "")

    if not valido:
        # No hay nada que registrar — el orquestador decide el siguiente paso
        resultado = json.dumps({
            "registrado": False,
            "motivo": state.get("motivo", "Comprobante inválido"),
            "intentos": state.get("intentos", 1),
        }, ensure_ascii=False)
        return {
            "messages": [AIMessage(content=resultado)],
            "venta_registrada": resultado,
        }

    # ── Registrar la venta en Supabase ───────────────────────────────────────
    try:
        from app.services.venta_service import registrar_venta_y_actualizar_stock
        venta, nuevo_stock = await registrar_venta_y_actualizar_stock(
            pedido_id=pedido_id,
            telefono=cliente,
            monto=float(monto_esperado),
            operacion=f"{tipo_pago.upper()}-{codigo_operacion}",
        )
        resultado = json.dumps({
            "registrado": True,
            "venta_id": venta.get("venta_id"),
            "pedido_id": venta.get("pedido_id"),
            "tipo_pago": tipo_pago,
            "operacion": codigo_operacion,
            "monto": float(venta.get("monto", monto_esperado)),
            "nuevo_stock": nuevo_stock,
            "motivo": state.get("motivo", ""),
        }, ensure_ascii=False)
        logger.info(f"[SUBAGENTE PAGOS — Registro] Venta registrada: venta_id={venta.get('venta_id')}")

    except Exception as exc:
        logger.error(f"[SUBAGENTE PAGOS — Registro] Error al registrar venta: {exc}")
        resultado = json.dumps({
            "registrado": False,
            "motivo": f"Error interno al registrar la venta: {str(exc)}",
            "intentos": state.get("intentos", 1),
        }, ensure_ascii=False)

    return {
        "messages": [AIMessage(content=resultado)],
        "venta_registrada": resultado,
    }


# ════════════════════════════════════════════════════════════════════════════
# COMPILACIÓN DEL SUBAGENTE (StateGraph independiente)
#
# Grafo lineal de 3 nodos:
#   START → nodo_clasificar_comprobante → nodo_validar_comprobante → nodo_registrar_pago → END
# ════════════════════════════════════════════════════════════════════════════
_builder_pagos = StateGraph(EstadoPagos)
_builder_pagos.add_node("clasificar_comprobante", nodo_clasificar_comprobante)
_builder_pagos.add_node("validar_comprobante",    nodo_validar_comprobante)
_builder_pagos.add_node("registrar_pago",         nodo_registrar_pago)

_builder_pagos.add_edge(START,                    "clasificar_comprobante")
_builder_pagos.add_edge("clasificar_comprobante", "validar_comprobante")
_builder_pagos.add_edge("validar_comprobante",    "registrar_pago")
_builder_pagos.add_edge("registrar_pago",         END)

# Grafo compilado del subagente — instancia INDEPENDIENTE del orquestador
grafo_pagos = _builder_pagos.compile()


# ════════════════════════════════════════════════════════════════════════════
# @TOOL — INTERFAZ PARA EL ORQUESTADOR PRINCIPAL
#
# El orquestador invoca este subagente como cualquier otra herramienta.
# Internamente ejecuta el StateGraph completo de 3 nodos.
# ════════════════════════════════════════════════════════════════════════════
def _run_async(coro):
    """Ejecuta una corrutina desde un contexto síncrono (compatibilidad con @tool)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


async def _invocar_subagente_pagos(
    comprobante: str,
    pedido_id: str,
    cliente: str,
    monto_esperado: float,
    intentos: int,
) -> str:
    """Invoca el grafo_pagos de forma asíncrona."""
    resultado = await grafo_pagos.ainvoke({
        "messages": [HumanMessage(content=comprobante)],
        "comprobante_raw": comprobante,
        "pedido_id": pedido_id,
        "cliente": cliente,
        "monto_esperado": monto_esperado,
        "tipo_pago": "",
        "codigo_operacion": "",
        "monto_declarado": 0.0,
        "valido": False,
        "motivo": "",
        "intentos": intentos,
        "venta_registrada": "",
    })
    return resultado.get(
        "venta_registrada",
        json.dumps({"registrado": False, "motivo": "Sin resultado del subagente"}),
    )


@tool
def procesar_pago_minimarket(
    comprobante: str,
    pedido_id: str,
    cliente: str,
    monto_esperado: float,
    intentos: int = 0,
) -> str:
    """[DEEP AGENT] Subagente especialista en validación y registro de pagos.

    Invoca internamente el StateGraph `grafo_pagos` que:
      1. Clasifica el tipo de pago (Yape/Plin/BCP/Efectivo) con LCEL + Gemini.
      2. Extrae el código de operación del texto libre del cliente.
      3. Valida las reglas BPMN (>= 6 caracteres, monto coherente).
      4. Registra la venta en Supabase si el comprobante es válido.

    Úsalo en la Fase 4 del BPMN (Validación de Pago) en lugar de validar_comprobante_pago.

    Args:
        comprobante:    Texto libre enviado por el cliente como comprobante.
                        Ej: "yape operacion 123456 te mande 150 soles"
        pedido_id:      ID del pedido activo (ej: "PED-20261029-ABCD").
        cliente:        Teléfono del cliente (ej: "51987654321").
        monto_esperado: Monto total del pedido en soles (ej: 150.0).
        intentos:       Número de intentos previos fallidos (default 0).

    Returns:
        JSON string con:
          {registrado, venta_id?, pedido_id?, tipo_pago, operacion, monto, nuevo_stock?, motivo, intentos}
    """
    try:
        return _run_async(
            _invocar_subagente_pagos(comprobante, pedido_id, cliente, monto_esperado, intentos)
        )
    except Exception as exc:
        logger.error(f"[DEEP AGENT PAGOS] Error invocando subagente: {exc}")
        return json.dumps({
            "registrado": False,
            "motivo": f"Error interno del subagente de pagos: {str(exc)}",
            "intentos": intentos + 1,
        })
