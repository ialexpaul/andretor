"""Módulo de configuración centralizada con Pydantic Settings.

Carga y valida las variables de entorno para la base de datos PostgreSQL,
WhatsApp Cloud API, Google Gemini y observabilidad con LangSmith.
"""

import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    """Configuraciones del sistema cargadas desde el entorno o archivo .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Base de Datos — Supabase PostgreSQL (asyncpg)
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/farro_mendez",
        description="URL de conexión asíncrona a Supabase/PostgreSQL con asyncpg"
    )

    # Supabase (configuración adicional de proyecto)
    SUPABASE_URL: str = Field(
        default="",
        description="URL del proyecto Supabase (https://<ref>.supabase.co)"
    )
    SUPABASE_PUBLISHABLE_KEY: str = Field(
        default="",
        description="Clave pública (anon key) de Supabase"
    )
    SUPABASE_SECRET_KEY: str = Field(
        default="",
        description="Clave secreta (service_role key) de Supabase"
    )

    # WhatsApp Cloud API (Meta Developers)
    WHATSAPP_API_TOKEN: str = Field(
        default="TU_TOKEN_AQUI",
        description="Token de acceso permanente o temporal de WhatsApp Cloud API"
    )
    WHATSAPP_PHONE_NUMBER_ID: str = Field(
        default="TU_PHONE_NUMBER_ID_AQUI",
        description="ID del número de teléfono registrado en WhatsApp Cloud API"
    )
    WHATSAPP_VERIFY_TOKEN: str = Field(
        default="TU_VERIFY_TOKEN_AQUI",
        description="Token secreto configurado en el Webhook de Meta para verificación GET"
    )
    WHATSAPP_API_URL: str = Field(
        default="https://graph.facebook.com/v21.0",
        description="URL base de la API de Graph de Meta"
    )

    # Google Gemini (Motor Cognitivo)
    GEMINI_API_KEY: str = Field(
        default="TU_GEMINI_API_KEY_AQUI",
        description="Clave de API para invocar modelos Google Gemini"
    )
    GEMINI_MODEL: str = Field(
        default="gemini-2.5-flash",
        description="Nombre del modelo Gemini a utilizar (ej. gemini-2.5-flash, gemini-1.5-flash)"
    )

    # WhatsApp Provider — selecciona entre 'meta' y 'twilio'
    WHATSAPP_PROVIDER: str = Field(
        default="meta",
        description="Proveedor de WhatsApp: 'meta' (Cloud API) o 'twilio' (Sandbox/Business)"
    )

    # Twilio WhatsApp API (alternativa a Meta Cloud API)
    TWILIO_ACCOUNT_SID: str = Field(
        default="TU_TWILIO_ACCOUNT_SID",
        description="Account SID de Twilio (empieza con AC...)"
    )
    TWILIO_AUTH_TOKEN: str = Field(
        default="TU_TWILIO_AUTH_TOKEN",
        description="Auth Token de Twilio"
    )
    TWILIO_FROM_NUMBER: str = Field(
        default="+14155238886",
        description="Número Twilio sandbox (+14155238886) o número aprobado"
    )

    # LangSmith (Capa 4 — Observabilidad, Monitoreo y Trazabilidad V2)
    LANGCHAIN_TRACING_V2: str = Field(
        default="true",
        description="Habilita el rastreo automático y telemetría en LangSmith"
    )
    LANGCHAIN_API_KEY: str = Field(
        default="",
        description="Clave de API de LangSmith para telemetría"
    )
    LANGCHAIN_PROJECT: str = Field(
        default="farro-mendez-ipa",
        description="Nombre del proyecto de monitoreo y auditoría en LangSmith"
    )
    LANGCHAIN_ENDPOINT: str = Field(
        default="https://api.smith.langchain.com",
        description="Endpoint oficial de la API de LangSmith"
    )

    # Servidor y Logging
    LOG_LEVEL: str = Field(
        default="INFO",
        description="Nivel de logging (DEBUG, INFO, WARNING, ERROR, CRITICAL)"
    )
    APP_HOST: str = Field(
        default="0.0.0.0",
        description="Host para bind de FastAPI"
    )
    APP_PORT: int = Field(
        default=8000,
        description="Puerto para bind de FastAPI"
    )

    # ── Panel del asesor humano (/asesor) ─────────────────────────────────────
    # Si se define, el panel exige este token (cabecera X-Asesor-Token).
    # Si queda vacío, el panel solo acepta conexiones desde la propia máquina (localhost).
    ASESOR_TOKEN: str = Field(default="", description="Token de acceso al panel del asesor")
    # Modo demo: si es True, el panel del asesor NO pide token ni siquiera por un túnel (ngrok).
    # Úsalo solo en demostraciones cortas: cualquiera con el enlace podría ver y responder casos.
    ASESOR_ABIERTO: bool = Field(default=False, description="Panel del asesor abierto, sin token (solo demos)")

    # ── Datos de pago mostrados al cliente ────────────────────────────────────
    PAGO_YAPE_NUMERO: str = Field(default="975929943", description="Número Yape/Plin para pagos")
    PAGO_TITULAR: str = Field(default="FARRO MENDEZ CORPORATION S.A.C.", description="Titular de la cuenta")
    PAGO_BCP_CUENTA: str = Field(default="", description="Cuenta BCP (opcional)")
    PAGO_BCP_CCI: str = Field(default="", description="CCI BCP (opcional)")

    # ── Multi-Minimarket ──────────────────────────────────────────────────────
    # ID por defecto del minimarket activo. Se usa cuando el webhook no puede
    # identificar el minimarket a partir del número de destino (phone_number_id).
    DEFAULT_MINIMARKET_ID: str = Field(
        default="FARRO-001",
        description="ID del minimarket por defecto (ej: 'FARRO-001')"
    )

    # Mapeo: número Twilio/Meta (phone_number_id o To) → minimarket_id
    # Permite a la plataforma atender múltiples minimarkets con un solo servidor.
    # Formato JSON: '{"<phone_number_id>": "<minimarket_id>", ...}'
    # Ejemplo: '{"+14155238886": "FARRO-001", "+15005550006": "MINIMARKET-002"}'
    MINIMARKET_PHONE_MAP: str = Field(
        default="{}",
        description="JSON dict de mapeo phone_number_id → minimarket_id"
    )

    @property
    def minimarket_map(self) -> dict:
        """Parsea el mapeo phone_number_id → minimarket_id desde la variable de entorno."""
        import json
        try:
            return json.loads(self.MINIMARKET_PHONE_MAP)
        except Exception:
            return {}

    def resolver_minimarket_id(self, phone_number_id: str) -> str:
        """Resuelve el minimarket_id a partir del phone_number_id del webhook.

        1. Busca en el mapa configurado (MINIMARKET_PHONE_MAP).
        2. Si no encuentra, retorna DEFAULT_MINIMARKET_ID.
        """
        return self.minimarket_map.get(phone_number_id or "", self.DEFAULT_MINIMARKET_ID)

    @property
    def sync_database_url(self) -> str:
        """Devuelve una URL sincrónica compatible con Alembic/psycopg2."""
        return self.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


# Instancia singleton de configuraciones
settings = Settings()

# Inyección en variables de entorno para activación automática de LangSmith Tracing
if settings.LANGCHAIN_TRACING_V2:
    os.environ["LANGCHAIN_TRACING_V2"] = settings.LANGCHAIN_TRACING_V2
if settings.LANGCHAIN_API_KEY:
    os.environ["LANGCHAIN_API_KEY"] = settings.LANGCHAIN_API_KEY
if settings.LANGCHAIN_PROJECT:
    os.environ["LANGCHAIN_PROJECT"] = settings.LANGCHAIN_PROJECT
if settings.LANGCHAIN_ENDPOINT:
    os.environ["LANGCHAIN_ENDPOINT"] = settings.LANGCHAIN_ENDPOINT
