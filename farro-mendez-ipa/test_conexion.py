"""Diagnóstico de conexión a Supabase (sin imprimir claves).  Uso: python test_conexion.py"""
import socket
from urllib.parse import urlparse

from app.config import settings

host = urlparse(settings.SUPABASE_URL).hostname or ""
print(f"1) Host configurado: {host}")
try:
    print(f"   DNS OK -> {socket.gethostbyname(host)}")
except OSError as e:
    print(f"   [X] DNS falló ({e}). La URL del .env es incorrecta o el proyecto ya no existe.")
    raise SystemExit(1)

from app.database import supabase_client as sb

print("2) Leyendo tablas...")
for tabla in ("inventario", "minimarkets", "pedidos", "ventas"):
    try:
        n = len(sb.table(tabla).select("*").limit(1000).execute().data)
        print(f"   [OK] {tabla}: {n} filas")
    except Exception as e:
        print(f"   [X] {tabla}: {str(e)[:120]}")
