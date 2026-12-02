"""Cadena LCEL Explícita — FARRO MENDEZ CORPORATION S.A.C.

Demuestra el uso explícito de LangChain Expression Language (LCEL)
con el operador pipe (|) para extracción estructurada de solicitudes.

Esta cadena complementa al agente ReAct principal (agentic_flow.py) y
es el ejemplo de LCEL explícito requerido en el entregable académico.

Flujo LCEL:
    ChatPromptTemplate | ChatGoogleGenerativeAI.with_structured_output(ContratoEntrada)
"""

from typing import Optional
from pydantic import BaseModel, Field
from langchain_core.prompts import ChatPromptTemplate
from app.config import settings
from app.utils.logger import logger


# ──────────────────────────────────────────────────────────────
# 1. Esquema de Salida Estructurada (Pydantic — Contrato LCEL)
# ──────────────────────────────────────────────────────────────
class ContratoEntrada(BaseModel):
    """Contrato de datos de entrada validado por el LLM vía LCEL."""

    accion: str = Field(
        description="Acción detectada: 'consulta', 'compra' o 'pago'"
    )
    producto: Optional[str] = Field(
        default=None,
        description="Nombre o código del producto solicitado (P001, P002, P003)"
    )
    cliente: Optional[str] = Field(
        default=None,
        description="Identificador del cliente (número de teléfono)"
    )
    cantidad: int = Field(
        default=1,
        ge=1,
        le=500,
        description="Cantidad de unidades solicitadas (1–500)"
    )
    es_valida: bool = Field(
        description="True si la solicitud cumple el contrato de datos"
    )
    motivo: str = Field(
        description="Justificación de la validación o rechazo"
    )


# ──────────────────────────────────────────────────────────────
# 2. Prompt Template LCEL
# ──────────────────────────────────────────────────────────────
_PROMPT_VALIDACION = ChatPromptTemplate.from_messages([
    (
        "system",
        """Eres el validador de contratos de entrada del sistema IPA de FARRO MENDEZ CORPORATION S.A.C.
Analiza el mensaje del cliente de WhatsApp y extrae la información requerida.

Catálogo de productos disponibles:
- P001: Balanza Analítica
- P002: Termómetro Digital
- P003: Microscopio Óptico

Reglas de validación:
- accion debe ser 'consulta', 'compra' o 'pago'
- producto es obligatorio para 'consulta' y 'compra'
- cantidad debe ser un entero entre 1 y 500
- Si el mensaje es un saludo, spam o irrelevante: es_valida = False
""",
    ),
    ("human", "Mensaje del cliente (teléfono: {telefono}): {mensaje}"),
])


# ──────────────────────────────────────────────────────────────
# 3. Construcción de la Cadena LCEL (operador pipe |)
# ──────────────────────────────────────────────────────────────
def construir_cadena_validacion_lcel():
    """Construye y devuelve la cadena LCEL de validación de contratos.

    Cadena: ChatPromptTemplate | LLM.with_structured_output(ContratoEntrada)

    Returns:
        Runnable LCEL listo para invocar con .invoke() o .ainvoke()
        None si la API Key de Gemini no está configurada.
    """
    api_key = settings.GEMINI_API_KEY
    if not api_key or "TU_GEMINI" in api_key:
        logger.warning("[LCEL CHAIN] No hay API Key de Gemini configurada. La cadena LCEL no está disponible.")
        return None

    try:
        from langchain_google_genai import ChatGoogleGenerativeAI

        llm = ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL,
            google_api_key=api_key,
            temperature=0.0,   # Determinístico para extracción de datos
        )

        # ─── PIPELINE LCEL (operador pipe) ───────────────────────
        # prompt | llm con salida estructurada vía Pydantic
        cadena = _PROMPT_VALIDACION | llm.with_structured_output(ContratoEntrada)
        # ──────────────────────────────────────────────────────────

        logger.info("[LCEL CHAIN] Cadena LCEL construida correctamente.")
        return cadena

    except Exception as exc:
        logger.error(f"[LCEL CHAIN] Error al construir la cadena LCEL: {exc}")
        return None


# ──────────────────────────────────────────────────────────────
# 4. Función de Uso — Invocar la Cadena LCEL
# ──────────────────────────────────────────────────────────────
async def validar_con_lcel(telefono: str, mensaje: str) -> Optional[ContratoEntrada]:
    """Valida un mensaje del cliente usando la cadena LCEL explícita.

    Ejemplo de uso en el flujo principal:
        resultado = await validar_con_lcel("51987654321", "Quiero 2 balanzas")
        if resultado and resultado.es_valida:
            # proceder con la compra...

    Args:
        telefono: Número de teléfono del cliente (identificador de sesión).
        mensaje: Texto enviado por el cliente por WhatsApp.

    Returns:
        ContratoEntrada validado, o None si la cadena no está disponible.
    """
    cadena = construir_cadena_validacion_lcel()
    if not cadena:
        return None

    try:
        resultado: ContratoEntrada = await cadena.ainvoke({
            "telefono": telefono,
            "mensaje": mensaje,
        })
        logger.info(
            f"[LCEL CHAIN] Validación exitosa — accion={resultado.accion}, "
            f"producto={resultado.producto}, es_valida={resultado.es_valida}"
        )
        return resultado
    except Exception as exc:
        logger.error(f"[LCEL CHAIN] Error al invocar la cadena LCEL: {exc}")
        return None

