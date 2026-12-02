"""Package de Agentes Especializados (Deep Agents) — Plataforma IPA Multi-Minimarket.

FARRO MENDEZ CORPORATION S.A.C. — Automatización Inteligente de Procesos
Arquitectura Deep Agents con LangGraph StateGraphs independientes.

Agentes disponibles:
    - inventario_agent: Subagente especialista en consulta de inventario por minimarket.
    - pagos_agent:      Subagente especialista en validación y registro de pagos.
"""

from app.agents.inventario_agent import (
    grafo_inventario,
    consultar_inventario_minimarket,
)
from app.agents.pagos_agent import (
    grafo_pagos,
    procesar_pago_minimarket,
)

__all__ = [
    "grafo_inventario",
    "consultar_inventario_minimarket",
    "grafo_pagos",
    "procesar_pago_minimarket",
]

