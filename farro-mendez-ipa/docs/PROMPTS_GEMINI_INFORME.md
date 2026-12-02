# Completar el INFORME FINAL - IPA con Gemini

Escrito para: Gemini (panel de Google Docs), que redactará las secciones faltantes; después las revisa el equipo y las lee el docente.

**Cómo usar este archivo**
1. Abre tu Google Doc y el panel de Gemini (el botón azul ✦ arriba a la derecha).
2. Pega el **PROMPT 0** y espera su respuesta ("Entendido…"). Luego pega, de a uno y en la misma conversación, los prompts **1** (Iteración 1), **2** (Iteración 2), **3** (Despliegue y componentes por capa), **4** (Análisis financiero) y **5** (Video y conclusiones). Si Gemini pierde el contexto, vuelve a pegar el PROMPT 0.
3. Lo que Gemini genere, revísalo y pégalo en el documento (Insertar → Pegar). **Revisa cada cifra**: los precios de AWS son de la región **us-east-1 (N. Virginia)**; los marcados "Verificado" se comprobaron en las páginas de AWS y los "Referencial" hay que validarlos con la calculadora de precios de AWS.
4. Inserta las figuras y capturas de la PARTE B donde indica cada sección.
5. Aplica las correcciones de la PARTE C al contenido que ya tiene tu informe.

---

# PARTE A — PROMPTS PARA GEMINI

## PROMPT 0 — Contexto y reglas (pegar primero)

```
Vas a ayudarme a completar el informe "INFORME FINAL - IPA" de la UPAO (Facultad de Ingeniería, Ingeniería de Sistemas e Inteligencia Artificial; curso Automatización Inteligente de Procesos; docente Urrelo Huiman, Luis Vladimir). El documento ya tiene secciones sobre LCEL, LangGraph, monitoreo en LangSmith, Deep Agents (solo el de Inventario), prompts seguros y escalado multi-minimarket. NO reescribas lo existente: redacta únicamente las secciones nuevas que te pida, en español formal académico, con títulos numerados y tablas donde convenga.

REGLAS ESTRICTAS
- Usa SOLO los datos de este mensaje. No inventes cifras, fechas, nombres ni resultados. Si falta un dato, escribe [COMPLETAR].
- Si algo figura como "pendiente" o "no validado", dilo con honestidad; no lo presentes como logrado.
- Cuando cites cifras de costos, indica que son supuestos referenciales.

DATOS VERIFICADOS DEL PROYECTO
Organización: FARRO MENDEZ CORPORATION S.A.C. (minimarket). Canal crítico: pedidos por WhatsApp. Volumen: 40 a 50 pedidos/mes (usar 45).
Línea base AS-IS: tiempo de ciclo mediana 1.56 h, máximo 2.20 h; trabajo efectivo 16.30 min por caso; eficiencia del ciclo (PCE) 17.5 %; reprocesos 35 %; costo horario del rol S/ 9.05. Metas TO-BE: ciclo < 2 min (máx < 5 min), trabajo efectivo < 30 s, PCE > 90 %, reprocesos ≈ 0 %.
Puntos de dolor: (1) el vendedor no ve el inventario y consulta al almacén; (2) esperas de 1.5 a 2.2 h; (3) 35 % de errores de precio/cantidad que obligan a rehacer el pedido.
BPMN TO-BE: carriles Cliente, Chatbot (Gemini) y Back-Office. Fases: 1 validar y normalizar solicitud; 2 consultar stock y precio; 3 registrar pedido con idempotencia y enviar métodos de pago; 4 validar comprobante (≥ 6 caracteres); 5 derivar a humano tras 2 comprobantes inválidos consecutivos; 6 registrar venta, descontar stock y confirmar.
Contrato de datos de entrada: accion (consulta|compra|pago, obligatorio); producto (código P001.. o nombre; obligatorio en consulta/compra); cliente (obligatorio en compra); cantidad (entero 1–500, en compra); decision (si|no, en compra); pedido_id (obligatorio en pago); comprobante (texto no vacío; ≥ 6 caracteres válido). Datos inválidos → HTTP 400 y registro en cola_fallidos con la carga original. Regla: ninguna escritura en BD con datos inválidos.
Idempotencia: clave = SHA-256(accion|producto|cliente|cantidad). Se excluyen timestamp, pedido_id y estado (variarían entre reintentos). Solicitud idéntica → HTTP 200 con el mismo pedido_id, sin duplicar.
Catálogo de errores (9): 1 falta "accion"; 2 tipo de dato inválido; 3 acción no contemplada; 4 producto inexistente (se informa al cliente); 5 comprobante vacío; 6 segundo comprobante inválido (deriva a Casos_Escalados); 7 pedido_id inexistente; 8 error interno/credencial caída (alertar y pausar); 9 fallo transitorio de BD (3 reintentos con espera 1 s, 2 s, 4 s).
Arquitectura actual: FastAPI + LangGraph StateGraph con 8 nodos: validar_entrada, saludo, catalogo, pedir_asesor, registrar_fallido (Caso A), agente (orquestador Gemini 2.5 Flash con tool calling), herramientas (ToolNode) y derivar_humano (Caso B); 15 aristas. Grados (entrada/salida): START 0/1; validar_entrada 1/5; agente 2/3; herramientas 1/1; registrar_fallido 1/1; derivar_humano 1/1; saludo 1/1; catalogo 1/1; pedir_asesor 1/1; END 6/0. Memoria por sesión con MemorySaver y thread_id = teléfono. HITL: interrupt_before en "herramientas" (auto-reanudado en el chat web) y escalamiento a humano.
Tools (9): validar_solicitud_tool, consultar_inventario_minimarket (Deep Agent Inventario), procesar_pago_minimarket (Deep Agent Pagos), consultar_stock_y_precio, buscar_producto_semantico_tool (pgvector), registrar_pedido (idempotente), validar_comprobante_pago, registrar_venta (descuenta stock, estado Pagado), derivar_a_humano.
Deep Agents (StateGraph propio, compilado aparte, invocado vía @tool): (1) Inventario: analizar_consulta (LCEL) → buscar_inventario (Supabase + RAG pgvector). (2) Pagos: clasificar_comprobante (LCEL; yape/plin/transferencia/efectivo) → validar_comprobante (reglas BPMN: código ≥ 6 alfanuméricos, monto ≥ 95 % del pedido) → registrar_pago (venta + stock).
Visión: el cliente adjunta la captura del comprobante; Gemini Vision extrae método (Yape, Plin, BCP, Interbank, BBVA, Scotiabank u otro), monto, operación, fecha, destinatario, si el pago fue exitoso y si hay señales de edición; el código verifica operación ≥ 6, monto ≥ 95 % del pedido y destinatario (últimos 3 dígitos del Yape o nombre del titular).
Mejoras de experiencia: saludo con el nombre del minimarket y menú de opciones (sin LLM); "¿qué productos tienen?" lista el catálogo con stock del minimarket; datos de pago tomados de configuración (PAGO_YAPE_NUMERO), nunca inventados por el modelo.
Traspaso a asesor humano: se activa por Caso A, Caso B o cuando el cliente pide hablar con una persona (botón "Hablar con un asesor"). Mientras hay caso abierto el bot NO responde; el asesor usa un panel web (/asesor, protegido con ASESOR_TOKEN) con bandeja de casos, contador de mensajes nuevos, conversación completa con capturas, respuesta en el mismo chat y botón "Devolver al bot".
Multi-minimarket (tenant): minimarket_id en estado, prompts, tools y consultas SQL (columna en inventario, pedidos, ventas, cola_fallidos y casos_escalados); tabla minimarkets; endpoint POST /api/minimarket/registro; resolución del tenant por el número de WhatsApp de destino (MINIMARKET_PHONE_MAP); herramienta de línea de comandos catalogo.py (listar, agregar, actualizar, sumar stock, eliminar, importar/exportar CSV); datos de ejemplo: 2 minimarkets (FARRO-001, BODEGA-002) y 26 productos. Se corrigió una fuga: un minimarket sin productos mostraba el catálogo de otro.
Stack: Python, FastAPI, LangChain Core (LCEL), LangGraph, Google Gemini 2.5 Flash (y Gemini Vision), gemini-embedding-001, Supabase (PostgreSQL + pgvector), Twilio WhatsApp, LangSmith.
Evidencia LangSmith (02/11/2026, proyecto farro-mendez-ipa): 16 trazas; 23 llamadas al LLM (1 con error); latencia de traza P50 5.0 s y P99 15.0 s; latencia LLM P50 2.08 s y P99 11.8 s; tokens medios 2,113 por traza; costo medio US$ 0.0012 por traza (mediana 0.0008; total de las 16 trazas US$ 0.0197); ejecuciones por nodo: agente 16, validar_entrada 8, herramientas 8, derivar_humano 2.
Pruebas: 19 pruebas automatizadas (pytest) pasan. El banco de pruebas del Lab 2 (P1 validación HTTP 400, P2 idempotencia, P3 cola de fallidos, P4 códigos de respuesta) está pendiente de adaptar a Supabase: NO afirmes que pasa.
Estado de canales: la integración con WhatsApp (webhook, envío por Twilio, descarga de imágenes) está implementada pero NO validada con un número real porque la cuenta de prueba de Twilio expiró. La demostración se hace con el chat web simulado, que ejecuta el mismo agente.
Limitaciones conocidas: la memoria del bot y los casos del asesor viven en RAM (se pierden al reiniciar; para varias réplicas deben migrar a Redis o PostgreSQL); no se detecta el mismo número de operación usado dos veces; ante un error de conexión a la BD el agente llegó a responder "sin stock" en lugar de "sistema no disponible" (visible en una traza de LangSmith).

Responde solo: "Entendido. Listo para las secciones."
```

## PROMPT 1 — Iteración 1 (una organización)

```
Redacta la ITERACIÓN 1 del informe, que corresponde a UNA organización (FARRO MENDEZ CORPORATION S.A.C.) siguiendo desarrollo guiado por especificaciones con revisión humana en cada artefacto. Usa estos apartados, en este orden, con encabezados numerados y tablas:

1. La organización: perfil, problema y tabla de indicadores AS-IS frente a las metas TO-BE.
2. Constitución (revisada por el humano): propón 8 principios del proyecto, cada uno con "Principio", "Por qué" y "Cómo se verifica". Basa los principios en estos hechos del proyecto: (a) validar antes de escribir en la BD; (b) idempotencia SHA-256 contra duplicados; (c) el modelo nunca inventa precios, stock ni datos de pago: salen de herramientas o configuración; (d) un humano interviene en casos críticos (2 comprobantes inválidos, solicitud no entendida); (e) respuestas en español, breves y cordiales; (f) las credenciales viven en variables de entorno; (g) toda ejecución es trazable en LangSmith; (h) memoria de la conversación por teléfono. Añade una línea "Aprobado por: [COMPLETAR]".
3. Proceso mapeado: describe el proceso AS-IS (3 puntos de dolor) y el TO-BE en BPMN con sus 3 carriles, las 6 fases y los gateways (¿hay stock?, ¿el cliente compra?, ¿comprobante válido?, ¿falla 2 veces?). Cierra con una tabla de equivalencia BPMN → implementación LangGraph.
4. Especificaciones (revisadas por el humano): contrato de datos de entrada (tabla campo/tipo/obligatorio/restricción/acción ante fallo), diseño de la clave de idempotencia, catálogo de los 9 errores (clase, respuesta, ¿reintenta?) y el banco de pruebas P1–P4. Incluye una lista de verificación de la revisión humana con casillas.
5. Plan de trabajo (revisado por el humano): tabla de fases e hitos con columnas Fase, Entregable, Responsable [COMPLETAR], Fecha [COMPLETAR].
6. Tareas: tabla con ID, tarea, responsable [COMPLETAR], estado y entregable. Estados permitidos: Hecho / Parcial / Pendiente. Considera hechas: contrato de entrada, idempotencia, 9 tools, grafo LangGraph con HITL, integración con Supabase, trazabilidad en LangSmith. Considera pendiente: adaptar el banco de pruebas P1–P4 a Supabase.
7. Validación de la iteración: criterios de aceptación y resultado. Cita las 19 pruebas automatizadas que pasan, la evidencia de LangSmith y una tabla "meta vs. resultado medido" para los KPIs. Usa los datos medidos (latencia por turno P50 5.0 s) y marca [MEDIR] el ciclo completo de punta a punta, que aún no se midió.

Extensión: unas 3 a 4 páginas. No repitas las secciones técnicas que el informe ya tiene.
```

## PROMPT 2 — Iteración 2 (Deep Agent, tenant, validación)

```
Redacta la ITERACIÓN 2 del informe, con estos apartados, en este orden:

1. Identificar y documentar el Deep Agent. El informe ya documenta el subagente de Inventario; añade el subagente de PAGOS y la capacidad de VISIÓN. Para cada Deep Agent da una tabla con: estado propio, LLM, pipeline LCEL, nodos, compilación independiente, interfaz con el orquestador (@tool) y cuándo se invoca. Explica los criterios usados para decidir qué es un Deep Agent (responsabilidad única, estado propio, StateGraph compilado aparte, interfaz @tool). Describe el flujo de una captura de comprobante: adjunto → Gemini Vision → verificaciones (es comprobante, pago exitoso, sin señales de edición, operación ≥ 6, monto ≥ 95 %, destinatario) → registro de venta o nueva solicitud → escalamiento al segundo fallo.
2. Tenant (para el escalado): explica la estrategia multi-tenant (aislamiento lógico por minimarket_id en una misma base), el modelo de datos, cómo se resuelve el tenant por el número de WhatsApp de destino, el onboarding de un nuevo minimarket (endpoint de registro + carga de catálogo con la herramienta catalogo.py) y la corrección de la fuga de catálogo entre tenants. Incluye una tabla "Roadmap" actualizada con estado Implementado en: minimarket_id en estado y prompts, en parámetros de tools, columna minimarket_id en Supabase, filtrado SQL por minimarket_id, onboarding (POST /api/minimarket/registro). Aclara que el panel del asesor aún no filtra por tenant [COMPLETAR si se implementa].
3. Constitución (enmiendas de la iteración 2): añade 4 principios: aislamiento por tenant, humano al mando (el asesor puede tomar el control y el bot se silencia), los datos de pago salen de configuración y no del modelo, y trazabilidad de cada decisión. Cada uno con "Por qué" y "Cómo se verifica".
4. Especificaciones (revisadas por el humano): requisitos funcionales con criterio de aceptación en formato Dado/Cuando/Entonces: RF-01 saludo con nombre del minimarket; RF-02 catálogo por chat filtrado por minimarket; RF-03 pago con captura de comprobante; RF-04 traspaso a asesor humano (activación, silencio del bot, respuesta en el mismo chat, devolución al bot); RF-05 alta de un nuevo minimarket.
5. Plan de trabajo de la iteración: tabla Fase, Entregable, Responsable [COMPLETAR], Fecha [COMPLETAR].
6. Tareas: tabla con ID, tarea y estado (Hecho/Parcial/Pendiente). Hecho: multi-minimarket completo, Deep Agent de Pagos, Gemini Vision, saludo, catálogo por chat, traspaso a asesor con panel, datos de pago configurables, herramienta catalogo.py. Parcial: integración WhatsApp (implementada, no validada con número real). Pendiente: adaptar banco P1–P4, persistencia del estado fuera de RAM, detección de operación duplicada.
7. Validación de la iteración: qué se probó y cómo (19 pruebas automatizadas; pruebas funcionales manuales en el chat web: saludo, catálogo por minimarket, compra, comprobante válido e inválido, escalamiento y respuesta del asesor), resultados y limitaciones conocidas. Sé honesto con lo no validado.

Extensión: 4 a 5 páginas. Marca con [FIGURA n: descripción] los lugares donde irán capturas de pantalla (te las daré aparte).
```

## PROMPT 3 — Despliegue y componentes por capa

```
Redacta la sección DESPLIEGUE del informe, con estos apartados:

3.1 Arquitectura de componentes por capa. Escribe una introducción breve y luego UNA TABLA con las columnas: Capa | Componente | Archivo o tecnología | Responsabilidad. Documenta TODOS estos componentes, agrupados por capa:

CAPA 1 — PERCEPCIÓN
- Webhook de WhatsApp | app/main.py (GET y POST /webhook) | Verifica el token, recibe los mensajes de Twilio o Meta y los entrega al agente en segundo plano.
- Extractores de mensajes | app/schemas/whatsapp.py | Normalizan el mensaje de Twilio (formulario) y de Meta (JSON) a un formato único: texto, tipo, imagen, teléfono y número de destino.
- Chat web de simulación | app/static/chat.html y /api/chat/* | Cliente web con selector de minimarket, adjuntar o pegar el comprobante y botón para hablar con un asesor.
- Contrato de entrada | app/schemas/contrato_entrada.py y /api/proceso/solicitud | Valida accion, producto, cliente, cantidad, decision, pedido_id y comprobante; responde HTTP 400 si son inválidos.

CAPA 2 — ORQUESTADOR COGNITIVO
- StateGraph principal | app/flows/agentic_flow.py | 8 nodos y 15 aristas, routers condicionales, memoria por thread_id (MemorySaver) y HITL con interrupt_before.
- Nodo validar_entrada | agentic_flow.py (LCEL) | Detecta saludo, pedido de catálogo o de asesor, y clasifica la intención (consulta, compra, pago o inválido).
- Nodo agente | agentic_flow.py (Gemini 2.5 Flash) | Orquestador con tool calling sobre 9 herramientas.
- Nodos saludo, catalogo y pedir_asesor | agentic_flow.py | Respuestas directas sin LLM: bienvenida con el nombre del minimarket, lista de productos con stock y escalamiento a una persona.
- Pipelines LCEL | agentic_flow.py y app/services/lcel_chain.py | Clasificación de intención, extracción de producto y cantidad, respuesta sin stock y validación estructurada.
- Prompt del sistema | SYSTEM_PROMPT_BPMN | Estructura ROL, CONTEXTO, TAREA, FORMATO y LÍMITES, con minimarket_id y datos de pago inyectados.
- Gemini Vision | app/services/comprobante_vision.py | Lee la captura del comprobante y verifica monto, operación, destinatario y señales de edición.
- Embeddings | app/services/vector_service.py | gemini-embedding-001 y pgvector para la búsqueda semántica de productos.

CAPA 3 — CAJA DE HERRAMIENTAS
- validar_solicitud_tool | app/tools/validar_solicitud.py | Valida y normaliza la solicitud.
- consultar_stock_y_precio | app/tools/consultar_stock.py | Consulta directa de stock y precio.
- buscar_producto_semantico_tool | app/tools/buscar_producto_semantico.py | Búsqueda semántica (RAG con pgvector).
- registrar_pedido | app/tools/registrar_pedido.py y app/services/idempotencia.py | Inserta el pedido con idempotencia SHA-256 y devuelve los datos de pago.
- validar_comprobante_pago | app/tools/validar_comprobante.py | Regla del comprobante (≥ 6 caracteres).
- registrar_venta | app/tools/registrar_venta.py y app/services/venta_service.py | Cierra la venta, descuenta stock y marca el pedido como pagado.
- derivar_a_humano | app/tools/derivar_a_humano.py | Escala el caso a un asesor.
- Deep Agent de Inventario | app/agents/inventario_agent.py | StateGraph propio: analizar_consulta (LCEL) y buscar_inventario (Supabase y RAG).
- Deep Agent de Pagos | app/agents/pagos_agent.py | StateGraph propio: clasificar, validar y registrar el pago.
- Servicios de negocio | app/services/inventario_service.py y pedido_service.py | Acceso a datos filtrado por minimarket_id.

CAPA 4 — ESCALAMIENTO Y GOBERNANZA
- Traspaso a asesor humano | app/services/handoff.py | Abre el caso, silencia al bot, entrega los mensajes del cliente al asesor y permite devolver el control al bot.
- Panel del asesor | app/static/asesor.html y /api/asesor/* | Bandeja de casos, conversación con capturas, respuesta en el mismo chat; protegido con ASESOR_TOKEN.
- Nodos registrar_fallido y derivar_humano | agentic_flow.py | Caso A (solicitud no válida) y Caso B (segundo comprobante inválido).
- Registro de incidentes | app/services/cola_fallidos_service.py | Tablas cola_fallidos y casos_escalados.
- Auditoría | /api/pedidos, /api/ventas, /api/cola-fallidos, /api/casos-escalados | Consulta de los registros.
- Trazabilidad | LangSmith (Tracing V2) | Latencia, tokens, costo y ejecuciones por nodo.

CAPA 5 — RESPUESTA / ACTUADOR
- Envío por WhatsApp | app/services/whatsapp_service.py | Envía la respuesta por Twilio (o la simula en pruebas).
- Respuesta del chat web | /api/chat/enviar y /api/chat/resultado | Devuelve la respuesta y la traza de pasos.
- Mensajes del asesor | /api/chat/asesor | El chat consulta si el asesor respondió.

DATOS Y CONFIGURACIÓN (transversal)
- Supabase (PostgreSQL y pgvector) | tablas inventario, minimarkets, pedidos, ventas, casos_escalados, cola_fallidos, conversaciones y vectores | Persistencia multi-minimarket.
- Configuración | app/config.py y archivo .env | Claves, datos de pago, mapa de minimarkets y token del asesor.
- Utilidades | catalogo.py, seed_productos.py y los scripts supabase_*.sql | Gestión del catálogo y creación de tablas.

3.2 Arquitectura de 5 capas: explica la figura "Arquitectura de componentes (5 capas)" que insertaré yo, y cómo fluye un mensaje de la capa 1 a la 5.

3.3 Despliegue propuesto en AWS, REGIÓN us-east-1 (N. Virginia). Explica la figura "Arquitectura de despliegue en AWS" que insertaré yo: Route 53 y ACM (DNS y TLS); AWS WAF y Application Load Balancer en subredes públicas; Internet Gateway; NAT Gateway para la salida a Internet; servicio ECS Fargate (1 tarea de 0.5 vCPU y 1 GB con FastAPI y LangGraph) en subredes privadas; ECR (imagen Docker); Secrets Manager (claves); CloudWatch (logs y alarmas); IAM (rol de la tarea); ElastiCache Redis y S3 como opcionales. Supabase, Gemini, LangSmith y Twilio son servicios externos consumidos por HTTPS. Incluye una tabla de componentes (componente, función, tipo: AWS / externo / opcional) y el flujo de una petición en 4 pasos: 1 el cliente escribe; 2 llega por HTTPS al Internet Gateway; 3 el balanceador, con WAF, la envía a la tarea Fargate; 4 la API consulta Supabase y Gemini por el NAT y responde, y si hay escalamiento atiende el asesor.

3.4 Decisiones y riesgos: con una sola tarea el estado en memoria funciona; para varias tareas hay que moverlo a Redis o PostgreSQL. El NAT Gateway es de los componentes más caros, y existe una variante económica sin balanceador ni NAT (un servidor pequeño con Docker). Aclara que es una PROPUESTA: hoy el sistema se ejecuta en local y no está desplegado en AWS.
```

## PROMPT 4 — Análisis financiero (Costos: TCO, ROI, Retorno y VAN)

```
Redacta la sección COSTOS con el análisis financiero: TCO, ROI, Retorno (periodo de recuperación) y VAN. Usa EXACTAMENTE estos datos. Son referenciales: indica en el texto que los precios son de lista de AWS en la región us-east-1 (N. Virginia) y deben validarse con la calculadora de precios de AWS. No inventes otros valores.

SUPUESTOS GENERALES
Tipo de cambio S/ 3.75 por US$. Tasa de descuento 12 % anual. Horizonte 3 años. 45 pedidos al mes. Inversión inicial S/ 8,000 (320 horas de desarrollo × S/ 25 por hora, costo de oportunidad). Precio del servicio S/ 150 por minimarket al mes. 10 turnos de conversación por pedido. 730 horas por mes.

PRECIOS DE AWS EN us-east-1 (N. Virginia) Y COSTO MENSUAL (US$)
| Servicio | Precio unitario | Consumo supuesto | Costo mensual | Estado del dato |
| ECS Fargate | US$ 0.04048 por vCPU-hora y US$ 0.004445 por GB-hora (Linux x86) | 0.5 vCPU y 1 GB, 24 x 7 | 18.02 | Verificado en la página de precios de AWS |
| Application Load Balancer | US$ 0.0225 por hora + LCU (US$ 0.008 por LCU-hora) | 1 balanceador, 1 LCU | 22.27 | Hora verificada; LCU referencial |
| NAT Gateway | US$ 0.045 por hora + US$ 0.045 por GB procesado | 1 NAT, 2 GB | 32.94 | Verificado |
| AWS WAF | US$ 5 por ACL + US$ 1 por regla + US$ 0.60 por millón de solicitudes | 1 ACL, 3 reglas, 50 mil solicitudes | 8.03 | Verificado |
| Route 53 | US$ 0.50 por zona alojada + consultas | 1 zona | 1.00 | Referencial |
| Secrets Manager | US$ 0.40 por secreto al mes | 5 secretos | 2.00 | Referencial |
| CloudWatch | Logs por GB + alarmas | Logs mínimos y 3 alarmas | 2.00 | Referencial |
| ECR | US$ 0.10 por GB-mes | Imagen de pocos GB | 0.50 | Referencial |
| ACM | Certificados públicos gratuitos | 1 certificado | 0.00 | Referencial |
Total AWS (variante completa): US$ 86.8 al mes.

OTROS COSTOS MENSUALES (US$)
Supabase Pro 25 (evita la pausa automática del plan gratuito). Twilio WhatsApp 8 (supuesto). Gemini API 0.56 (medido en LangSmith: US$ 0.0012 por traza × 45 pedidos × 10 turnos). LangSmith plan gratuito 0.

TCO MENSUAL
- Variante COMPLETA AWS: 86.8 + 25 + 8 + 0.56 = US$ 120.3 ≈ S/ 451.
- Variante ECONÓMICA (un servidor pequeño con Docker, sin ALB ni NAT ni WAF): servidor 12.3 + disco 1.6 + IPv4 pública 3.65 + ECR 0.5 = 18.0; más Supabase 25, Twilio 8 y Gemini 0.56 = US$ 51.6 ≈ S/ 193.
Presenta también el TCO a 3 años de cada variante (mensual × 36 + inversión inicial).

BENEFICIO POR MANO DE OBRA (un minimarket)
AS-IS: S/ 2.46 por caso (16.30 min × S/ 9.05/h); con 35 % de reprocesos S/ 3.32; mensual S/ 149.4. TO-BE: 30 s por caso = S/ 0.075 y revisión humana del 10 % de los casos (10 min cada uno) = S/ 6.8 al mes. Ahorro neto S/ 139 al mes = S/ 1,670 al año.
Costo variable por minimarket: Gemini + Twilio = US$ 8.56 = S/ 32.1 al mes.

ESCENARIOS CON UN SOLO MINIMARKET (45 pedidos al mes)
| Variante | Solo mano de obra: neto al año / VAN | Con ventas recuperadas (+S/ 90 al mes, supuesto): neto al año / VAN |
| Completa | −S/ 3,744 / −S/ 16,992 | −S/ 2,664 / −S/ 14,399 |
| Económica | −S/ 651 / −S/ 9,563 | +S/ 429 / −S/ 6,969 |

ESCENARIO SaaS (N minimarkets a S/ 150 al mes; costo fijo S/ 419 al mes en la variante completa y S/ 161 en la económica; costo variable S/ 32.1 por minimarket)
| Variante | N | Margen al mes | Neto al año | VAN | ROI a 3 años | Recuperación |
| Económica | 3 | S/ 192 | S/ 2,309 | −S/ 2,455 | −13 % | 41.6 meses |
| Económica | 5 | S/ 428 | S/ 5,138 | +S/ 4,341 | +93 % | 18.7 meses |
| Económica | 10 | S/ 1,018 | S/ 12,212 | +S/ 21,332 | +358 % | 7.9 meses |
| Económica | 20 | S/ 2,197 | S/ 26,360 | +S/ 55,313 | +889 % | 3.6 meses |
| Completa | 3 | −S/ 65 | −S/ 785 | −S/ 9,884 | −129 % | no se recupera |
| Completa | 5 | S/ 170 | S/ 2,045 | −S/ 3,088 | −23 % | 46.9 meses |
| Completa | 10 | S/ 760 | S/ 9,119 | +S/ 13,902 | +242 % | 10.5 meses |
| Completa | 20 | S/ 1,939 | S/ 23,267 | +S/ 47,883 | +773 % | 4.1 meses |
Equilibrio operativo (cubrir costos mensuales): 1.4 minimarkets en la variante económica y 3.6 en la completa.

ESTRUCTURA PEDIDA
(1) Tabla de supuestos. (2) Tabla de precios y TCO por servicio. (3) Fórmulas de TCO, ROI, VAN y periodo de recuperación. (4) Tablas de escenarios. (5) Sensibilidad breve: qué pasa si el precio por minimarket baja o sube, o si cambia el tipo de cambio. (6) Conclusión HONESTA: con un solo minimarket de 45 pedidos al mes el ahorro de mano de obra no justifica la inversión; el caso de negocio se sostiene como plataforma multi-minimarket: la variante económica cubre sus costos con 2 minimarkets y recupera la inversión en unos 19 meses con 5; la variante completa necesita al menos 6 (VAN = 0 con 5.9). La económica tiene VAN positivo desde 4 minimarkets (VAN = 0 con 3.7). No exageres beneficios.
```

## PROMPT 5 — Video, conclusiones y trabajo futuro

```
Redacta las secciones finales del informe:

A. ENLACE DEL VIDEO. Sección titulada "Enlace del video de la aplicación" con el texto [COMPLETAR ENLACE]. Debajo, un guion de 6 minutos: 1 contexto y problema (30 s); 2 arquitectura por capas y despliegue (60 s); 3 demo del chat: saludo, catálogo, compra y pago con captura (150 s); 4 traspaso a asesor desde /asesor (60 s); 5 multi-minimarket y LangSmith (45 s); 6 limitaciones y cierre (15 s).

B. CONCLUSIONES: 5 conclusiones apoyadas solo en los datos del contexto.

C. TRABAJO FUTURO: persistir el estado fuera de RAM (Redis o PostgreSQL), validar WhatsApp con un número real, adaptar el banco de pruebas P1 a P4 a Supabase, detectar números de operación duplicados, manejar mejor los errores de base de datos (no responder "sin stock" cuando la BD falla) y desplegar en AWS.
```

---

# PARTE B — Capturas y figuras para insertar (guion)

Toma las capturas con el sistema corriendo (`uvicorn app.main:app --reload --port 8000`). Número de figura sugerido entre corchetes: coincide con las marcas [FIGURA n] del PROMPT 2.

| Fig. | Qué mostrar | Cómo conseguirla |
|---|---|---|
| 1 | Arranque local y pruebas | Terminal con `Application startup complete` y, en otra, `python -m pytest -q --ignore=tests/test_banco_pruebas_lab2.py` → "19 passed" |
| 2 | API documentada | http://localhost:8000/docs (se ven los grupos del chat, asesor, inventario) |
| 3 | Saludo con el minimarket | `/chat` → Nueva conversación → escribe "hola" (sale "Bienvenido a *…*") |
| 4 | Catálogo por minimarket | "¿qué productos tienen?" en FARRO-001; cambia el selector a BODEGA-002 y repítelo (2 capturas → prueba multi-tenant) |
| 5 | Compra y datos de pago | "Quiero 2 arroz" → "sí" → muestra el pedido registrado con el Yape 975929943 |
| 6 | Pago con captura | Adjunta (📎) una captura de Yape con el monto correcto → confirmación de venta |
| 7 | Comprobante inválido | Adjunta una foto cualquiera o una captura con monto menor → el bot pide otro; al segundo se escala |
| 8 | Traspaso a asesor | Botón "👤 Hablar con un asesor" → el bot confirma. En otra pestaña `/asesor`: el caso en la bandeja |
| 9 | El asesor responde | En `/asesor` escribe una respuesta; en `/chat` aparece con el rótulo "Asesor". Luego "Devolver al bot" |
| 10 | Datos en Supabase | Table Editor de `pedidos`, `ventas`, `casos_escalados` y `cola_fallidos` con los registros creados |
| 11 | Trazabilidad nueva | LangSmith (proyecto farro-mendez-ipa): una traza con los nodos `saludo`, `catalogo` o `pedir_asesor` + el dashboard |
| 12 | Gestión del catálogo | Terminal: `python catalogo.py listar --mk BODEGA-002` y `python catalogo.py importar productos_ejemplo.csv` |
| 13 | Aislamiento por tenant | Navegador: `/api/inventario?minimarket_id=BODEGA-002` y luego `…=FARRO-001` (listas distintas) |
| 14 | Arquitectura de 5 capas | Insertar `docs/arquitectura_componentes.png` |
| 15 | Despliegue en AWS | Insertar `docs/despliegue_aws.png` |

Para el video usa el guion del PROMPT 3 (sección C). Graba la pantalla con `/chat` a la izquierda y `/asesor` a la derecha.

---

# PARTE C — Correcciones a lo que ya tiene el informe

1. **Numeración repetida:** hay dos "3.1" (Estado tipado y Tabla de grados), dos "5." (Deep Agents y Prompts) y dos "6." (Escalado y Las 4 capas). Renumera de corrido.
2. **Tabla de grados desactualizada.** Con el código actual el grafo tiene 8 nodos y 15 aristas. Reemplaza la tabla del orquestador por esta:

| Nodo | In-degree | Out-degree | Rol |
|---|---|---|---|
| START | 0 | 1 | Entrada |
| validar_entrada | 1 | 5 | Clasificador (saludo, catálogo, asesor, intención LCEL) |
| agente | 2 | 3 | Orquestador con 9 tools |
| herramientas | 1 | 1 | ToolNode |
| registrar_fallido | 1 | 1 | Caso A |
| derivar_humano | 1 | 1 | Caso B |
| saludo | 1 | 1 | Bienvenida del minimarket |
| catalogo | 1 | 1 | Lista productos del minimarket |
| pedir_asesor | 1 | 1 | Cliente pide una persona |
| END | 6 | 0 | Fin del ciclo |

3. **Sección 6.1 (Roadmap):** las filas "Columna minimarket_id en Supabase", "Filtrado SQL" y "Onboarding" ya están **Implementadas**; el texto "planificado como siguiente iteración" ya no es cierto.
4. **Sección 3.2:** dice "dos StateGraph"; también existe el subagente de **Pagos**. Menciona los tres grafos.
5. **Tablas con "8 tools" y "4 nodos":** ahora son 9 tools y 8 nodos.
6. **Tabla 1.2 de stack:** "Twilio WhatsApp Cloud API" mezcla dos productos; la Cloud API es de Meta. Escribe "Twilio WhatsApp API".
7. **Capturas de la sección 4 (LangSmith):** son del 02/11/2026 con la versión anterior. La captura de arranque muestra el error `Connect call failed … 5432` (la BD local antigua), y la traza de ejemplo muestra que el bot respondió "no tenemos balanzas en stock" cuando en realidad falló la conexión. Sirven como evidencia histórica, pero conviene agregar capturas nuevas (Fig. 11) y explicar ese fallo como una limitación detectada.
8. **Estilo:** quita el doble punto ".." al final de 1.1 y unifica los encabezados (algunos están como texto normal y otros como "Título 3").
9. **Título de las iteraciones:** tu pauta dice "Interación"; en el informe usa "Iteración".
