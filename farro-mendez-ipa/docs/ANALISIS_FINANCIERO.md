# Costos — Análisis financiero de la Plataforma IPA

**TCO, ROI, Retorno (periodo de recuperación) y VAN**

FARRO MENDEZ CORPORATION S.A.C. · Plataforma IPA multi-minimarket · Despliegue propuesto en AWS, región us-east-1 (N. Virginia)

---

## 1. Objetivo y alcance

Este análisis responde una pregunta de decisión: **¿se justifica económicamente invertir en la Plataforma IPA y desplegarla en la nube?** Para responderla se documentan cuatro indicadores, cada uno en su propia sección:

| Indicador | Sección | Qué responde | Criterio de decisión |
|---|---|---|---|
| **TCO** (costo total de propiedad) | 4 | ¿Cuánto cuesta tener y operar la solución? | Menor es mejor, a igual funcionalidad |
| **ROI** (retorno de la inversión) | 6 | ¿Cuánto se gana por cada sol invertido? | ROI mayor a 0 % |
| **Retorno** (periodo de recuperación) | 7 | ¿En cuántos meses se recupera lo invertido? | Menor al horizonte de 36 meses |
| **VAN** (valor actual neto) | 8 | ¿Cuánto valor genera la inversión, considerando el valor del dinero en el tiempo? | VAN mayor a 0 |

Se evalúan dos modelos: **(A) un solo minimarket** (el caso del cliente actual) y **(B) plataforma para varios minimarkets** (modelo SaaS), que es el escalado que el proyecto implementa con el campo `minimarket_id`. Todas las cifras son **referenciales**: se apoyan en datos medidos del proyecto, en precios de lista de AWS y en supuestos declarados en la sección 3. Los montos están en soles (S/) salvo que se indique US$.

## 2. Resumen de resultados

Los cuatro indicadores para los escenarios principales (horizonte de 3 años, tasa de 12 %, inversión inicial de S/ 8,000):

| Escenario | TCO mensual | TCO a 3 años | ROI a 3 años | Retorno | VAN |
|---|---|---|---|---|---|
| 1 minimarket, variante económica | S/ 193 | S/ 14,962 | −124 % | No se recupera | −S/ 9,563 |
| 1 minimarket, variante completa | S/ 451 | S/ 24,243 | −240 % | No se recupera | −S/ 16,993 |
| Plataforma de 5 minimarkets, económica | S/ 322 | S/ 19,585 | +93 % | 18.7 meses | +S/ 4,341 |
| Plataforma de 10 minimarkets, económica | S/ 482 | S/ 25,363 | +358 % | 7.9 meses | +S/ 21,332 |
| Plataforma de 6 minimarkets, completa | S/ 612 | S/ 30,021 | +30 % | 27.7 meses | +S/ 309 |
| Plataforma de 10 minimarkets, completa | S/ 740 | S/ 34,644 | +242 % | 10.5 meses | +S/ 13,902 |

**Conclusión en una línea:** con un solo minimarket de 45 pedidos al mes la inversión no se recupera; como plataforma multi-minimarket sí, desde 4 minimarkets en la variante económica y desde 6 en la completa.

## 3. Metodología y supuestos

**3.1 Horizonte y tasa.** Se usa un horizonte de **3 años** (36 meses), plazo razonable para una solución cuyo stack (modelos de lenguaje y servicios en la nube) cambia con rapidez. Los flujos se descuentan a una tasa de **12 % anual**, que representa el costo de oportunidad del capital de una pequeña empresa. No se considera valor residual.

**3.2 Supuestos y justificación.**

| Supuesto | Valor | Justificación | Origen |
|---|---|---|---|
| Pedidos por minimarket | 45 al mes | Punto medio del rango observado (40 a 50) | Diagnóstico AS-IS |
| Costo horario del vendedor | S/ 9.05 | Remuneración base del rol | Diagnóstico AS-IS |
| Trabajo efectivo por caso | 16.30 min | Tiempo activo real, sin esperas | Diagnóstico AS-IS |
| Reprocesos | 35 % | Pedidos que se rehacen por errores | Diagnóstico AS-IS |
| Tiempo TO-BE por caso | 30 s | Meta del diseño del proceso | Meta (no medida de punta a punta) |
| Revisión humana en TO-BE | 10 % de los casos × 10 min | Casos que escalan a un asesor | Supuesto prudente |
| Costo del modelo de lenguaje | US$ 0.0012 por traza | Promedio de 16 trazas reales | Medido en LangSmith |
| Turnos por pedido | 10 | Conversación típica: consulta, compra y pago | Supuesto |
| Tipo de cambio | S/ 3.75 por US$ | Convierte los costos en dólares | Supuesto |
| Tasa de descuento | 12 % anual | Costo de oportunidad de una pyme | Supuesto (validar con el docente) |
| Inversión inicial | S/ 8,000 | 320 horas de desarrollo (4 integrantes × 80 h) a S/ 25 por hora | Costo de oportunidad, no es un desembolso |
| Precio del servicio | S/ 150 por minimarket al mes | Precio comercial supuesto; se analiza su sensibilidad | Supuesto |
| Ventas recuperadas | S/ 90 al mes | 4.5 pedidos adicionales × ticket S/ 80 × margen 25 % | Supuesto (solo escenario B1) |
| Precios de AWS | Lista de us-east-1 | Consultada el 01/12/2026 | Fuente oficial |

**3.3 Inversión inicial.** Es el esfuerzo de desarrollo: 320 horas valorizadas a S/ 25 por hora, es decir **S/ 8,000**. Es un costo de oportunidad (el tiempo del equipo), no un pago a terceros. Se incluye porque una evaluación financiera debe reflejar el costo real de construir la solución, y porque condiciona el periodo de recuperación. No incluye mantenimiento posterior, soporte ni comercialización.

**3.4 Escenarios.**

- **A1 y A2 — un solo minimarket** (45 pedidos al mes). A1: solo ahorro de mano de obra. A2: ahorro más ventas recuperadas (S/ 90 al mes).
- **B — plataforma SaaS** con N minimarkets que pagan S/ 150 al mes cada uno. Costo variable por minimarket: **S/ 32.1 al mes** (Gemini más Twilio). Costos fijos compartidos (infraestructura y Supabase): **S/ 161 al mes** en la variante económica y **S/ 419 al mes** en la completa.

## 4. TCO — Costo total de propiedad

### 4.1 Definición y justificación

El TCO es la suma de **todos** los costos de tener y operar la solución durante su vida útil: infraestructura, licencias, mensajería y modelo de lenguaje, más la inversión inicial. Se usa porque comparar solo el precio de la infraestructura subestima el costo real: en esta solución la base de datos, WhatsApp y el modelo de lenguaje no son parte de AWS pero son indispensables.

**Fórmula:** TCO a n meses = Inversión inicial + (costo mensual × n).

### 4.2 Variante completa en AWS (us-east-1)

| Servicio | Precio unitario | Consumo supuesto | Mensual US$ | Anual US$ | Fuente |
|---|---|---|---|---|---|
| ECS Fargate | US$ 0.04048 por vCPU-hora y US$ 0.004445 por GB-hora | 0.5 vCPU, 1 GB, 730 h | 18.02 | 216.24 | Lista AWS |
| Application Load Balancer | US$ 0.0225 por hora y US$ 0.008 por LCU-hora | 1 balanceador, 1 LCU | 22.27 | 267.18 | Lista AWS |
| NAT Gateway | US$ 0.045 por hora y US$ 0.045 por GB | 1 NAT, 2 GB | 32.94 | 395.28 | Documentación AWS |
| AWS WAF | US$ 5 por ACL, US$ 1 por regla, US$ 0.60 por millón de solicitudes | 1 ACL, 3 reglas | 8.03 | 96.36 | Lista AWS |
| Route 53 | US$ 0.50 por zona alojada | 1 zona | 1.00 | 12.00 | Referencial |
| Secrets Manager | US$ 0.40 por secreto | 5 secretos | 2.00 | 24.00 | Lista AWS |
| CloudWatch | US$ 0.50 por GB ingerido | 2 GB y 3 alarmas | 2.00 | 24.00 | Lista AWS |
| ECR | US$ 0.10 por GB-mes | 5 GB | 0.50 | 6.00 | Lista AWS |
| **Subtotal AWS** | | | **86.76** | **1,041.06** | |
| Supabase Pro | US$ 25 al mes | 1 proyecto | 25.00 | 300.00 | Referencial |
| Twilio WhatsApp | ≈ US$ 0.005 por mensaje | ≈ 900 mensajes | 8.00 | 96.00 | Supuesto |
| Google Gemini API | US$ 0.0012 por traza | 45 pedidos × 10 turnos | 0.56 | 6.72 | Medido |
| **TCO mensual** | | | **120.32** | **1,443.78** | |

Equivalente: **S/ 451 al mes y S/ 5,414 al año** (a S/ 3.75 por US$).

### 4.3 Variante económica (servidor pequeño con Docker)

| Componente | Mensual US$ | Anual US$ |
|---|---|---|
| Servidor t4g.small con Docker (referencial) | 12.26 | 147.17 |
| Disco de 20 GB | 1.60 | 19.20 |
| Dirección IPv4 pública | 3.65 | 43.80 |
| ECR | 0.50 | 6.00 |
| **Subtotal infraestructura** | **18.01** | **216.17** |
| Supabase Pro + Twilio + Gemini | 33.56 | 402.72 |
| **TCO mensual** | **51.57** | **618.87** |

Equivalente: **S/ 193 al mes y S/ 2,321 al año**.

### 4.4 TCO a 3 años, con la inversión inicial (un minimarket)

| Variante | Costo operativo a 36 meses | Inversión inicial | **TCO a 3 años** |
|---|---|---|---|
| Completa | S/ 16,243 | S/ 8,000 | **S/ 24,243** |
| Económica | S/ 6,962 | S/ 8,000 | **S/ 14,962** |

### 4.5 TCO de la plataforma (varios minimarkets)

El TCO mensual de la plataforma es el costo fijo más el costo variable de cada minimarket: **TCO mensual = fijo + N × S/ 32.1**.

| Variante | N | TCO mensual | TCO anual | TCO a 3 años (con inversión) | TCO por minimarket al mes |
|---|---|---|---|---|---|
| Económica | 5 | S/ 322 | S/ 3,862 | S/ 19,585 | S/ 64 |
| Económica | 10 | S/ 482 | S/ 5,788 | S/ 25,363 | S/ 48 |
| Completa | 6 | S/ 612 | S/ 7,340 | S/ 30,021 | S/ 102 |
| Completa | 10 | S/ 740 | S/ 8,881 | S/ 34,644 | S/ 74 |

**Lectura:** el costo por minimarket baja a medida que se suman clientes, porque la infraestructura es compartida. Esa economía de escala es la base del caso de negocio.

### 4.6 Justificación de las decisiones de diseño

- **ECS Fargate:** evita administrar servidores y escala sin cambios de código. Se dimensiona en 0.5 vCPU y 1 GB porque la API pasa casi todo su tiempo esperando respuestas externas (Gemini, Supabase), no calculando.
- **Application Load Balancer y WAF:** dan terminación TLS, un único punto de entrada y filtrado de tráfico malicioso; habilitan la seguridad de un webhook público.
- **NAT Gateway:** permite que la API, en subred privada, llame a Gemini, Supabase y Twilio sin exponerse. Es el componente más caro (38 % del subtotal AWS) y por eso existe la variante económica.
- **Secrets Manager:** guarda las claves fuera del código, lo que cumple el principio de seguridad del proyecto.
- **Supabase Pro en lugar del plan gratuito:** el plan gratuito pausa el proyecto tras días sin uso, algo que ya ocurrió durante el desarrollo y que dejaría al bot fuera de servicio.

## 5. Beneficios (base para ROI, Retorno y VAN)

### 5.1 Ahorro de mano de obra (un minimarket)

| Concepto | Cálculo | Resultado |
|---|---|---|
| Costo AS-IS por caso (trabajo efectivo) | 16.30 min ÷ 60 × S/ 9.05 | S/ 2.4586 |
| Costo AS-IS con 35 % de reprocesos | S/ 2.4586 × 1.35 | S/ 3.3191 |
| Costo AS-IS mensual | S/ 3.3191 × 45 | **S/ 149.36** |
| Costo TO-BE por caso | 0.5 min ÷ 60 × S/ 9.05 | S/ 0.0754 |
| Costo TO-BE mensual | S/ 0.0754 × 45 | S/ 3.39 |
| Revisión humana de escalamientos | 45 × 10 % × 10 min ÷ 60 × S/ 9.05 | S/ 6.79 |
| **Ahorro mensual** | 149.36 − 3.39 − 6.79 | **S/ 139.18** |
| **Ahorro anual** | 139.18 × 12 | **S/ 1,670** |

### 5.2 Beneficios no monetizados

No entran en los indicadores, pero son parte del valor: el tiempo de respuesta pasa de **1.56 horas a segundos** (latencia por turno medida en LangSmith: mediana de 5.0 s y percentil 99 de 15.0 s); la atención es continua; se eliminan errores de transcripción y duplicados gracias a la validación y a la clave de idempotencia; y cada decisión queda trazada.

### 5.3 Margen en el modelo de plataforma

Cada minimarket genera S/ 150 al mes y cuesta S/ 32.1 en costos variables, es decir **S/ 117.9 de contribución**. El margen mensual de la plataforma es: **N × 117.9 − costo fijo**.

## 6. ROI — Retorno de la inversión

### 6.1 Definición y justificación

El ROI mide cuánta ganancia neta se obtiene por cada sol invertido durante el horizonte. Se incluye porque es el indicador más usado para comunicar la rentabilidad. Su limitación es que **no considera el valor del dinero en el tiempo**, por eso se complementa con el VAN.

**Fórmula:** ROI a 3 años = (3 × F − I₀) ÷ I₀

donde F es el flujo neto anual (beneficios menos costos de operación, ×12) e I₀ la inversión inicial (S/ 8,000).

### 6.2 Cálculo — un solo minimarket

| Variante | Escenario | Neto al mes | F (neto al año) | Cálculo | **ROI** |
|---|---|---|---|---|---|
| Económica | A1: solo mano de obra | −S/ 54.2 | −S/ 651 | (3 × −651 − 8,000) ÷ 8,000 | **−124 %** |
| Económica | A2: + ventas recuperadas | +S/ 35.8 | +S/ 429 | (3 × 429 − 8,000) ÷ 8,000 | **−84 %** |
| Completa | A1: solo mano de obra | −S/ 312.0 | −S/ 3,744 | (3 × −3,744 − 8,000) ÷ 8,000 | **−240 %** |
| Completa | A2: + ventas recuperadas | −S/ 222.0 | −S/ 2,664 | (3 × −2,664 − 8,000) ÷ 8,000 | **−200 %** |

### 6.3 Cálculo — plataforma de varios minimarkets

Ejemplo (económica, N = 5): margen = 5 × 117.9 − 161.3 = S/ 428.2 al mes; F = 428.2 × 12 = S/ 5,138; **ROI = (3 × 5,138 − 8,000) ÷ 8,000 = +93 %**.

| Variante | N | Margen al mes | F (neto al año) | **ROI a 3 años** |
|---|---|---|---|---|
| Económica | 2 | S/ 74 | S/ 894 | −66 % |
| Económica | 3 | S/ 192 | S/ 2,309 | −13 % |
| Económica | 4 | S/ 310 | S/ 3,724 | +40 % |
| Económica | 5 | S/ 428 | S/ 5,138 | +93 % |
| Económica | 10 | S/ 1,018 | S/ 12,212 | +358 % |
| Económica | 20 | S/ 2,197 | S/ 26,360 | +889 % |
| Completa | 5 | S/ 170 | S/ 2,045 | −23 % |
| Completa | 6 | S/ 288 | S/ 3,460 | +30 % |
| Completa | 10 | S/ 760 | S/ 9,119 | +242 % |
| Completa | 20 | S/ 1,939 | S/ 23,267 | +773 % |

### 6.4 Interpretación

Con un solo minimarket el ROI es negativo en todos los escenarios: **no se recupera la inversión**. Como plataforma, el ROI pasa a ser positivo desde 4 minimarkets (económica) y desde 6 (completa), y crece rápido porque cada minimarket adicional aporta casi todo su ingreso como margen.

## 7. Retorno — Periodo de recuperación (payback)

### 7.1 Definición y justificación

El periodo de recuperación indica **en cuántos meses el margen acumulado iguala la inversión inicial**. Se usa porque una pyme necesita saber cuándo recupera su dinero, no solo si lo recupera. Se calcula en su forma simple (sin descontar) y se compara contra el horizonte de 36 meses.

**Fórmula:** Retorno (meses) = Inversión inicial ÷ margen mensual

### 7.2 Cálculo — un solo minimarket

El margen mensual es negativo o casi nulo, por lo que la inversión no se recupera dentro del horizonte:

| Variante | Escenario | Margen mensual | Retorno |
|---|---|---|---|
| Económica | A1 | −S/ 54.2 | No se recupera |
| Económica | A2 | +S/ 35.8 | 8,000 ÷ 35.8 = 224 meses (fuera del horizonte) |
| Completa | A1 y A2 | negativo | No se recupera |

### 7.3 Cálculo — plataforma de varios minimarkets

Ejemplo (económica, N = 5): **Retorno = 8,000 ÷ 428.2 = 18.7 meses**.

| Variante | N | Margen al mes | **Retorno (meses)** |
|---|---|---|---|
| Económica | 2 | S/ 74 | 107.4 |
| Económica | 3 | S/ 192 | 41.6 |
| Económica | 4 | S/ 310 | 25.8 |
| Económica | 5 | S/ 428 | 18.7 |
| Económica | 10 | S/ 1,018 | 7.9 |
| Económica | 20 | S/ 2,197 | 3.6 |
| Completa | 5 | S/ 170 | 46.9 |
| Completa | 6 | S/ 288 | 27.7 |
| Completa | 10 | S/ 760 | 10.5 |
| Completa | 20 | S/ 1,939 | 4.1 |

### 7.4 Puntos de equilibrio

| Variante | Cubre los costos mensuales | Recupera la inversión en 36 meses o menos |
|---|---|---|
| Económica | 1.4 minimarkets (2) | 3.3 minimarkets (4) |
| Completa | 3.6 minimarkets (4) | 5.4 minimarkets (6) |

### 7.5 Interpretación

La variante económica cubre sus costos con **2 minimarkets** y recupera la inversión dentro de 3 años con **4**; con 5 lo hace en 18.7 meses. La variante completa necesita **6** para recuperarla dentro del horizonte, porque su costo fijo es 2.6 veces mayor.

## 8. VAN — Valor actual neto

### 8.1 Definición y justificación

El VAN convierte los flujos futuros a su valor de hoy, descontándolos a la tasa de 12 %, y les resta la inversión. Es el indicador más completo porque **sí considera el valor del dinero en el tiempo**: un sol que se recibe en el año 3 vale menos que uno de hoy. La regla es: si el VAN es mayor a cero, la inversión crea valor.

**Fórmula:** VAN = −I₀ + F ÷ (1 + r) + F ÷ (1 + r)² + F ÷ (1 + r)³

Con r = 12 %, esto equivale a **VAN = −I₀ + F × 2.4018**, donde 2.4018 es el factor de anualidad a 3 años.

### 8.2 Cálculo paso a paso — dos ejemplos

**Plataforma económica con 5 minimarkets (F = S/ 5,138.4 al año):**

| Año | Flujo | Factor de descuento | Valor presente |
|---|---|---|---|
| 0 | −S/ 8,000.0 | 1.0000 | −S/ 8,000.0 |
| 1 | S/ 5,138.4 | 1 ÷ 1.12 = 0.8929 | S/ 4,587.8 |
| 2 | S/ 5,138.4 | 1 ÷ 1.2544 = 0.7972 | S/ 4,096.3 |
| 3 | S/ 5,138.4 | 1 ÷ 1.4049 = 0.7118 | S/ 3,657.4 |
| **VAN** | | | **+S/ 4,341.5** |

**Un solo minimarket, variante económica, solo mano de obra (F = −S/ 650.7 al año):**

| Año | Flujo | Valor presente |
|---|---|---|
| 0 | −S/ 8,000.0 | −S/ 8,000.0 |
| 1 | −S/ 650.7 | −S/ 581.0 |
| 2 | −S/ 650.7 | −S/ 518.7 |
| 3 | −S/ 650.7 | −S/ 463.1 |
| **VAN** | | **−S/ 9,562.8** |

### 8.3 Resultados

| Escenario | F (neto al año) | **VAN a 3 años** |
|---|---|---|
| 1 minimarket, económica, A1 | −S/ 651 | −S/ 9,563 |
| 1 minimarket, económica, A2 | +S/ 429 | −S/ 6,969 |
| 1 minimarket, completa, A1 | −S/ 3,744 | −S/ 16,993 |
| 1 minimarket, completa, A2 | −S/ 2,664 | −S/ 14,399 |
| Plataforma económica, N = 3 | S/ 2,309 | −S/ 2,455 |
| Plataforma económica, N = 4 | S/ 3,724 | +S/ 943 |
| Plataforma económica, N = 5 | S/ 5,138 | +S/ 4,341 |
| Plataforma económica, N = 10 | S/ 12,212 | +S/ 21,332 |
| Plataforma económica, N = 20 | S/ 26,360 | +S/ 55,313 |
| Plataforma completa, N = 5 | S/ 2,045 | −S/ 3,088 |
| Plataforma completa, N = 6 | S/ 3,460 | +S/ 309 |
| Plataforma completa, N = 10 | S/ 9,119 | +S/ 13,902 |
| Plataforma completa, N = 20 | S/ 23,267 | +S/ 47,883 |

**Punto donde el VAN es cero:** 3.7 minimarkets en la variante económica y 5.9 en la completa. Es decir, hacen falta **4** y **6** minimarkets respectivamente para que el VAN sea positivo.

### 8.4 Interpretación

El VAN es negativo para un solo minimarket (se destruye valor) y positivo a partir de 4 minimarkets en la variante económica. La diferencia con la variante completa (6 minimarkets) es el costo de la infraestructura de producción: balanceador, WAF, NAT y Fargate suman US$ 69 al mes más que el servidor económico.

## 9. Análisis de sensibilidad (variante económica)

**9.1 Precio por minimarket** (VAN a 3 años y retorno):

| Precio al mes | N = 3 | N = 5 | N = 10 |
|---|---|---|---|
| S/ 100 | −S/ 6,778 (189 meses) | −S/ 2,864 (44.9 meses) | +S/ 6,921 (15.5 meses) |
| S/ 150 | −S/ 2,455 (41.6 meses) | +S/ 4,341 (18.7 meses) | +S/ 21,332 (7.9 meses) |
| S/ 200 | +S/ 1,869 (23.4 meses) | +S/ 11,547 (11.8 meses) | +S/ 35,743 (5.3 meses) |

**9.2 Tasa de descuento** (VAN con precio de S/ 150):

| Tasa | N = 5 | N = 10 |
|---|---|---|
| 8 % | +S/ 5,242 | +S/ 23,472 |
| 12 % | +S/ 4,341 | +S/ 21,332 |
| 15 % | +S/ 3,732 | +S/ 19,884 |

**9.3 Tipo de cambio** (N = 5): a S/ 3.50 el VAN es +S/ 4,960; a S/ 3.75, +S/ 4,341; a S/ 4.00, +S/ 3,723.

**9.4 Lectura.** El signo del VAN no cambia con la tasa ni con el tipo de cambio en los rangos evaluados. Las variables que más pesan son el **número de minimarkets** y el **precio**: con 5 minimarkets la inversión es rentable a S/ 150 o más, pero no a S/ 100.

## 10. Interpretación integrada y recomendación

1. **Para un solo minimarket, la inversión no se justifica solo por el ahorro de personal.** Los cuatro indicadores lo confirman (ROI negativo, sin recuperación, VAN negativo). Cada caso cuesta apenas S/ 2.46 en trabajo efectivo, por lo que el beneficio no puede venir solo del ahorro. Su valor real está en la calidad del servicio y en las ventas que hoy se pierden por esperar horas, que aquí se modelaron con un supuesto y conviene **medir**.
2. **El caso de negocio se sostiene como plataforma multi-minimarket.** La arquitectura ya está preparada: un mismo despliegue atiende varios minimarkets mediante `minimarket_id`, y el costo marginal de cada uno (S/ 32 al mes) es pequeño frente al precio.
3. **Despliegue por etapas.** Comenzar con la **variante económica**: cubre sus costos con 2 minimarkets y tiene VAN positivo desde 4. Migrar a la **variante completa** cuando haya **6 o más minimarkets** o cuando los requisitos de seguridad y disponibilidad lo exijan.
4. **Decisiones pendientes:** fijar el precio del servicio y medir el beneficio de ventas recuperadas.

## 11. Limitaciones y riesgos de la estimación

- Los beneficios dependen de **supuestos comerciales** (precio, cantidad de minimarkets, ventas recuperadas) que aún no están validados con clientes reales.
- **No se incluyen:** costos de soporte, mantenimiento, ventas y marketing de la plataforma; impuestos (IGV); inflación; abandono de clientes; ni el costo del asesor humano que cada minimarket debe tener para los casos escalados.
- El tiempo TO-BE de 30 s por caso es una **meta**, no una medición de punta a punta; la latencia medida es por turno de conversación.
- Algunos precios son **referenciales** (Route 53, Supabase, servidor de la variante económica) y Twilio es un supuesto; deben validarse con la calculadora de precios de AWS y las páginas de cada proveedor. Los precios cambian.
- La integración con **WhatsApp real no está validada en producción** (la cuenta de prueba de Twilio expiró); el costo de mensajería es una estimación.
- El **estado en memoria** (memoria del bot y casos del asesor) obliga a una sola tarea; escalar a varias réplicas requiere agregar Redis o PostgreSQL, un costo no incluido arriba.

## 12. Conclusión

La Plataforma IPA resuelve un problema operativo real (ciclo de 1.56 horas, 35 % de reprocesos, eficiencia de 17.5 %), pero **para un único minimarket de 45 pedidos mensuales su costo de operación supera el ahorro de mano de obra**: ROI negativo, sin periodo de recuperación y VAN negativo. La inversión se justifica como **plataforma multi-minimarket**. En la variante económica, con **4 minimarkets** el VAN es positivo (+S/ 943), con **5** el ROI es +93 % y la inversión se recupera en 18.7 meses (VAN +S/ 4,341), y con **10** el ROI es +358 % y el retorno 7.9 meses (VAN +S/ 21,332). La recomendación es desplegar primero la variante económica y evolucionar a la completa al superar los 6 minimarkets, validando antes los precios referenciales y el precio de venta del servicio.

## 13. Fuentes

- AWS Price List (lista de precios oficial, región us-east-1), consultada el 01/12/2026: pricing.us-east-1.amazonaws.com. Fargate, Application Load Balancer, AWS WAF, Secrets Manager, ECR y CloudWatch.
- Documentación de precios de Amazon VPC (NAT Gateway): docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-pricing.html
- LangSmith, proyecto farro-mendez-ipa, 02/11/2026: 16 trazas (costo medio US$ 0.0012, latencia mediana 5.0 s).
- Diagnóstico AS-IS del proceso, FARRO MENDEZ CORPORATION S.A.C. (tiempo de ciclo, trabajo efectivo, reprocesos y costo horario).
