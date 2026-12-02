# Guía de demo — IPA FARRO MENDEZ

## 1. Qué colocar y dónde (archivo `.env`)

| Variable | Valor | Dónde se obtiene |
|---|---|---|
| `GEMINI_API_KEY` | tu key | https://aistudio.google.com/apikey |
| `GEMINI_MODEL` | `gemini-3.8-flash` (ver nota) | — |
| `WHATSAPP_PROVIDER` | `twilio` | — |
| `TWILIO_ACCOUNT_SID` | `AC...` | https://console.twilio.com (Dashboard) |
| `TWILIO_AUTH_TOKEN` | token | mismo Dashboard |
| `TWILIO_FROM_NUMBER` | `+14155238886` | número del Sandbox de WhatsApp |
| `SUPABASE_URL` / `SUPABASE_SECRET_KEY` | ya configuradas | Supabase > Project Settings > API |

> **Nota sobre el modelo:** cuentas nuevas de Google ya no pueden usar `gemini-2.5-flash`
> (error 404 "no longer available to new users"). Usa el modelo que funcione con tu key.
> **El servidor solo lee `.env` al arrancar: después de cambiarlo, reinícialo.**

## 2. Demo sin Twilio (chat web)

```powershell
.\iniciar.ps1
```
Abre http://localhost:8000/chat. Cada respuesta tiene un desplegable
**"Ver trazabilidad"** con los subagentes y herramientas que actuaron.

Guion sugerido: `Quiero 1 balanza de plataforma` → `SI` → `Yape operacion OPE123456`.
(No empieces con solo "Hola": el BPMN lo trata como solicitud inválida y lo deriva a un asesor.)

## 3. Demo con WhatsApp real (Twilio Sandbox, gratis)

1. `.\iniciar.ps1 -WhatsApp` — levanta el servidor y ngrok, y copia la URL del webhook.
2. Twilio Console → **Messaging → Try it out → Send a WhatsApp message → Sandbox settings**.
   En **"When a message comes in"** pega la URL (termina en `/webhook`), método **POST**, **Save**.
3. Desde tu celular, envía al número del sandbox el mensaje `join <palabras>` que Twilio te muestra
   (una sola vez por teléfono; vale 72 h).
4. Escribe `Quiero 1 balanza de plataforma`. El bot responde por WhatsApp.
5. Verás los registros en http://localhost:8000/api/pedidos y `/api/ventas`.

Requisito de ngrok (solo la primera vez): `ngrok config add-authtoken <TOKEN>` (https://dashboard.ngrok.com).

## 4. Qué mostrar al profesor

- **Subagentes:** panel "Ver trazabilidad" (Subagente de Inventario, Subagente de Pagos, validador, escalamiento).
- **Ventas:** `/api/ventas` y el stock que baja en el catálogo del chat.
- **Idempotencia:** repetir la misma compra devuelve el mismo `pedido_id`.
- **Escalamiento humano:** enviar dos comprobantes inválidos (menos de 6 caracteres) → `/api/casos-escalados`.
- **Observabilidad:** proyecto `farro-mendez-ipa` en https://smith.langchain.com (LangSmith).

## 5. Si algo falla

| Síntoma | Causa probable |
|---|---|
| "No hay conexión con el servidor" en el chat | servidor apagado → `.\iniciar.ps1` |
| Respuestas lentas (~40 s) o "No contamos con stock" para algo que existe | Gemini falla (cuota 429 o modelo no disponible); mira la ventana del servidor |
| WhatsApp no responde | URL de ngrok cambió (actualízala en Twilio), o no hiciste el `join` |
