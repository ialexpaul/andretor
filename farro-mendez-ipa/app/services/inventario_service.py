"""Servicio para consultas y administración de inventario.

Usa el SDK oficial supabase-py v2 (cliente síncrono ejecutado via asyncio.to_thread).
Soporte multi-minimarket: todas las consultas filtran por minimarket_id cuando se proporciona.
"""

import asyncio
from typing import Optional, List
from app.database import supabase_client
from app.utils.logger import logger


# ─────────────────────────────────────────────────────────────────────────────
# Datos del catálogo base para seed
# ─────────────────────────────────────────────────────────────────────────────
_CATALOGO_BASE = [
    {"codigo": "P001", "nombre": "Balanza Analítica Digital",       "precio": 150.00, "stock": 15, "minimarket_id": "FARRO-001"},
    {"codigo": "P002", "nombre": "Termómetro Infrarrojo Digital",   "precio": 85.00,  "stock": 20, "minimarket_id": "FARRO-001"},
    {"codigo": "P003", "nombre": "Pack Mascarillas KN95 x50",       "precio": 35.00,  "stock": 50, "minimarket_id": "FARRO-001"},
    {"codigo": "P004", "nombre": "Alcohol en Gel 1L Antibacterial", "precio": 18.50,  "stock": 0,  "minimarket_id": "FARRO-001"},
]


# ─────────────────────────────────────────────────────────────────────────────
# Helpers sincrónicos (internos) — ejecutados con asyncio.to_thread
# ─────────────────────────────────────────────────────────────────────────────

def _buscar_producto_sync(termino: str, minimarket_id: str = "FARRO-001") -> Optional[dict]:
    """Búsqueda multicapa de producto filtrada por minimarket_id."""
    term = termino.strip()

    def _base_query():
        """Query base con filtro de minimarket_id (si la columna existe en BD)."""
        try:
            return (
                supabase_client.table("inventario")
                .select("*")
                .eq("minimarket_id", minimarket_id)
            )
        except Exception:
            # Fallback: si la columna minimarket_id no existe aún, consulta sin filtro
            return supabase_client.table("inventario").select("*")

    # Intento 1: código exacto (case-insensitive)
    try:
        res = _base_query().ilike("codigo", term).limit(1).execute()
        if res.data:
            return res.data[0]
    except Exception:
        res = supabase_client.table("inventario").select("*").ilike("codigo", term).limit(1).execute()
        if res.data:
            return res.data[0]

    # Intento 2: nombre contiene el término completo
    try:
        res2 = _base_query().ilike("nombre", f"%{term}%").order("stock", desc=True).limit(1).execute()
        if res2.data:
            return res2.data[0]
    except Exception:
        res2 = supabase_client.table("inventario").select("*").ilike("nombre", f"%{term}%").order("stock", desc=True).limit(1).execute()
        if res2.data:
            return res2.data[0]

    # Intento 3: tokenizar — cada palabra de ≥ 3 chars debe aparecer en el nombre
    tokens = [t for t in term.split() if len(t) >= 3]
    if tokens:
        try:
            res3 = _base_query().order("stock", desc=True).execute()
        except Exception:
            res3 = supabase_client.table("inventario").select("*").order("stock", desc=True).execute()
        for row in (res3.data or []):
            nombre_lower = row.get("nombre", "").lower()
            if all(tok.lower() in nombre_lower for tok in tokens):
                return row

    # Intento 4: primera palabra significativa (fallback)
    first = tokens[0] if tokens else term
    try:
        res4 = _base_query().ilike("nombre", f"%{first}%").order("stock", desc=True).limit(1).execute()
        if res4.data:
            return res4.data[0]
    except Exception:
        res4 = supabase_client.table("inventario").select("*").ilike("nombre", f"%{first}%").order("stock", desc=True).limit(1).execute()
        if res4.data:
            return res4.data[0]

    return None


def _listar_catalogo_sync(minimarket_id: str = "FARRO-001") -> List[dict]:
    """Retorna todos los productos del minimarket especificado, ordenados por código."""
    try:
        res = (
            supabase_client.table("inventario")
            .select("*")
            .eq("minimarket_id", minimarket_id)
            .order("codigo")
            .execute()
        )
        # Con filtro la respuesta es definitiva: un minimarket sin productos devuelve [],
        # nunca el catálogo de otro minimarket.
        return res.data or []
    except Exception:
        pass
    # Fallback sin filtro SOLO si la columna minimarket_id aún no existe (pre-migración)
    res = supabase_client.table("inventario").select("*").order("codigo").execute()
    return res.data or []


def _seed_sync() -> None:
    """Inserta el catálogo base si la tabla inventario está vacía."""
    res = supabase_client.table("inventario").select("codigo").limit(1).execute()
    if res.data:
        return  # Ya tiene datos

    logger.info("Inicializando catálogo base de FARRO MENDEZ CORPORATION S.A.C...")
    # Intentar con minimarket_id; si falla, insertar sin él (pre-migración)
    try:
        supabase_client.table("inventario").insert(_CATALOGO_BASE).execute()
    except Exception:
        catalogo_sin_mk = [{k: v for k, v in p.items() if k != "minimarket_id"} for p in _CATALOGO_BASE]
        supabase_client.table("inventario").insert(catalogo_sin_mk).execute()
    logger.info("Catálogo inicial sembrado con éxito.")


def _registrar_minimarket_sync(
    minimarket_id: str,
    nombre: str,
    ruc: str = "",
    direccion: str = "",
    telefono_admin: str = "",
    whatsapp_number: str = "",
) -> dict:
    """Inserta o actualiza un minimarket en la tabla minimarkets."""
    data = {
        "minimarket_id": minimarket_id,
        "nombre": nombre,
        "ruc": ruc or None,
        "direccion": direccion or None,
        "telefono_admin": telefono_admin or None,
        "whatsapp_number": whatsapp_number or None,
        "activo": True,
    }
    res = (
        supabase_client.table("minimarkets")
        .upsert(data, on_conflict="minimarket_id")
        .execute()
    )
    return res.data[0] if res.data else data


# ─────────────────────────────────────────────────────────────────────────────
# API pública asíncrona
# ─────────────────────────────────────────────────────────────────────────────

async def consultar_producto(termino: str, minimarket_id: str = "FARRO-001") -> Optional[dict]:
    """Busca un producto por código exacto o coincidencia parcial en nombre.

    Filtra por minimarket_id para soporte multi-empresa.
    Estrategia multicapa con fallback si la columna aún no existe en BD.

    Returns:
        dict con campos: codigo, nombre, precio, stock — o None si no se encontró.
    """
    if not termino or not termino.strip():
        return None
    return await asyncio.to_thread(_buscar_producto_sync, termino, minimarket_id)


async def listar_catalogo(minimarket_id: str = "FARRO-001") -> List[dict]:
    """Retorna la lista completa del catálogo del minimarket especificado."""
    return await asyncio.to_thread(_listar_catalogo_sync, minimarket_id)


async def seed_catalogo_si_vacio() -> None:
    """Inserta productos iniciales en la base de datos si la tabla inventario está vacía."""
    await asyncio.to_thread(_seed_sync)


async def registrar_minimarket(
    minimarket_id: str,
    nombre: str,
    ruc: str = "",
    direccion: str = "",
    telefono_admin: str = "",
    whatsapp_number: str = "",
) -> dict:
    """Registra o actualiza un minimarket en la plataforma IPA.

    Idempotente: si el minimarket_id ya existe, actualiza sus datos.
    """
    return await asyncio.to_thread(
        _registrar_minimarket_sync,
        minimarket_id, nombre, ruc, direccion, telefono_admin, whatsapp_number,
    )


async def listar_minimarkets() -> List[dict]:
    """Retorna todos los minimarkets registrados en la plataforma."""
    def _listar_sync():
        res = supabase_client.table("minimarkets").select("*").order("creado_en").execute()
        return res.data or []
    return await asyncio.to_thread(_listar_sync)

