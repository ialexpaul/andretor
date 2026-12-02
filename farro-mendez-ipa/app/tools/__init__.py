"""Exportación de tools para el Agente Orquestador LangChain.

FARRO MENDEZ CORPORATION S.A.C. — IPA Platform Multi-Minimarket
9 tools totales:
  - 2 tools de Deep Agent  : consultar_inventario_minimarket + procesar_pago_minimarket
  - 1 tool de búsqueda RAG : buscar_producto_semantico_tool (pgvector)
  - 6 tools de negocio     : validar, registrar pedido/venta, comprobante, derivar
"""

from app.tools.validar_solicitud import validar_solicitud_tool
from app.tools.consultar_stock import consultar_stock_y_precio
from app.tools.buscar_producto_semantico import buscar_producto_semantico_tool
from app.tools.registrar_pedido import registrar_pedido
from app.tools.validar_comprobante import validar_comprobante_pago
from app.tools.registrar_venta import registrar_venta
from app.tools.derivar_a_humano import derivar_a_humano

# ── DEEP AGENT TOOLS ──────────────────────────────────────────────────────────
# Cada tool invoca internamente un StateGraph compilado de forma independiente.
from app.agents.inventario_agent import consultar_inventario_minimarket
from app.agents.pagos_agent import procesar_pago_minimarket

AGENT_TOOLS = [
    validar_solicitud_tool,
    consultar_inventario_minimarket,   # 🤖 DEEP AGENT 1 — subagente de inventario
    procesar_pago_minimarket,          # 🤖 DEEP AGENT 2 — subagente de pagos
    consultar_stock_y_precio,          # Búsqueda exacta directa (fallback rápido)
    buscar_producto_semantico_tool,    # RAG semántico pgvector
    registrar_pedido,
    validar_comprobante_pago,          # Tool simple (fallback del Deep Agent pagos)
    registrar_venta,
    derivar_a_humano,
]

__all__ = [
    "validar_solicitud_tool",
    "consultar_inventario_minimarket",
    "procesar_pago_minimarket",
    "consultar_stock_y_precio",
    "buscar_producto_semantico_tool",
    "registrar_pedido",
    "validar_comprobante_pago",
    "registrar_venta",
    "derivar_a_humano",
    "AGENT_TOOLS",
]
