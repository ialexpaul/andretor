"""Schemas Pydantic para integración con WhatsApp — Meta Cloud API y Twilio.

Soporta dos formatos de webhook entrante:
  - Meta Cloud API: JSON con estructura entry[].changes[].value.messages[]
  - Twilio WhatsApp: application/x-www-form-urlencoded (form data)
"""

from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field, ConfigDict


# ═══════════════════════════════════════════════════════════
# SCHEMAS META CLOUD API
# ═══════════════════════════════════════════════════════════

class WhatsAppMetadata(BaseModel):
    display_phone_number: Optional[str] = None
    phone_number_id: Optional[str] = None


class WhatsAppTextMessage(BaseModel):
    body: str = ""


class WhatsAppMediaItem(BaseModel):
    id: str
    mime_type: Optional[str] = None
    sha256: Optional[str] = None


class WhatsAppButtonReply(BaseModel):
    id: Optional[str] = None
    text: Optional[str] = None


class WhatsAppListReply(BaseModel):
    id: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None


class WhatsAppInteractive(BaseModel):
    type: Optional[str] = None
    button_reply: Optional[WhatsAppButtonReply] = None
    list_reply: Optional[WhatsAppListReply] = None


class WhatsAppMessageRaw(BaseModel):
    from_: str = Field(alias="from")
    id: str
    timestamp: str
    type: str = "text"
    text: Optional[WhatsAppTextMessage] = None
    image: Optional[WhatsAppMediaItem] = None
    document: Optional[WhatsAppMediaItem] = None
    interactive: Optional[WhatsAppInteractive] = None
    button: Optional[WhatsAppButtonReply] = None

    model_config = ConfigDict(populate_by_name=True)


class WhatsAppContact(BaseModel):
    profile: Optional[Dict[str, Any]] = None
    wa_id: Optional[str] = None


class WhatsAppValue(BaseModel):
    messaging_product: Optional[str] = None
    metadata: Optional[WhatsAppMetadata] = None
    contacts: Optional[List[WhatsAppContact]] = None
    messages: Optional[List[WhatsAppMessageRaw]] = None


class WhatsAppChange(BaseModel):
    value: WhatsAppValue
    field: str


class WhatsAppEntry(BaseModel):
    id: str
    changes: List[WhatsAppChange]


class WhatsAppWebhookPayload(BaseModel):
    """Payload raíz recibido de Meta Cloud API Webhook."""
    object: Optional[str] = None
    entry: List[WhatsAppEntry] = []


# ═══════════════════════════════════════════════════════════
# SCHEMA NORMALIZADO (común a Meta y Twilio)
# ═══════════════════════════════════════════════════════════

class MensajeWhatsAppNormalizado(BaseModel):
    """Estructura normalizada y desacoplada del mensaje entrante."""
    telefono: str
    texto: str = ""
    tipo: str = "text"
    media_id: Optional[str] = None
    imagen_b64: Optional[str] = None   # captura adjunta (base64 o data-URL), p. ej. desde el chat web
    message_id: str = ""
    phone_number_id: Optional[str] = None
    timestamp: Optional[str] = None
    raw_payload: Optional[Dict[str, Any]] = None
    proveedor: str = "meta"   # "meta" | "twilio"


# ═══════════════════════════════════════════════════════════
# EXTRACTOR META CLOUD API (JSON Webhook)
# ═══════════════════════════════════════════════════════════

def extraer_mensaje_normalizado(payload: dict) -> Optional[MensajeWhatsAppNormalizado]:
    """Extrae y normaliza los datos del webhook de Meta WhatsApp Cloud API.

    Soporta: texto, imagen, documento, botón interactivo y list reply.
    """
    try:
        entries = payload.get("entry", [])
        if not entries:
            return None

        changes = entries[0].get("changes", [])
        if not changes:
            return None

        val = changes[0].get("value", {})
        messages = val.get("messages", [])
        if not messages:
            return None

        msg = messages[0]
        meta = val.get("metadata", {})

        tipo = msg.get("type", "text")
        texto = ""
        media_id = None

        if tipo == "text" and "text" in msg:
            texto = msg["text"].get("body", "").strip()
        elif tipo == "button" and "button" in msg:
            texto = msg["button"].get("text", "").strip()
        elif tipo == "interactive" and "interactive" in msg:
            inter = msg["interactive"]
            if "button_reply" in inter:
                texto = inter["button_reply"].get("title", "")
            elif "list_reply" in inter:
                texto = inter["list_reply"].get("title", "")
        elif tipo == "image" and "image" in msg:
            media_id = msg["image"].get("id")
            texto = msg["image"].get("caption", "").strip() or "Comprobante de pago (imagen)"
        elif tipo == "document" and "document" in msg:
            media_id = msg["document"].get("id")
            texto = msg["document"].get("caption", "").strip() or "Comprobante de pago (PDF/documento)"

        return MensajeWhatsAppNormalizado(
            telefono=str(msg.get("from", "")),
            texto=texto,
            tipo=tipo,
            media_id=media_id,
            message_id=str(msg.get("id", "")),
            phone_number_id=str(meta.get("phone_number_id", "")) if meta else None,
            timestamp=str(msg.get("timestamp", "")),
            raw_payload=payload,
            proveedor="meta"
        )
    except Exception:
        return None


# ═══════════════════════════════════════════════════════════
# EXTRACTOR TWILIO (Form-data Webhook)
# ═══════════════════════════════════════════════════════════

def extraer_mensaje_twilio(form: dict) -> Optional[MensajeWhatsAppNormalizado]:
    """Extrae y normaliza los datos del webhook de Twilio WhatsApp.

    Twilio envía application/x-www-form-urlencoded con los campos:
      - From:        whatsapp:+51987654321  (número del cliente)
      - To:          whatsapp:+14155238886  (número Twilio)
      - Body:        texto del mensaje
      - MessageSid:  identificador único del mensaje
      - NumMedia:    cantidad de archivos multimedia adjuntos
      - MediaUrl0:   URL del primer archivo multimedia (si existe)
      - MediaContentType0: tipo MIME del archivo
    """
    try:
        from_raw = form.get("From", "")          # "whatsapp:+51987654321"
        body     = form.get("Body", "").strip()
        msg_sid  = form.get("MessageSid", "")
        to_raw   = form.get("To", "")
        num_media = int(form.get("NumMedia", 0))

        # Normalizar el número de teléfono (quitar prefijo "whatsapp:")
        telefono = from_raw.replace("whatsapp:", "").strip()

        # Determinar tipo y contenido
        tipo = "text"
        media_id = None

        if num_media > 0:
            media_url  = form.get("MediaUrl0", "")
            media_type = form.get("MediaContentType0", "")
            if "image" in media_type:
                tipo = "image"
            elif "pdf" in media_type or "document" in media_type:
                tipo = "document"
            else:
                tipo = "media"
            media_id = media_url   # En Twilio la "URL" es el media_id para descargar
            if not body:
                body = f"Comprobante adjunto ({media_type})"

        if not telefono:
            return None

        return MensajeWhatsAppNormalizado(
            telefono=telefono,
            texto=body,
            tipo=tipo,
            media_id=media_id,
            message_id=msg_sid,
            phone_number_id=to_raw.replace("whatsapp:", ""),
            timestamp=None,
            raw_payload=dict(form),
            proveedor="twilio"
        )
    except Exception:
        return None
