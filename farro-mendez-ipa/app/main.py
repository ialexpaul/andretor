"""Aplicación Principal FastAPI, Webhooks de WhatsApp y Endpoints HITL.

FARRO MENDEZ CORPORATION S.A.C. — Automatización Inteligente de Procesos (IPA)
Arquitectura 100% Agéntica impulsada por LangChain Core, LangGraph, LangServe/FastAPI y LangSmith.
"""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, Any, List, Optional
import asyncio
import json
from fastapi import FastAPI, Request, Response, Query, HTTPException, status, BackgroundTasks
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from fastapi.responses import PlainTextResponse, JSONResponse, FileResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.database import init_db, supabase_client
from app.schemas.whatsapp import extraer_mensaje_normalizado, extraer_mensaje_twilio, MensajeWhatsAppNormalizado
from app.schemas.contrato_entrada import validar_payload_contrato, ContratoEntrada
from app.services.inventario_service import seed_catalogo_si_vacio, listar_catalogo, consultar_producto
from app.services.pedido_service import registrar_pedido_con_idempotencia
from app.services.venta_service import registrar_venta_y_actualizar_stock
from app.services.cola_fallidos_service import registrar_en_cola_fallidos
from app.flows.agentic_flow import procesar_flujo_agentico, grafo_agente, texto_de_contenido
from app.services.vector_service import (
    indexar_catalogo_vectorial,
    buscar_producto_semantico,
    verificar_indice_vectorial,
)
from app.utils.logger import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Ciclo de vida de la aplicación: inicialización de catálogo y observabilidad."""
    logger.info("Iniciando servicio IPA de FARRO MENDEZ CORPORATION S.A.C. (100% Agéntico)...")
    logger.info(f"LangSmith Tracing: {settings.LANGCHAIN_TRACING_V2} | Proyecto: {settings.LANGCHAIN_PROJECT}")
    # Verificar conexión a Supabase
    try:
        await init_db()
    except Exception as exc:
        logger.warning(f"Aviso durante init_db: {exc}")
    # Sembrar catálogo si la tabla inventario está vacía
    try:
        await seed_catalogo_si_vacio()
    except Exception as exc:
        logger.warning(f"Aviso durante la conexión inicial a la base de datos: {exc}")
    # Indexar catálogo en pgvector (RAG semántico)
    try:
        catalogo = await listar_catalogo()
        if catalogo:
            n = await indexar_catalogo_vectorial(catalogo)
            logger.info(f"[VECTOR] Catálogo indexado en pgvector: {n} productos.")
    except Exception as exc:
        logger.warning(f"[VECTOR] Aviso durante indexación vectorial: {exc}")
    yield
    logger.info("Deteniendo servicio IPA.")


app = FastAPI(
    title="FARRO MENDEZ CORPORATION S.A.C. — IPA Platform",
    description=(
        "Plataforma de Automatización Inteligente de Pedidos por WhatsApp.\n"
        "Arquitectura 100% Agéntica (LangChain Core + LangGraph StateGraph + LangSmith Tracing)."
    ),
    version="2.0.0",
    lifespan=lifespan,
)


@app.get("/", tags=["General"])
async def root():
    """Ruta raíz informativa de la plataforma IPA."""
    return {
        "empresa": "FARRO MENDEZ CORPORATION S.A.C.",
        "sistema": "Automatización Inteligente de Procesos (IPA)",
        "arquitectura": "100% Agéntica (LangGraph StateGraph + LCEL + LangSmith)",
        "estado": "operativo",
        "chat_url": "/chat",
        "docs_url": "/docs"
    }


@app.get("/health", tags=["General"])
async def health_check():
    """Verificación de salud del sistema y observabilidad LangSmith."""
    return {
        "status": "healthy",
        "arquitectura": "100% Agéntica",
        "gemini_model": settings.GEMINI_MODEL,
        "langsmith_tracing": settings.LANGCHAIN_TRACING_V2,
        "langsmith_project": settings.LANGCHAIN_PROJECT
    }


# =====================================================================
# 1. WEBHOOK WHATSAPP CLOUD API (Capa de Percepción y Actuador)
# =====================================================================

@app.get("/webhook", tags=["WhatsApp Webhook"])
async def verificar_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
):
    """Verificación GET requerida por Meta for Developers para validar el Webhook."""
    logger.info(f"Petición de verificación de webhook recibida: mode={hub_mode}")

    if hub_mode == "subscribe" and hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN:
        logger.info("Webhook verificado exitosamente por token de Meta.")
        return PlainTextResponse(content=hub_challenge, status_code=status.HTTP_200_OK)

    logger.warning("Fallo en la verificación del Webhook: token inválido o modo no soportado.")
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Token de verificación inválido")


async def _procesar_en_segundo_plano(msg: MensajeWhatsAppNormalizado, minimarket_id: str) -> None:
    """Ejecuta el agente fuera del ciclo HTTP del webhook.

    Twilio descarta la petición si no recibe respuesta en ~15 s y la reintenta,
    lo que duplicaría pedidos. El agente (varias llamadas a Gemini) puede tardar
    más, así que el webhook responde de inmediato y la respuesta al cliente
    sale por la API REST de Twilio al terminar el procesamiento.
    """
    try:
        await procesar_flujo_agentico(msg, minimarket_id=minimarket_id)
    except Exception as exc:
        logger.error(f"[WEBHOOK BG] Error procesando mensaje de {msg.telefono}: {exc}")


@app.post("/webhook", tags=["WhatsApp Webhook"])
async def recibir_mensaje_webhook(request: Request, background_tasks: BackgroundTasks):
    """Recepción POST de mensajes — soporta Meta Cloud API (JSON) y Twilio (form-data).

    Detecta automáticamente el proveedor según el Content-Type:
      - application/json              → Meta WhatsApp Cloud API
      - application/x-www-form-urlencoded → Twilio WhatsApp
    """
    content_type = request.headers.get("content-type", "")
    proveedor = settings.WHATSAPP_PROVIDER.lower()
    msg = None

    # ── Twilio: form-data ──────────────────────────────────
    if proveedor == "twilio" or "form" in content_type:
        try:
            form = await request.form()
            form_dict = dict(form)
            logger.debug(f"[TWILIO] Form-data recibido: {form_dict}")
            msg = extraer_mensaje_twilio(form_dict)
        except Exception as exc:
            logger.error(f"[TWILIO] Error al parsear form-data: {exc}")
            raise HTTPException(status_code=400, detail="Form-data Twilio inválido")

    # ── Meta: JSON ─────────────────────────────────────────
    else:
        try:
            payload = await request.json()
            logger.debug(f"[META] JSON recibido: {payload}")
            msg = extraer_mensaje_normalizado(payload)
        except Exception:
            raise HTTPException(status_code=400, detail="Payload JSON inválido")

    if not msg or not msg.telefono:
        return JSONResponse(
            content={"status": "ignored", "reason": "no_actionable_message"},
            status_code=status.HTTP_200_OK
        )

    logger.info(f"[{msg.proveedor.upper()}] Mensaje de {msg.telefono}: '{msg.texto}' (tipo: {msg.tipo})")

    # Resolver minimarket_id a partir del número de destino del webhook
    # Twilio: msg.phone_number_id = número "To" (ej: "+14155238886")
    # Meta:   msg.phone_number_id = phone_number_id del metadata
    minimarket_id = settings.resolver_minimarket_id(msg.phone_number_id or "")
    logger.info(f"[WEBHOOK] Minimarket resuelto: '{minimarket_id}' para phone_number_id='{msg.phone_number_id}'")

    # Twilio: responder ya (TwiML vacío) y procesar en segundo plano; la respuesta
    # al cliente se envía por la API REST de Twilio (ver whatsapp_service).
    if msg.proveedor == "twilio":
        background_tasks.add_task(_procesar_en_segundo_plano, msg, minimarket_id)
        from fastapi.responses import Response as FastResponse
        return FastResponse(
            content='<?xml version="1.0" encoding="UTF-8"?><Response></Response>',
            media_type="application/xml",
            status_code=200
        )

    # Meta Cloud API: ejecución en el Orquestador Agéntico (LangGraph StateGraph)
    resultado = await procesar_flujo_agentico(msg, minimarket_id=minimarket_id)
    return JSONResponse(
        content={"status": "processed", "mode": "agentic", "result": resultado},
        status_code=status.HTTP_200_OK
    )


# =====================================================================
# 2. ENDPOINT HUMAN-IN-THE-LOOP (HITL) - LANGGRAPH RESUME
# =====================================================================

@app.post("/api/hitl/resumir", tags=["Human-in-the-Loop (HITL)"])
async def resumir_sesion_hitl(
    telefono: str = Query(..., description="Número de teléfono del cliente (thread_id)"),
    aprobado: bool = Query(True, description="True para aprobar ejecución de herramientas; False para rechazar"),
    comentario: str = Query("", description="Comentario o justificación humana en caso de rechazo")
):
    """Reanuda una sesión LangGraph pausada por HITL (interrupt_before=['herramientas']).
    
    Permite que un supervisor humano audite la decisión de tool-calling antes de
    su ejecución o rechace la acción inyectando un mensaje de corrección.
    """
    config = {"configurable": {"thread_id": telefono}}
    estado_actual = grafo_agente.get_state(config)

    if not estado_actual or not estado_actual.values:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No se encontró sesión activa en el checkpointer para el teléfono {telefono}"
        )

    if not estado_actual.next:
        return {
            "status": "sin_interrupcion",
            "telefono": telefono,
            "mensaje": "La sesión no se encuentra en un punto de interrupción pendiente"
        }

    logger.info(f"[HITL] Reanudando sesión thread_id={telefono}. Aprobado: {aprobado}")

    if aprobado:
        # Reanudar sin modificaciones: el agente ejecuta las herramientas pendientes
        resultado = await grafo_agente.ainvoke(None, config=config)
    else:
        # Rechazar acción: inyectar mensaje correctivo del supervisor humano
        from langchain_core.messages import HumanMessage
        mensaje_rechazo = HumanMessage(
            content=f"HITL_SUPERVISOR_RECHAZO: Acción rechazada por el supervisor humano. Motivo: {comentario or 'Operación no autorizada'}"
        )
        resultado = await grafo_agente.ainvoke({"messages": [mensaje_rechazo]}, config=config)

    mensajes_salida = resultado.get("messages", [])
    ultimo_texto = texto_de_contenido(mensajes_salida[-1].content) if mensajes_salida else ""

    return {
        "status": "reanudado",
        "thread_id": telefono,
        "aprobado": aprobado,
        "proximo_paso": list(grafo_agente.get_state(config).next),
        "respuesta_generada": ultimo_texto,
        "resultado": str(resultado)
    }


@app.get("/api/hitl/estado", tags=["Human-in-the-Loop (HITL)"])
async def consultar_estado_hitl(
    telefono: str = Query(..., description="Número de teléfono del cliente (thread_id)")
):
    """Inspecciona el estado de la sesión almacenado en el Checkpointer de LangGraph."""
    config = {"configurable": {"thread_id": telefono}}
    estado = grafo_agente.get_state(config)

    if not estado or not estado.values:
        return {"thread_id": telefono, "existe": False, "mensaje": "Sin estado registrado"}

    mensajes = estado.values.get("messages", [])
    ultimos = [
        {
            "tipo": type(m).__name__,
            "content": getattr(m, "content", ""),
            "tool_calls": getattr(m, "tool_calls", None)
        }
        for m in mensajes[-5:]
    ]

    return {
        "thread_id": telefono,
        "existe": True,
        "proximos_nodos": list(estado.next),
        "esta_interrumpido": len(estado.next) > 0,
        "fase": estado.values.get("fase"),
        "pedido_id_activo": estado.values.get("pedido_id_activo"),
        "intentos_comprobante": estado.values.get("intentos_comprobante"),
        "ultimos_mensajes": ultimos
    }


# =====================================================================
# 3. ENDPOINTS DE PROCESO Y CONTRATO DE ENTRADA (LABORATORIO 02)
# =====================================================================

@app.post("/api/proceso/solicitud", tags=["Proceso BPMN / Lab 2"])
async def procesar_solicitud_contrato(request: Request):
    """Endpoint oficial para procesar solicitudes sujetas al Contrato de Datos de Entrada (Lab 2).

    Valida el contrato estricto:
    - Si falla la validación: responde HTTP 400 y registra en rpa_cola_fallidos con la carga original.
    - Si accion == 'consulta': verifica stock en tiempo real y retorna HTTP 200.
    - Si accion == 'compra': aplica validación de idempotencia SHA-256. Devuelve HTTP 201 (nuevo) o 200 (existente sin duplicar).
    - Si accion == 'pago': valida longitud >= 6 caracteres, registra venta y descuenta stock (HTTP 200).
    """
    try:
        payload = await request.json()
    except Exception:
        await registrar_en_cola_fallidos(
            telefono="DESCONOCIDO",
            mensaje_original="Payload JSON malformado",
            motivo="JSON Decode Error",
            carga_original=None
        )
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"error": "Payload JSON malformado", "codigo": 400}
        )

    # Validar contra el contrato de entrada
    es_valido, contrato, motivo_error = validar_payload_contrato(payload)

    if not es_valido or not contrato:
        telefono_cliente = str(payload.get("cliente") or payload.get("telefono") or "DESCONOCIDO")
        await registrar_en_cola_fallidos(
            telefono=telefono_cliente,
            mensaje_original=str(payload),
            motivo=f"Violación de Contrato: {motivo_error}",
            carga_original=payload
        )
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={
                "error": "Solicitud no cumple el Contrato de Datos de Entrada",
                "motivo": motivo_error,
                "codigo": 400,
                "registrado_en_cola_fallidos": True
            }
        )

    # 1. ACCIÓN: CONSULTA
    if contrato.accion == "consulta":
        prod = await consultar_producto(contrato.producto)
        if not prod or prod.get("stock", 0) <= 0:
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={
                    "status": "sin_stock",
                    "mensaje": f"No hay stock disponible para el producto '{contrato.producto}'",
                    "disponible": False
                }
            )
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={
                "status": "disponible",
                "disponible": True,
                "producto_id": prod.get("codigo"),
                "nombre":      prod.get("nombre"),
                "precio":      float(prod.get("precio", 0)),
                "stock":       int(prod.get("stock", 0)),
                "mensaje":     f"Stock disponible: {prod.get('nombre')} a S/ {float(prod.get('precio', 0)):.2f} ({prod.get('stock')} unidades)"
            }
        )

    # 2. ACCIÓN: COMPRA
    elif contrato.accion == "compra":
        if contrato.decision == "no":
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={"status": "compra_rechazada", "mensaje": "Compra cancelada por decisión del cliente"}
            )

        prod = await consultar_producto(contrato.producto)
        if not prod or prod.get("stock", 0) < contrato.cantidad:
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={
                    "status": "stock_insuficiente",
                    "mensaje": (
                        f"Stock insuficiente para {contrato.producto}. "
                        f"Solicitado: {contrato.cantidad}, Disponible: {prod.get('stock', 0) if prod else 0}"
                    )
                }
            )

        # Inserción con idempotencia estricta SHA-256
        pedido, fue_insertado = await registrar_pedido_con_idempotencia(
            telefono=contrato.cliente,
            producto_id=prod.get("codigo"),
            producto_nombre=prod.get("nombre"),
            cantidad=contrato.cantidad,
            precio_unitario=prod.get("precio"),
            accion="compra"
        )

        status_http = status.HTTP_201_CREATED if fue_insertado else status.HTTP_200_OK
        return JSONResponse(
            status_code=status_http,
            content={
                "status":          "registrado" if fue_insertado else "pedido_existente",
                "idempotente":     not fue_insertado,
                "pedido_id":       pedido.get("pedido_id"),
                "monto_total":     float(pedido.get("total", 0)),
                "idempotency_key": pedido.get("idempotency_key"),
                "metodos_pago":    ["Yape", "Plin", "Transferencia BCP"]
            }
        )

    # 3. ACCIÓN: PAGO
    elif contrato.accion == "pago":
        comprobante_limpio = (contrato.comprobante or "").strip()
        if len(comprobante_limpio) < 6:
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={
                    "status":            "comprobante_invalido",
                    "mensaje":           "Comprobante inválido: debe contener al menos 6 caracteres alfanuméricos.",
                    "requiere_reintento": True
                }
            )

        try:
            import asyncio
            # Buscar el pedido en Supabase
            res_ped = await asyncio.to_thread(
                lambda: supabase_client.table("pedidos")
                .select("*")
                .eq("pedido_id", contrato.pedido_id)
                .limit(1)
                .execute()
            )
            if not res_ped.data:
                await registrar_en_cola_fallidos(
                    telefono="DESCONOCIDO",
                    mensaje_original=str(payload),
                    motivo=f"Pedido ID {contrato.pedido_id} inexistente",
                    carga_original=payload
                )
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"error": f"Pedido ID '{contrato.pedido_id}' no existe en el sistema", "codigo": 400}
                )

            ped = res_ped.data[0]
            venta, stock_nuevo = await registrar_venta_y_actualizar_stock(
                pedido_id=ped.get("pedido_id"),
                telefono=ped.get("telefono"),
                monto=ped.get("total"),
                operacion=comprobante_limpio
            )

            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={
                    "status":          "venta_confirmada",
                    "venta_id":        venta.get("venta_id"),
                    "pedido_id":       ped.get("pedido_id"),
                    "monto":           float(venta.get("monto", 0)),
                    "stock_actualizado": stock_nuevo,
                    "mensaje":         f"Pago confirmado y venta registrada exitosamente. ID Venta: {venta.get('venta_id')}"
                }
            )
        except Exception as exc:
            logger.error(f"Error procesando pago de contrato: {exc}")
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"error": f"Error interno al concretar venta: {str(exc)}"}
            )


# =====================================================================
# 4. ENDPOINTS DE PRUEBA Y TESTING LOCAL
# =====================================================================

@app.post("/api/test/message", tags=["Testing Local"])
async def simular_mensaje_cliente(
    telefono: str = Query("51987654321", description="Número de teléfono simulado"),
    texto: str = Query("Quiero 2 balanzas analiticas", description="Texto del mensaje"),
    tipo: str = Query("text", description="text, image o document"),
    media_id: str = Query(None, description="media_id de comprobante simulado"),
    auto_resume_hitl: bool = Query(True, description="Si es False, se pausa en HITL para probar la revisión humana")
):
    """Permite probar el flujo agéntico autónomo (LangGraph + Gemini) de forma directa.
    
    Permite validar la pausa en el punto HITL si auto_resume_hitl=False.
    """
    msg = MensajeWhatsAppNormalizado(
        telefono=telefono,
        texto=texto,
        tipo=tipo,
        media_id=media_id,
        message_id="TEST-MSG-001",
        phone_number_id="TEST-PHONE-ID"
    )

    res = await procesar_flujo_agentico(msg, auto_resume_hitl=auto_resume_hitl)
    return {"modo": "agentic", "mensaje_enviado": texto, "resultado": res}


# =====================================================================
# 4b. INTERFAZ DE CHAT (SIMULACIÓN SIN TWILIO)
# =====================================================================

class ChatRequest(BaseModel):
    """Mensaje enviado desde la interfaz web de chat."""
    telefono: str = Field(..., min_length=3, max_length=30, description="Identificador de la sesión (thread_id)")
    texto: str = Field("", max_length=1000, description="Mensaje del cliente (puede ir vacío si adjunta imagen)")
    imagen_b64: Optional[str] = Field(None, max_length=8_000_000, description="Captura del comprobante (base64 o data-URL, JPG/PNG/WEBP, máx. 5 MB)")
    minimarket_id: Optional[str] = Field(None, description="Minimarket activo; por defecto el configurado")
    job_id: Optional[str] = Field(None, max_length=64, description="Id del mensaje (modo asíncrono)")


@app.get("/chat", include_in_schema=False)
async def pagina_chat():
    """Sirve la interfaz web de chat estilo ChatGPT/WhatsApp."""
    return FileResponse(Path(__file__).parent / "static" / "chat.html")


@app.post("/api/chat", tags=["Chat Web (simulación)"])
async def chat_web(req: ChatRequest):
    """Conversa con el agente desde la web, sin Twilio (modo síncrono).

    Ejecuta el mismo StateGraph que el webhook de WhatsApp. El envío saliente
    queda simulado (phone_number_id='TEST-PHONE-ID'): la respuesta vuelve en el JSON.
    La interfaz web usa el modo asíncrono (/api/chat/enviar + /api/chat/resultado).
    """
    return await _chat_core(req)


# Trabajos de chat asíncronos: evitan mantener abierta una conexión HTTP durante
# los 10–40 s que puede tardar el agente (algunos navegadores/antivirus la cortan).
_JOBS: Dict[str, Dict[str, Any]] = {}
_JOBS_MAX = 200


async def _ejecutar_job(job_id: str, req: "ChatRequest") -> None:
    try:
        _JOBS[job_id].update(estado="listo", resultado=await _chat_core(req))
    except Exception as exc:
        logger.error(f"[CHAT JOB {job_id}] Error: {exc}")
        _JOBS[job_id].update(estado="error", detalle=str(exc))


@app.post("/api/chat/enviar", tags=["Chat Web (simulación)"])
async def chat_enviar(req: ChatRequest):
    """Encola el mensaje y responde al instante con un job_id (idempotente por job_id)."""
    job_id = (req.job_id or "").strip()
    if not job_id:
        raise HTTPException(status_code=400, detail="job_id requerido")
    if job_id not in _JOBS:
        if len(_JOBS) >= _JOBS_MAX:
            for viejo in list(_JOBS)[: _JOBS_MAX // 2]:
                _JOBS.pop(viejo, None)
        _JOBS[job_id] = {"estado": "procesando"}
        _JOBS[job_id]["tarea"] = asyncio.create_task(_ejecutar_job(job_id, req))
    return {"job_id": job_id, "estado": _JOBS[job_id]["estado"]}


@app.get("/api/chat/resultado/{job_id}", tags=["Chat Web (simulación)"])
async def chat_resultado(job_id: str):
    """Consulta el estado de un mensaje enviado con /api/chat/enviar."""
    job = _JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job no encontrado")
    return {k: v for k, v in job.items() if k != "tarea"}


async def _chat_core(req: "ChatRequest") -> Dict[str, Any]:
    if not req.texto.strip() and not req.imagen_b64:
        raise HTTPException(status_code=400, detail="Envía un texto o una imagen.")
    if req.imagen_b64:
        from app.services.comprobante_vision import decodificar
        try:
            decodificar(req.imagen_b64)   # valida formato y tamaño antes de gastar LLM
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Imagen inválida: {exc}")
    msg = MensajeWhatsAppNormalizado(
        telefono=req.telefono.strip(),
        texto=req.texto.strip(),
        tipo="image" if req.imagen_b64 else "text",
        imagen_b64=req.imagen_b64,
        message_id="WEB-CHAT",
        phone_number_id="TEST-PHONE-ID",
    )
    res = await procesar_flujo_agentico(msg, minimarket_id=req.minimarket_id)
    return {
        "respuesta": res.get("respuesta", ""),
        "fase": res.get("fase"),
        "status": res.get("status"),
        "minimarket_id": req.minimarket_id or settings.DEFAULT_MINIMARKET_ID,
        "traza": _extraer_traza(req.telefono.strip(), res.get("fase")),
    }


def _extraer_traza(telefono: str, fase: Optional[str]) -> List[Dict[str, str]]:
    """Pasos del último turno: qué subagente/herramienta se invocó y con qué.

    Lee el historial del checkpointer de LangGraph (mensajes posteriores al
    último HumanMessage) para mostrar la trazabilidad en la interfaz.
    """
    try:
        estado = grafo_agente.get_state({"configurable": {"thread_id": telefono}})
        msgs = estado.values.get("messages", []) if estado and estado.values else []
    except Exception:
        return []
    inicio = max((i for i, m in enumerate(msgs) if isinstance(m, HumanMessage)), default=-1)
    pasos: List[Dict[str, str]] = []
    for m in msgs[inicio + 1:]:
        if isinstance(m, AIMessage):
            for c in (m.tool_calls or []):
                args = json.dumps(c.get("args", {}), ensure_ascii=False)
                pasos.append({"tipo": "llamada", "nombre": c.get("name", ""), "detalle": args[:200]})
        elif isinstance(m, ToolMessage):
            pasos.append({"tipo": "resultado", "nombre": m.name or "", "detalle": texto_de_contenido(m.content)[:240]})
    if fase == "escalado":
        pasos.append({"tipo": "escalamiento", "nombre": "derivar_a_humano", "detalle": "Caso registrado en casos_escalados"})
    return pasos


# =====================================================================
# 4c. PANEL DEL ASESOR HUMANO (traspaso bot → persona en el mismo chat)
# =====================================================================
from app.services import handoff
from app.services.whatsapp_service import enviar_mensaje


def _autorizar_asesor(request: Request) -> None:
    """Token si está configurado; si no, solo conexiones desde localhost. ASESOR_ABIERTO lo desactiva (demos)."""
    if settings.ASESOR_ABIERTO:
        return
    if settings.ASESOR_TOKEN:
        if request.headers.get("x-asesor-token", "") != settings.ASESOR_TOKEN:
            raise HTTPException(status_code=401, detail="Token de asesor inválido")
    else:
        # Un túnel/proxy (ngrok, etc.) hace que todo llegue como 127.0.0.1: si hay cabeceras
        # de reenvío, NO se considera local.
        via_proxy = any(h in request.headers for h in ("x-forwarded-for", "x-forwarded-host", "forwarded"))
        local = (request.client.host if request.client else "") in ("127.0.0.1", "::1", "localhost", "testclient")
        if via_proxy or not local:
            raise HTTPException(status_code=403, detail="Define ASESOR_TOKEN en el .env para usar el panel de forma remota")


class AsesorMensaje(BaseModel):
    telefono: str = Field(..., min_length=3, max_length=30)
    texto: str = Field(..., min_length=1, max_length=1000)


class AsesorCaso(BaseModel):
    telefono: str = Field(..., min_length=3, max_length=30)


@app.get("/asesor", include_in_schema=False)
async def pagina_asesor():
    """Bandeja del asesor: ve los casos escalados y responde al cliente."""
    return FileResponse(Path(__file__).parent / "static" / "asesor.html")


@app.get("/api/asesor/casos", tags=["Asesor humano"])
async def asesor_listar(request: Request, todos: bool = False):
    _autorizar_asesor(request)
    return handoff.listar(solo_abiertos=not todos)


@app.get("/api/asesor/casos/{telefono}", tags=["Asesor humano"])
async def asesor_caso(telefono: str, request: Request):
    _autorizar_asesor(request)
    caso = handoff.obtener(telefono, marcar_leido=True)
    if not caso:
        raise HTTPException(status_code=404, detail="Caso no encontrado")
    return caso


@app.post("/api/asesor/responder", tags=["Asesor humano"])
async def asesor_responder(req: AsesorMensaje, request: Request):
    """El asesor escribe al cliente: llega por WhatsApp real o al chat web de simulación."""
    _autorizar_asesor(request)
    caso = handoff.obtener(req.telefono)
    if not caso or caso["estado"] != "abierto":
        raise HTTPException(status_code=404, detail="No hay un caso abierto para ese cliente")
    msg = handoff.agregar(req.telefono, "asesor", req.texto.strip())
    enviado = await enviar_mensaje(telefono=req.telefono, texto=req.texto.strip(), phone_number_id=caso.get("phone_number_id"))
    return {"ok": True, "mensaje": msg, "enviado": enviado}


@app.post("/api/asesor/devolver-bot", tags=["Asesor humano"])
async def asesor_devolver_bot(req: AsesorCaso, request: Request):
    """Cierra el caso: el asistente vuelve a atender a ese cliente."""
    _autorizar_asesor(request)
    caso = handoff.obtener(req.telefono)
    if not caso or caso["estado"] != "abierto":
        raise HTTPException(status_code=404, detail="No hay un caso abierto para ese cliente")
    aviso = "Gracias por esperar 🙏 Nuestro asesor terminó de atenderte. Si necesitas algo más, aquí sigo para ayudarte."
    handoff.agregar(req.telefono, "sistema", aviso)
    handoff.cerrar(req.telefono)
    try:   # reinicia la fase del grafo para que el bot retome desde cero
        grafo_agente.update_state(
            {"configurable": {"thread_id": req.telefono}},
            {"fase": "consulta", "intentos_comprobante": 0},
            as_node="derivar_humano",
        )
    except Exception as exc:
        logger.warning(f"[HANDOFF] No se pudo reiniciar la fase del grafo: {exc}")
    await enviar_mensaje(telefono=req.telefono, texto=aviso, phone_number_id=caso.get("phone_number_id"))
    return {"ok": True}


@app.get("/api/chat/asesor", tags=["Chat Web (simulación)"])
async def chat_mensajes_asesor(telefono: str, desde: int = 0):
    """El chat web consulta si el asesor respondió (solo mensajes del asesor/sistema)."""
    return handoff.mensajes_para_cliente(telefono.strip(), desde)


# =====================================================================
# 5. ENDPOINTS DE AUDITORÍA Y GOBERNANZA
# =====================================================================

# ── Onboarding Multi-Minimarket ───────────────────────────────────────────────

@app.post("/api/minimarket/registro", tags=["Multi-Minimarket"])
async def registrar_minimarket(
    minimarket_id:   str = Query(...,  description="ID único del minimarket (ej: 'FARRO-001', 'MINIMARKET-002')"),
    nombre:          str = Query(...,  description="Razón social o nombre comercial del minimarket"),
    ruc:             str = Query("",   description="RUC del minimarket (opcional)"),
    direccion:       str = Query("",   description="Dirección del local (opcional)"),
    telefono_admin:  str = Query("",   description="Teléfono del administrador (opcional)"),
    whatsapp_number: str = Query("",   description="Número Twilio/Meta asignado a este minimarket (ej: '+17372508034')"),
):
    """Registra un nuevo minimarket en la plataforma IPA Multi-Minimarket.

    - Si el minimarket_id ya existe, actualiza sus datos (upsert idempotente).
    - Si se proporciona whatsapp_number, se recomienda agregarlo al MINIMARKET_PHONE_MAP del .env.
    - Requiere que la migración supabase_multimarket_migration.sql haya sido ejecutada.
    """
    from app.services.inventario_service import registrar_minimarket as _registrar_mk
    try:
        resultado = await _registrar_mk(
            minimarket_id=minimarket_id,
            nombre=nombre,
            ruc=ruc,
            direccion=direccion,
            telefono_admin=telefono_admin,
            whatsapp_number=whatsapp_number,
        )
        return {
            "status": "registrado",
            "minimarket": resultado,
            "siguiente_paso": (
                f"Agrega '{whatsapp_number}: {minimarket_id}' a MINIMARKET_PHONE_MAP en .env "
                "para que el webhook resuelva este minimarket automáticamente."
                if whatsapp_number else
                "Recuerda agregar el whatsapp_number para resolver el minimarket automáticamente."
            ),
        }
    except Exception as exc:
        logger.error(f"[MINIMARKET REGISTRO] Error: {exc}")
        raise HTTPException(
            status_code=500,
            detail=f"Error al registrar minimarket: {str(exc)}. "
                   "Asegúrate de haber ejecutado supabase_multimarket_migration.sql primero."
        )


@app.get("/api/minimarkets", tags=["Multi-Minimarket"])
async def listar_minimarkets():
    """Lista todos los minimarkets registrados en la plataforma IPA."""
    from app.services.inventario_service import listar_minimarkets as _listar_mks
    try:
        return await _listar_mks()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error al listar minimarkets: {str(exc)}")


@app.get("/api/inventario", tags=["Auditoría y Gestión"])
async def obtener_inventario(minimarket_id: str = Query("FARRO-001", description="Minimarket a consultar")):
    """Lista los productos en inventario y sus existencias actuales."""
    return await listar_catalogo(minimarket_id)


@app.get("/api/pedidos", tags=["Auditoría y Gestión"])
async def obtener_pedidos():
    """Lista todos los pedidos registrados en el sistema (últimos 50, más recientes primero)."""
    import asyncio
    res = await asyncio.to_thread(
        lambda: supabase_client.table("pedidos")
        .select("*")
        .order("creado_en", desc=True)
        .limit(50)
        .execute()
    )
    return res.data or []


@app.get("/api/ventas", tags=["Auditoría y Gestión"])
async def obtener_ventas():
    """Lista todas las ventas concretadas en el sistema (últimas 50, más recientes primero)."""
    import asyncio
    res = await asyncio.to_thread(
        lambda: supabase_client.table("ventas")
        .select("*")
        .order("creado_en", desc=True)
        .limit(50)
        .execute()
    )
    return res.data or []


@app.get("/api/cola-fallidos", tags=["Auditoría y Gestión"])
async def obtener_cola_fallidos():
    """Lista las incidencias registradas en la cola de fallidos (Capa de Gobernanza)."""
    import asyncio
    res = await asyncio.to_thread(
        lambda: supabase_client.table("cola_fallidos")
        .select("*")
        .order("creado_en", desc=True)
        .limit(50)
        .execute()
    )
    return res.data or []


@app.get("/api/casos-escalados", tags=["Auditoría y Gestión"])
async def obtener_casos_escalados():
    """Lista los casos derivados a asesores humanos (Capa de Gobernanza y HITL)."""
    import asyncio
    res = await asyncio.to_thread(
        lambda: supabase_client.table("casos_escalados")
        .select("*")
        .order("creado_en", desc=True)
        .limit(50)
        .execute()
    )
    return res.data or []


# =====================================================================
# 6. ENDPOINTS DE BASE DE DATOS VECTORIAL (pgvector + RAG)
# =====================================================================

@app.get("/api/vector/estado", tags=["Vector DB pgvector"])
async def estado_indice_vectorial():
    """Verifica el estado del indice vectorial en Supabase pgvector."""
    return await verificar_indice_vectorial()


@app.post("/api/vector/reindexar", tags=["Vector DB pgvector"])
async def reindexar_catalogo():
    """Re-indexa el catalogo de productos en pgvector con nuevos embeddings."""
    catalogo = await listar_catalogo()
    if not catalogo:
        return {"error": "Catalogo vacio, no hay productos que indexar"}
    n = await indexar_catalogo_vectorial(catalogo)
    return {"indexados": n, "mensaje": f"{n} productos vectorizados en Supabase pgvector"}


@app.get("/api/vector/buscar", tags=["Vector DB pgvector"])
async def buscar_semanticamente(
    consulta: str = Query(..., description="Texto libre de busqueda semantica"),
    k: int = Query(3, description="Numero maximo de resultados", ge=1, le=10),
):
    """Busqueda semantica de productos usando RAG sobre pgvector.

    Ejemplo: consulta=algo para pesar poca cantidad -> Balanza Analitica Digital.
    """
    resultados = await buscar_producto_semantico(consulta, k=k)
    return {
        "consulta": consulta,
        "resultados": resultados,
        "total": len(resultados),
        "metodo": "pgvector_cosine_similarity",
        "modelo_embeddings": "models/gemini-embedding-001",
    }
