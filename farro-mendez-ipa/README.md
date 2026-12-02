# 🏪 FARRO MENDEZ CORPORATION S.A.C. — IPA Platform (100% Agéntico)

> **Automatización Inteligente de Procesos (IPA)**  
> Sistema de atención y cierre de pedidos por canal digital (WhatsApp) con Arquitectura 100% Agéntica basada en el ecosistema **LangChain, LangGraph y LangSmith**.

---

## 📋 Descripción del Proyecto

Este repositorio implementa la digitalización y automatización integral del proceso de **Atención de Pedidos Digitales por WhatsApp (modelo BPMN TO-BE)** para la empresa **FARRO MENDEZ CORPORATION S.A.C.**, conforme a las especificaciones académicas de automatización inteligente y los estándares de orquestación agéntica.

### Problema que resuelve
| Indicador | AS-IS (Manual) | TO-BE Meta (100% Agéntico) |
|---|---|---|
| Tiempo de ciclo (Mediana) | 1.56 horas | < 2.0 minutos |
| Tiempo de ciclo (Máximo) | 2.20 horas | < 5.0 minutos |
| Trabajo efectivo por caso | 16.30 minutos | < 30 segundos |
| Eficiencia de Ciclo (PCE) | 17.50 % | > 90 % |
| Reprocesos por error | 35.00 % | ≈ 0.00 % (Idempotencia SHA-256) |
| Visibilidad de stock | Silos / Manual | Tiempo real (PostgreSQL + Tool) |

---

## 🏛️ Las 4 Capas del Ecosistema LangChain

El sistema exhibe explícitamente las 4 capas arquitectónicas requeridas:

1. **Capa 1: `langchain-core` (Abstracciones Base y LCEL):**
   - Uso de `ChatPromptTemplate`, `StrOutputParser`, `BaseMessage`, `HumanMessage`, `AIMessage`, `SystemMessage`, y reducer `add_messages`.
   - Pipeline funcional **LCEL explícito** con el operador pipe (`|`):
     ```python
     cadena_validacion = prompt_validacion | llm | StrOutputParser()
     ```
   - Decorador `@tool` con tipado estricto en el catálogo de herramientas.

2. **Capa 2: `langchain + langgraph` (Orquestación Agéntica y Grafos):**
   - `StateGraph(EstadoAgente)` explícito con nodos nombrados (`validar_entrada`, `agente`, `herramientas`, `derivar_humano`).
   - Aristas directas y aristas condicionales (`add_conditional_edges`).
   - **Topología de Grafos con cálculo de grados (In-degree / Out-degree / Total):**
     * `START`: Saliente=1, Entrante=0 → Grado = 1
     * `validar_entrada`: Saliente=1, Entrante=1 → Grado = 2
     * `agente`: Saliente=3, Entrante=2 → Grado = 5
     * `herramientas`: Saliente=1, Entrante=1 → Grado = 2
     * `derivar_humano`: Saliente=1, Entrante=1 → Grado = 2
     * `END`: Saliente=0, Entrante=2 → Grado = 2
   - **Deep Agents / Sub-agentes:** Agente cognitivo principal con 6 tools especializadas.
   - **Human-in-the-Loop (HITL):** Grafo compilado con `interrupt_before=["herramientas"]` y persistencia con `MemorySaver` mapeado por `thread_id` (teléfono del cliente).

3. **Capa 3: `langserve / FastAPI` (Servicio y Exposición REST):**
   - Webhooks de WhatsApp Cloud API (`GET /webhook`, `POST /webhook`).
   - Endpoints de gobierno HITL:
     * `POST /api/hitl/resumir` para reanudación o rechazo supervisado.
     * `GET /api/hitl/estado` para inspección del checkpointer.
   - Banco de pruebas Lab 2: `POST /api/proceso/solicitud`.
   - Auditoría: `/api/inventario`, `/api/pedidos`, `/api/ventas`, `/api/cola-fallidos`, `/api/casos-escalados`.

4. **Capa 4: `langsmith` (Observabilidad y Trazabilidad en Tiempo Real):**
   - Integración nativa vía variables de entorno (`LANGCHAIN_TRACING_V2=true`, `LANGCHAIN_PROJECT=farro-mendez-ipa`).
   - Telemetría completa de latencia, costo en tokens, llamados a herramientas y ejecuciones de StateGraph.

---

## 📁 Estructura del Proyecto

```
farro-mendez-ipa/
├── .env.example              ← Variables de entorno y LangSmith
├── .gitignore
├── README.md
├── requirements.txt
├── docker-compose.yml
├── Dockerfile
├── alembic.ini
├── pytest.ini
├── app/
│   ├── main.py               ← FastAPI + Webhook + Endpoints HITL y Auditoría
│   ├── config.py             ← Settings Pydantic con LangSmith Tracing V2
│   ├── database.py           ← Engine async SQLAlchemy 2.0 + sessionmaker
│   ├── models/               ← ORM (inventario, pedidos, ventas, fallidos, escalados)
│   ├── schemas/              ← Contratos de entrada y esquemas WhatsApp
│   ├── services/             ← Servicios auxiliares (LCEL chain, idempotencia, DB)
│   ├── flows/
│   │   ├── __init__.py       ← Exportación del flujo agéntico y grafo
│   │   └── agentic_flow.py   ← StateGraph explícito LangGraph (4 nodos, HITL, LCEL)
│   ├── tools/                ← 6 tools del Agente (BPMN TO-BE)
│   └── utils/                ← Logger estructurado y constantes
├── alembic/
│   └── versions/             ← Migración inicial de tablas PostgreSQL
└── tests/
    ├── test_banco_pruebas_lab2.py  ← Banco de 4 pruebas obligatorias E2
    ├── test_idempotencia.py        ← Validación SHA-256
    └── test_agentic_flow.py        ← Tests unitarios de tools y prompt agéntico
```

---

## ⚙️ Configuración y Ejecución

### 1. Variables de Entorno (`.env`)
```bash
cp .env.example .env
```
Configura tu clave de Gemini y LangSmith:
```env
GEMINI_API_KEY=tu_api_key_de_gemini
GEMINI_MODEL=gemini-2.5-flash

LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=tu_api_key_de_langsmith
LANGCHAIN_PROJECT=farro-mendez-ipa
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
```

### 2. Iniciar el Servidor FastAPI
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Documentación Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🧪 Pruebas de Human-in-the-Loop (HITL)

1. **Simular mensaje y pausar antes de herramientas:**
   ```bash
   curl -X POST "http://localhost:8000/api/test/message?telefono=51987654321&texto=Quiero+2+balanzas&auto_resume_hitl=false"
   ```
2. **Inspeccionar el estado pausado:**
   ```bash
   curl -X GET "http://localhost:8000/api/hitl/estado?telefono=51987654321"
   ```
3. **Reanudar la ejecución aprobando la herramienta:**
   ```bash
   curl -X POST "http://localhost:8000/api/hitl/resumir?telefono=51987654321&aprobado=true"
   ```

---

*FARRO MENDEZ CORPORATION S.A.C. — Plataforma IPA 100% Agéntica (LangGraph 2026)*
