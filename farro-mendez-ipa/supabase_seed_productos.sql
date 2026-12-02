-- ============================================================
-- FARRO MENDEZ CORPORATION S.A.C. — Catálogo de productos (seed)
-- Pegar completo en Supabase > SQL Editor > Run.
-- Requisito: haber ejecutado supabase_schema.sql y supabase_multimarket_migration.sql
-- Idempotente: puede ejecutarse varias veces (actualiza precio/stock).
-- ============================================================

INSERT INTO minimarkets (minimarket_id, nombre, ruc, direccion, telefono_admin, activo) VALUES
    ('FARRO-001', 'FARRO MENDEZ CORPORATION S.A.C.', '20601234567', 'Av. España 123, Trujillo', '999888777', TRUE),
    ('BODEGA-002', 'Bodega San Martín', '20607654321', 'Jr. Pizarro 456, Trujillo', '988777666', TRUE)
ON CONFLICT (minimarket_id) DO UPDATE SET nombre = EXCLUDED.nombre, direccion = EXCLUDED.direccion;

INSERT INTO inventario (codigo, nombre, precio, stock, minimarket_id) VALUES
    ('P010', 'Arroz Costeño Extra 5kg', 24.90, 60, 'FARRO-001'),
    ('P011', 'Azúcar Rubia Cartavio 1kg', 4.80, 120, 'FARRO-001'),
    ('P012', 'Aceite Primor Vegetal 1L', 11.50, 80, 'FARRO-001'),
    ('P013', 'Leche Gloria Evaporada 400g', 4.30, 200, 'FARRO-001'),
    ('P014', 'Fideos Don Vittorio Spaghetti 500g', 3.90, 150, 'FARRO-001'),
    ('P015', 'Atún Florida en Aceite 170g', 6.20, 90, 'FARRO-001'),
    ('P016', 'Huevos Pardos x30', 17.00, 40, 'FARRO-001'),
    ('P017', 'Pan de Molde Bimbo Grande', 8.90, 35, 'FARRO-001'),
    ('P018', 'Gaseosa Inca Kola 2L', 9.50, 70, 'FARRO-001'),
    ('P019', 'Agua San Luis 625ml', 1.80, 240, 'FARRO-001'),
    ('P020', 'Detergente Bolívar 800g', 12.90, 55, 'FARRO-001'),
    ('P021', 'Papel Higiénico Elite x4', 6.50, 100, 'FARRO-001'),
    ('P022', 'Jabón Protex 110g', 3.20, 85, 'FARRO-001'),
    ('P023', 'Galletas Soda Field x6', 3.50, 130, 'FARRO-001'),
    ('P024', 'Café Altomayo Instantáneo 50g', 13.80, 25, 'FARRO-001'),
    ('P025', 'Lentejas Costeño 500g', 5.40, 0, 'FARRO-001'),
    ('B001', 'Arroz Faraón Superior 1kg', 4.90, 100, 'BODEGA-002'),
    ('B002', 'Azúcar Blanca Paramonga 1kg', 4.60, 90, 'BODEGA-002'),
    ('B003', 'Aceite Cocinero 1L', 10.90, 60, 'BODEGA-002'),
    ('B004', 'Leche Laive Entera 1L', 5.80, 75, 'BODEGA-002'),
    ('B005', 'Yogurt Gloria Fresa 1L', 7.50, 30, 'BODEGA-002'),
    ('B006', 'Cerveza Pilsen Callao 630ml', 6.00, 144, 'BODEGA-002'),
    ('B007', 'Chocolate Sublime 30g', 1.50, 200, 'BODEGA-002'),
    ('B008', 'Lejía Clorox 1L', 4.20, 45, 'BODEGA-002'),
    ('B009', 'Harina Blanca Flor 1kg', 4.10, 0, 'BODEGA-002'),
    ('B010', 'Sal Emsal Yodada 1kg', 1.90, 110, 'BODEGA-002')
ON CONFLICT (codigo) DO UPDATE SET
    nombre = EXCLUDED.nombre, precio = EXCLUDED.precio,
    stock = EXCLUDED.stock, minimarket_id = EXCLUDED.minimarket_id;

NOTIFY pgrst, 'reload schema';
