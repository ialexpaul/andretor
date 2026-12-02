"""Cliente Supabase para FARRO MENDEZ CORPORATION S.A.C. — IPA Platform.

Reemplaza el motor SQLAlchemy/asyncpg por el SDK oficial supabase-py v2.
Todas las operaciones de base de datos se realizan a través del cliente Supabase singleton.
"""

import asyncio
from supabase import create_client, Client
from app.config import settings
from app.utils.logger import logger


def get_supabase_client() -> Client:
    """Retorna el cliente Supabase singleton configurado con service_role key."""
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SECRET_KEY)


# Singleton global — usado en toda la aplicación
supabase_client: Client = get_supabase_client()


async def run_query(func, *args, **kwargs):
    """Ejecuta una función sincrónica del SDK Supabase de forma asíncrona usando asyncio.to_thread."""
    return await asyncio.to_thread(func, *args, **kwargs)


async def init_db() -> None:
    """Verifica la conexión a Supabase al arrancar la aplicación.

    No crea tablas (éstas se gestionan via Supabase Dashboard o SQL Editor).
    Simplemente comprueba que el cliente puede leer la tabla inventario.
    """
    try:
        response = await asyncio.to_thread(
            lambda: supabase_client.table("inventario").select("codigo").limit(1).execute()
        )
        logger.info("[DB] Conexión a Supabase verificada correctamente.")
    except Exception as exc:
        logger.warning(f"[DB] Aviso en verificación Supabase: {exc}")
