"""Servicio de integración con WhatsApp — Twilio WhatsApp API.

FARRO MENDEZ CORPORATION S.A.C. — IPA Platform

Lógica de envío:
  - Si phone_number_id == "TEST-PHONE-ID" → simula el envío (modo local/pruebas)
  - Si credenciales son placeholders       → simula el envío
  - En webhook real (cliente escribe primero) → envía por Twilio normalmente

Error 21654 (ContentSid Required):
  Ocurre cuando el bot intenta INICIAR una conversación con un número nuevo.
  Con Twilio WhatsApp (número real, no sandbox) solo puedes RESPONDER dentro
  de la ventana de 24 horas después de que el cliente te escribió primero.
  Solución: para pruebas locales usamos modo simulado; para producción el
  cliente siempre escribe primero y el bot responde.
"""

from typing import Optional
import httpx
from app.config import settings
from app.utils.logger import logger


# ═══════════════════════════════════════════════════════════
# CONSTANTES
# ═══════════════════════════════════════════════════════════

_TEST_PHONE_ID = "TEST-PHONE-ID"


# ═══════════════════════════════════════════════════════════
# FUNCIÓN PRINCIPAL
# ═══════════════════════════════════════════════════════════

async def enviar_mensaje(
    telefono: str,
    texto: str,
    phone_number_id: Optional[str] = None
) -> bool:
    """Envía un mensaje de texto al cliente vía Twilio WhatsApp.

    Detecta automáticamente si está en modo de prueba local y simula
    el envío sin llamar a la API (evita el error 21654 de Twilio).

    Args:
        telefono: Número del destinatario (e.g. "51987654321" o "+51987654321").
        texto: Texto del mensaje a enviar.
        phone_number_id: Identificador interno. Si es "TEST-PHONE-ID" → modo simulado.

    Returns:
        True si el mensaje fue enviado (o simulado) exitosamente.
    """
    # Modo prueba local: no llamar a Twilio, solo imprimir en logs
    es_test = (phone_number_id == _TEST_PHONE_ID) or (not telefono)
    if es_test:
        _simular_envio(telefono, texto)
        return True

    return await _enviar_twilio(telefono, texto)


# ═══════════════════════════════════════════════════════════
# ENVÍO REAL — TWILIO WHATSAPP API
# ═══════════════════════════════════════════════════════════

async def _enviar_twilio(telefono: str, texto: str) -> bool:
    """Envía mensaje usando Twilio WhatsApp REST API.

    IMPORTANTE — Por qué no hay ContentSid aquí:
    Twilio solo exige ContentSid cuando el BOT inicia la conversación.
    En nuestro flujo el CLIENTE siempre escribe primero (via webhook),
    lo que abre una ventana de 24h donde el bot puede responder libremente
    con texto plano sin plantilla. Esta función solo se invoca en ese contexto.

    Autenticación: HTTP Basic Auth (Account SID + Auth Token).
    Número origen: whatsapp:+17372508034 (configurado en .env)
    """
    account_sid = getattr(settings, "TWILIO_ACCOUNT_SID", "")
    auth_token  = getattr(settings, "TWILIO_AUTH_TOKEN", "")
    from_number = getattr(settings, "TWILIO_FROM_NUMBER", "+14155238886")

    # Sin credenciales reales → simular
    if not account_sid or "TU_SID" in account_sid or not auth_token:
        _simular_envio(telefono, texto)
        return True

    # Formatear números al esquema whatsapp:+XXXXXXXXXXX
    numero_destino = telefono.strip()
    if not numero_destino.startswith("+"):
        numero_destino = f"+{numero_destino}"

    from_wa = f"whatsapp:{from_number}"
    to_wa   = f"whatsapp:{numero_destino}"

    url = (
        f"https://api.twilio.com/2010-04-01/Accounts"
        f"/{account_sid}/Messages.json"
    )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                data={"From": from_wa, "To": to_wa, "Body": texto},
                auth=(account_sid, auth_token)
            )

        if resp.status_code in (200, 201):
            sid = resp.json().get("sid", "N/A")
            logger.info(f"[TWILIO] ✅ Mensaje enviado a {telefono} (SID: {sid})")
            return True

        # Diagnóstico específico por código de error Twilio
        try:
            err = resp.json()
            codigo   = err.get("code", 0)
            detalle  = err.get("message", resp.text)
        except Exception:
            codigo, detalle = 0, resp.text

        if codigo == 21654:
            logger.warning(
                f"[TWILIO] ⚠️  Error 21654 (ContentSid Required) para {telefono}. "
                "Esto ocurre cuando el bot intenta iniciar una conversación sin plantilla. "
                "En producción el cliente debe escribir primero. "
                "Para pruebas usa el endpoint /api/test/message (modo simulado)."
            )
        elif codigo == 63016:
            logger.warning(
                f"[TWILIO] ⚠️  Ventana de 24h expirada para {telefono}. "
                "El cliente debe enviar un nuevo mensaje para reabrir la sesión."
            )
        else:
            logger.error(
                f"[TWILIO] ❌ Error HTTP {resp.status_code} | "
                f"Código: {codigo} | Detalle: {detalle}"
            )
        return False

    except Exception as exc:
        logger.error(f"[TWILIO] ❌ Excepción al enviar mensaje a {telefono}: {exc}")
        return False


# ═══════════════════════════════════════════════════════════
# UTILIDADES
# ═══════════════════════════════════════════════════════════

def _simular_envio(telefono: str, texto: str) -> None:
    """Imprime el mensaje en consola simulando el envío (modo sin red/credenciales)."""
    separador = "─" * 52
    logger.info(
        f"\n[TWILIO SIMULADO] → {telefono}\n"
        f"{separador}\n"
        f"{texto}\n"
        f"{separador}"
    )


async def obtener_url_media(media_id: str) -> Optional[str]:
    """Descarga el binario de un archivo multimedia enviado por Twilio.

    En Twilio el 'media_id' es directamente la URL del archivo.
    Requiere autenticación Basic Auth.
    """
    account_sid = getattr(settings, "TWILIO_ACCOUNT_SID", "")
    auth_token  = getattr(settings, "TWILIO_AUTH_TOKEN", "")

    if not media_id or not account_sid or "TU_SID" in account_sid:
        logger.warning(f"[TWILIO] Sin credenciales para descargar media: {media_id}")
        return None

    # En Twilio el media_id del webhook ya es la URL directa
    if media_id.startswith("http"):
        return media_id

    logger.warning(f"[TWILIO] media_id no es una URL válida: {media_id}")
    return None


async def descargar_media(url: str) -> bytes:
    """Descarga los bytes del comprobante de pago desde la URL de Twilio."""
    account_sid = getattr(settings, "TWILIO_ACCOUNT_SID", "")
    auth_token  = getattr(settings, "TWILIO_AUTH_TOKEN", "")

    auth = (account_sid, auth_token) if account_sid and "TU_SID" not in account_sid else None

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(url, auth=auth)
            resp.raise_for_status()
            return resp.content
    except Exception as exc:
        logger.error(f"[TWILIO] Error descargando comprobante: {exc}")
        raise
