-- ============================================================
-- FARRO MENDEZ CORPORATION S.A.C. — IPA Platform
-- Schema SQL para Supabase (PostgreSQL)
-- Ejecutar en: Supabase Dashboard > SQL Editor > New Query
-- ============================================================

-- 1. Inventario de Productos (catálogo P001, P002, P003)
CREATE TABLE IF NOT EXISTS inventario (
    codigo      VARCHAR(50)     PRIMARY KEY,
    nombre      VARCHAR(200)    NOT NULL,
    precio      NUMERIC(10, 2)  NOT NULL,
    stock       INTEGER         NOT NULL DEFAULT 0
);

-- 2. Pedidos (intenciones de compra con idempotencia SHA-256)
CREATE TABLE IF NOT EXISTS pedidos (
    pedido_id        VARCHAR(50)     PRIMARY KEY,
    telefono         VARCHAR(30)     NOT NULL,
    producto_id      VARCHAR(50)     NOT NULL,
    producto_nombre  VARCHAR(200)    NOT NULL,
    cantidad         INTEGER         NOT NULL,
    precio_unitario  NUMERIC(10, 2)  NOT NULL,
    total            NUMERIC(10, 2)  NOT NULL,
    estado           VARCHAR(50)     NOT NULL DEFAULT 'Pendiente de pago',
    idempotency_key  VARCHAR(64)     NOT NULL UNIQUE,
    creado_en        TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_pedidos_telefono      ON pedidos (telefono);
CREATE INDEX IF NOT EXISTS idx_pedidos_idempotency   ON pedidos (idempotency_key);

-- 3. Ventas concretadas (pagos validados)
CREATE TABLE IF NOT EXISTS ventas (
    venta_id   VARCHAR(50)     PRIMARY KEY,
    pedido_id  VARCHAR(50)     NOT NULL REFERENCES pedidos(pedido_id) ON DELETE CASCADE,
    telefono   VARCHAR(30)     NOT NULL,
    monto      NUMERIC(10, 2)  NOT NULL,
    operacion  VARCHAR(100)    NOT NULL,
    estado     VARCHAR(50)     NOT NULL DEFAULT 'Pagado',
    creado_en  TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_ventas_pedido   ON ventas (pedido_id);
CREATE INDEX IF NOT EXISTS idx_ventas_telefono ON ventas (telefono);

-- 4. Cola de Fallidos (auditoría de errores y solicitudes inválidas)
CREATE TABLE IF NOT EXISTS cola_fallidos (
    id               SERIAL          PRIMARY KEY,
    telefono         VARCHAR(30)     NOT NULL,
    mensaje_original TEXT,
    motivo           VARCHAR(100)    NOT NULL,
    carga_original   JSONB,
    estado           VARCHAR(50)     NOT NULL DEFAULT 'pendiente',
    creado_en        TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_cola_fallidos_telefono ON cola_fallidos (telefono);

-- 5. Casos Escalados (derivaciones a agente humano — HITL)
CREATE TABLE IF NOT EXISTS casos_escalados (
    caso_id    VARCHAR(50)     PRIMARY KEY,
    telefono   VARCHAR(30)     NOT NULL,
    pedido_id  VARCHAR(50),
    motivo     VARCHAR(200)    NOT NULL,
    creado_en  TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_casos_escalados_telefono ON casos_escalados (telefono);

-- 6. Conversaciones (estado de sesión del agente LangGraph)
-- (Tabla opcional para persistir contexto entre sesiones)
CREATE TABLE IF NOT EXISTS conversaciones (
    id          SERIAL          PRIMARY KEY,
    telefono    VARCHAR(30)     NOT NULL UNIQUE,
    estado      VARCHAR(50)     NOT NULL DEFAULT 'activa',
    datos       JSONB,
    creado_en   TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    actualizado_en TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_conversaciones_telefono ON conversaciones (telefono);

-- ============================================================
-- Datos iniciales: Catálogo de productos
-- (Los inserta el sistema automáticamente al arrancar, pero
--  puedes hacerlo manualmente aquí también)
-- ============================================================
INSERT INTO inventario (codigo, nombre, precio, stock)
VALUES
    ('P001', 'Balanza Analítica Digital 200g/0.001g', 850.00, 15),
    ('P002', 'Balanza de Precisión 500g/0.01g',       320.00, 25),
    ('P003', 'Balanza de Plataforma 30kg/1g',          180.00, 10)
ON CONFLICT (codigo) DO NOTHING;

