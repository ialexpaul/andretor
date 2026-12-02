"""Siembra minimarkets y productos de ejemplo en Supabase (idempotente: upsert).

Uso:  python seed_productos.py
No modifica P001-P004 existentes. Requiere SUPABASE_URL y SUPABASE_SECRET_KEY en .env
y haber ejecutado supabase_multimarket_migration.sql.
"""
from app.database import supabase_client as sb

MINIMARKETS = [
    {"minimarket_id": "FARRO-001", "nombre": "FARRO MENDEZ CORPORATION S.A.C.", "ruc": "20601234567",
     "direccion": "Av. España 123, Trujillo", "telefono_admin": "999888777", "activo": True},
    {"minimarket_id": "BODEGA-002", "nombre": "Bodega San Martín", "ruc": "20607654321",
     "direccion": "Jr. Pizarro 456, Trujillo", "telefono_admin": "988777666", "activo": True},
]

# (codigo, nombre, precio S/, stock)
FARRO = [
    ("P010", "Arroz Costeño Extra 5kg", 24.90, 60),
    ("P011", "Azúcar Rubia Cartavio 1kg", 4.80, 120),
    ("P012", "Aceite Primor Vegetal 1L", 11.50, 80),
    ("P013", "Leche Gloria Evaporada 400g", 4.30, 200),
    ("P014", "Fideos Don Vittorio Spaghetti 500g", 3.90, 150),
    ("P015", "Atún Florida en Aceite 170g", 6.20, 90),
    ("P016", "Huevos Pardos x30", 17.00, 40),
    ("P017", "Pan de Molde Bimbo Grande", 8.90, 35),
    ("P018", "Gaseosa Inca Kola 2L", 9.50, 70),
    ("P019", "Agua San Luis 625ml", 1.80, 240),
    ("P020", "Detergente Bolívar 800g", 12.90, 55),
    ("P021", "Papel Higiénico Elite x4", 6.50, 100),
    ("P022", "Jabón Protex 110g", 3.20, 85),
    ("P023", "Galletas Soda Field x6", 3.50, 130),
    ("P024", "Café Altomayo Instantáneo 50g", 13.80, 25),
    ("P025", "Lentejas Costeño 500g", 5.40, 0),
]
BODEGA = [
    ("B001", "Arroz Faraón Superior 1kg", 4.90, 100),
    ("B002", "Azúcar Blanca Paramonga 1kg", 4.60, 90),
    ("B003", "Aceite Cocinero 1L", 10.90, 60),
    ("B004", "Leche Laive Entera 1L", 5.80, 75),
    ("B005", "Yogurt Gloria Fresa 1L", 7.50, 30),
    ("B006", "Cerveza Pilsen Callao 630ml", 6.00, 144),
    ("B007", "Chocolate Sublime 30g", 1.50, 200),
    ("B008", "Lejía Clorox 1L", 4.20, 45),
    ("B009", "Harina Blanca Flor 1kg", 4.10, 0),
    ("B010", "Sal Emsal Yodada 1kg", 1.90, 110),
]

def filas(lote, mk):
    return [{"codigo": c, "nombre": n, "precio": p, "stock": s, "minimarket_id": mk} for c, n, p, s in lote]

if __name__ == "__main__":
    sb.table("minimarkets").upsert(MINIMARKETS, on_conflict="minimarket_id").execute()
    productos = filas(FARRO, "FARRO-001") + filas(BODEGA, "BODEGA-002")
    sb.table("inventario").upsert(productos, on_conflict="codigo").execute()
    print(f"OK: {len(MINIMARKETS)} minimarkets y {len(productos)} productos sembrados.")
