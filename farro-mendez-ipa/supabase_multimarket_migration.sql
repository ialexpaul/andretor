-- ============================================================
-- FARRO MENDEZ CORPORATION S.A.C. — IPA Platform
-- Migración Multi-Minimarket: columna minimarket_id en todas las tablas
--
-- INSTRUCCIONES:
--   Supabase Dashboard > SQL Editor > New Query > Pegar y ejecutar
-- ============================================================

-- ── 1. Tabla minimarkets (registro de empresas en la plataforma) ─────────────
CREATE TABLE IF NOT EXISTS minimarkets (
    minimarket_id   VARCHAR(50)     PRIMARY KEY,
    nombre          VARCHAR(200)    NOT NULL,
    ruc             VARCHAR(20),
    direccion       VARCHAR(300),
    telefono_admin  VARCHAR(30),
    whatsapp_number VARCHAR(30),    -- phone_number_id de Twilio/Meta asignado
    activo          BOOLEAN         NOT NULL DEFAULT TRUE,
    creado_en       TIMESTAMPTZ     NOT NULL DEFAULT NOW()
);

-- Insertar el minimarket base (FARRO MENDEZ CORPORATION S.A.C.)
INSERT INTO minimarkets (minimarket_id, nombre, ruc, activo)
VALUES ('FARRO-001', 'FARRO MENDEZ CORPORATION S.A.C.', '20601234567', TRUE)
ON CONFLICT (minimarket_id) DO NOTHING;

-- ── 2. Agregar minimarket_id a inventario ────────────────────────────────────
ALTER TABLE inventario
    ADD COLUMN IF NOT EXISTS minimarket_id VARCHAR(50) NOT NULL DEFAULT 'FARRO-001'
        REFERENCES minimarkets(minimarket_id) ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS idx_inventario_minimarket ON inventario (minimarket_id);

-- Actualizar los productos existentes al minimarket base
UPDATE inventario SET minimarket_id = 'FARRO-001' WHERE minimarket_id IS NULL OR minimarket_id = '';

-- ── 3. Agregar minimarket_id a pedidos ──────────────────────────────────────
ALTER TABLE pedidos
    ADD COLUMN IF NOT EXISTS minimarket_id VARCHAR(50) NOT NULL DEFAULT 'FARRO-001'
        REFERENCES minimarkets(minimarket_id) ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS idx_pedidos_minimarket ON pedidos (minimarket_id);

UPDATE pedidos SET minimarket_id = 'FARRO-001' WHERE minimarket_id IS NULL OR minimarket_id = '';

-- ── 4. Agregar minimarket_id a ventas ───────────────────────────────────────
ALTER TABLE ventas
    ADD COLUMN IF NOT EXISTS minimarket_id VARCHAR(50) NOT NULL DEFAULT 'FARRO-001'
        REFERENCES minimarkets(minimarket_id) ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS idx_ventas_minimarket ON ventas (minimarket_id);

UPDATE ventas SET minimarket_id = 'FARRO-001' WHERE minimarket_id IS NULL OR minimarket_id = '';

-- ── 5. Agregar minimarket_id a cola_fallidos ─────────────────────────────────
ALTER TABLE cola_fallidos
    ADD COLUMN IF NOT EXISTS minimarket_id VARCHAR(50) NOT NULL DEFAULT 'FARRO-001';

CREATE INDEX IF NOT EXISTS idx_cola_fallidos_minimarket ON cola_fallidos (minimarket_id);

-- ── 6. Agregar minimarket_id a casos_escalados ───────────────────────────────
ALTER TABLE casos_escalados
    ADD COLUMN IF NOT EXISTS minimarket_id VARCHAR(50) NOT NULL DEFAULT 'FARRO-001';

CREATE INDEX IF NOT EXISTS idx_casos_escalados_minimarket ON casos_escalados (minimarket_id);

-- ── 7. Actualizar la función match_productos para filtrar por minimarket ──────
--    La función original filtra por metadata JSONB.
--    Los embeddings ya guardan minimarket_id en metadata al indexar.
--    Esta versión es compatible con el filtro existente de LangChain:
--    filter = '{"minimarket_id": "FARRO-001"}'
--    (No requiere cambio — el filtro JSONB @> ya lo soporta)

-- ── 8. Vista de auditoría por minimarket (opcional pero útil) ─────────────────
CREATE OR REPLACE VIEW resumen_minimarket AS
SELECT
    m.minimarket_id,
    m.nombre                                            AS minimarket_nombre,
    COUNT(DISTINCT p.pedido_id)                         AS total_pedidos,
    COUNT(DISTINCT v.venta_id)                          AS total_ventas,
    COALESCE(SUM(v.monto), 0)                           AS ingresos_totales,
    COUNT(DISTINCT cf.id)                               AS total_fallidos,
    COUNT(DISTINCT ce.caso_id)                          AS total_escalados
FROM minimarkets m
LEFT JOIN pedidos        p  ON p.minimarket_id  = m.minimarket_id
LEFT JOIN ventas         v  ON v.minimarket_id  = m.minimarket_id
LEFT JOIN cola_fallidos  cf ON cf.minimarket_id = m.minimarket_id
LEFT JOIN casos_escalados ce ON ce.minimarket_id = m.minimarket_id
GROUP BY m.minimarket_id, m.nombre;

-- ============================================================
-- VERIFICACIÓN: ejecutar después de aplicar la migración
-- ============================================================
-- SELECT * FROM minimarkets;
-- SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'inventario';
-- SELECT * FROM resumen_minimarket;
