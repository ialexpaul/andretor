"""Análisis de capturas de comprobantes de pago con Gemini Vision.

Recibe la imagen (base64) que adjunta el cliente, y extrae de forma estructurada:
método (Yape, Plin, BCP, Interbank, BBVA, Scotiabank...), monto, número de operación,
fecha y destinatario. Luego cruza esos datos con el pedido y con los datos de pago
configurados para dar un veredicto que el agente usa en la Fase 4 del BPMN.
"""

import base64
import re
from typing import Literal, Optional

from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field

from app.config import settings
from app.utils.logger import logger

MIMES_PERMITIDOS = {"image/jpeg", "image/png", "image/webp"}
MAX_BYTES = 5 * 1024 * 1024  # 5 MB por imagen


class AnalisisComprobante(BaseModel):
    """Datos extraídos de la captura por el modelo de visión."""

    es_comprobante: bool = Field(description="True solo si la imagen es un comprobante/constancia de pago o transferencia")
    metodo: Literal["yape", "plin", "bcp", "interbank", "bbva", "scotiabank", "otro_banco", "desconocido"] = Field(
        default="desconocido", description="Aplicación o banco que emitió el comprobante"
    )
    monto: Optional[float] = Field(default=None, description="Monto pagado en soles, solo el número")
    operacion: Optional[str] = Field(default=None, description="Número o código de operación tal como aparece")
    fecha: Optional[str] = Field(default=None, description="Fecha y hora visibles, texto libre")
    destinatario: Optional[str] = Field(default=None, description="Nombre y/o número (puede estar enmascarado) de quien recibió el pago")
    pago_exitoso: bool = Field(default=True, description="False si la pantalla indica error, rechazo o pendiente")
    sospecha_edicion: bool = Field(default=False, description="True si hay señales de edición: fuentes distintas, recortes raros, montos desalineados")
    observaciones: str = Field(default="", description="Una frase breve con lo más relevante o por qué no es válido")


_PROMPT = (
    "Eres el verificador de comprobantes de pago de un minimarket en Perú. "
    "Analiza la imagen adjunta. Puede ser una captura de Yape, Plin, BCP, Interbank, BBVA, "
    "Scotiabank u otra constancia de transferencia. Extrae los datos EXACTAMENTE como se ven; "
    "si un dato no es legible déjalo vacío, nunca lo inventes. Si la imagen NO es un comprobante "
    "(una selfie, un meme, un producto, un documento cualquiera) marca es_comprobante=false."
)


def decodificar(imagen_b64: str) -> tuple[bytes, str]:
    """Acepta base64 puro o data-URL. Devuelve (bytes, mime). Lanza ValueError si es inválida."""
    mime = "image/jpeg"
    if imagen_b64.startswith("data:"):
        cabecera, _, imagen_b64 = imagen_b64.partition(",")
        mime = cabecera[5:].split(";")[0] or mime
    if mime not in MIMES_PERMITIDOS:
        raise ValueError(f"Formato de imagen no permitido ({mime}). Usa JPG, PNG o WEBP.")
    datos = base64.b64decode(imagen_b64, validate=False)
    if not datos or len(datos) > MAX_BYTES:
        raise ValueError("La imagen está vacía o supera los 5 MB.")
    return datos, mime


async def analizar_comprobante(imagen_b64: str) -> Optional[AnalisisComprobante]:
    """Envía la imagen a Gemini Vision y devuelve el análisis estructurado (None si falla)."""
    try:
        datos, mime = decodificar(imagen_b64)
        data_url = f"data:{mime};base64,{base64.b64encode(datos).decode()}"
        llm = ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL, google_api_key=settings.GEMINI_API_KEY, temperature=0.0
        ).with_structured_output(AnalisisComprobante)
        mensaje = HumanMessage(content=[
            {"type": "text", "text": _PROMPT},
            {"type": "image_url", "image_url": {"url": data_url}},
        ])
        resultado = await llm.ainvoke([mensaje])
        logger.info(f"[VISIÓN] Comprobante analizado: {resultado}")
        return resultado
    except ValueError:
        raise
    except Exception as exc:
        logger.error(f"[VISIÓN] No se pudo analizar la imagen: {exc}")
        return None


def _solo_digitos(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def verificar(a: AnalisisComprobante, monto_esperado: float = 0.0) -> dict:
    """Cruza el análisis con el pedido y con los datos de pago configurados."""
    problemas: list[str] = []

    if not a.es_comprobante:
        return {"valido": False, "problemas": ["La imagen no parece un comprobante de pago."]}
    if not a.pago_exitoso:
        problemas.append("La captura indica que el pago no fue exitoso.")
    if a.sospecha_edicion:
        problemas.append("La imagen muestra señales de edición.")

    operacion = re.sub(r"[^A-Za-z0-9]", "", a.operacion or "")
    if len(operacion) < 6:
        problemas.append("No se distingue un número de operación de al menos 6 caracteres.")

    if monto_esperado > 0:
        if a.monto is None:
            problemas.append("No se pudo leer el monto pagado.")
        elif a.monto < monto_esperado * 0.95:
            problemas.append(f"El monto pagado (S/ {a.monto:.2f}) es menor al del pedido (S/ {monto_esperado:.2f}).")

    # Destinatario: Yape/Plin enmascaran el número ("*** *** 943"); basta coincidir los últimos dígitos
    # o el nombre del titular.
    destino_ok: Optional[bool] = None
    if a.destinatario:
        ultimos = _solo_digitos(settings.PAGO_YAPE_NUMERO)[-3:]
        digitos = _solo_digitos(a.destinatario)
        tokens_titular = [t for t in re.findall(r"[a-záéíóúñ]{4,}", settings.PAGO_TITULAR.lower())]
        nombre_ok = any(t in a.destinatario.lower() for t in tokens_titular)
        destino_ok = (bool(ultimos) and digitos.endswith(ultimos)) or nombre_ok
        if not destino_ok:
            problemas.append("El destinatario no coincide con la cuenta del minimarket.")

    return {"valido": not problemas, "problemas": problemas, "destino_ok": destino_ok}


def resumen_para_agente(a: Optional[AnalisisComprobante], monto_esperado: float = 0.0) -> str:
    """Texto que se inyecta al agente en lugar de la imagen (datos ya verificados)."""
    if a is None:
        return ("[COMPROBANTE ADJUNTO] No se pudo analizar la imagen (servicio de visión no disponible). "
                "Pide al cliente que escriba el número de operación.")
    v = verificar(a, monto_esperado)
    if not a.es_comprobante:
        return ("[COMPROBANTE ADJUNTO] La imagen NO es un comprobante de pago. "
                "Pide amablemente una captura del comprobante o el número de operación.")
    estado = "VÁLIDO" if v["valido"] else "INVÁLIDO: " + " ".join(v["problemas"])
    return (
        f"[COMPROBANTE ADJUNTO analizado por visión] método={a.metodo}; operación={a.operacion or 'NINGUNO'}; "
        f"monto={a.monto if a.monto is not None else 'desconocido'}; fecha={a.fecha or 'no visible'}; "
        f"destinatario={a.destinatario or 'no visible'}; verificación={estado}. "
        f"Observaciones: {a.observaciones or 'ninguna'}"
    )
