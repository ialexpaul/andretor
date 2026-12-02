"""Tests de integración para el Flujo RPA Orquestado (Deprecado).

El flujo RPA ha sido completamente reemplazado por la arquitectura 100% agéntica
con LangGraph StateGraph, LCEL y LangSmith.
"""

import pytest

pytestmark = pytest.mark.skip(
    reason="Flujo RPA deprecado y eliminado: Reemplazado por la arquitectura 100% agéntica LangGraph (agentic_flow.py)"
)
