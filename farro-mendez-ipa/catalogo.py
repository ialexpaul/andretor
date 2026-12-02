"""Gestión del catálogo desde la terminal (Supabase).

  python catalogo.py listar [--mk FARRO-001]
  python catalogo.py agregar P030 "Mantequilla Gloria 200g" 7.50 40 [--mk FARRO-001]
  python catalogo.py actualizar P030 [--precio 8.00] [--stock 60] [--nombre "..."]
  python catalogo.py sumar-stock P030 25          (suma o resta con negativo)
  python catalogo.py eliminar P030
  python catalogo.py importar productos.csv [--mk FARRO-001]   (upsert por código)
  python catalogo.py exportar salida.csv [--mk FARRO-001]

CSV: columnas codigo,nombre,precio,stock[,minimarket_id]
"""
import argparse
import csv
import sys

from app.database import supabase_client as sb

TBL = "inventario"


def _mk_existe(mk: str) -> None:
    if not sb.table("minimarkets").select("minimarket_id").eq("minimarket_id", mk).execute().data:
        sys.exit(f"El minimarket '{mk}' no existe. Créalo primero (tabla minimarkets).")


def listar(a):
    q = sb.table(TBL).select("*").order("codigo")
    if a.mk:
        q = q.eq("minimarket_id", a.mk)
    filas = q.execute().data
    print(f"{'CÓDIGO':<8}{'MINIMARKET':<12}{'PRECIO':>9}{'STOCK':>7}  NOMBRE")
    for r in filas:
        print(f"{r['codigo']:<8}{r.get('minimarket_id',''):<12}{float(r['precio']):>9.2f}{r['stock']:>7}  {r['nombre']}")
    print(f"-- {len(filas)} productos")


def agregar(a):
    _mk_existe(a.mk)
    fila = {"codigo": a.codigo.upper(), "nombre": a.nombre, "precio": a.precio, "stock": a.stock, "minimarket_id": a.mk}
    sb.table(TBL).upsert(fila, on_conflict="codigo").execute()
    print(f"OK: {fila['codigo']} guardado.")


def actualizar(a):
    cambios = {k: v for k, v in (("precio", a.precio), ("stock", a.stock), ("nombre", a.nombre)) if v is not None}
    if not cambios:
        sys.exit("Indica al menos --precio, --stock o --nombre.")
    r = sb.table(TBL).update(cambios).eq("codigo", a.codigo.upper()).execute()
    print(f"OK: {a.codigo.upper()} actualizado {cambios}" if r.data else f"No existe el código {a.codigo}.")


def sumar_stock(a):
    cod = a.codigo.upper()
    act = sb.table(TBL).select("stock").eq("codigo", cod).execute().data
    if not act:
        sys.exit(f"No existe el código {cod}.")
    nuevo = max(0, act[0]["stock"] + a.cantidad)
    sb.table(TBL).update({"stock": nuevo}).eq("codigo", cod).execute()
    print(f"OK: {cod} stock {act[0]['stock']} -> {nuevo}")


def eliminar(a):
    r = sb.table(TBL).delete().eq("codigo", a.codigo.upper()).execute()
    print("Eliminado." if r.data else "No existe ese código.")


def importar(a):
    filas = []
    with open(a.archivo, newline="", encoding="utf-8-sig") as f:
        for i, r in enumerate(csv.DictReader(f), start=2):
            try:
                filas.append({"codigo": r["codigo"].strip().upper(), "nombre": r["nombre"].strip(),
                              "precio": float(r["precio"]), "stock": int(r["stock"]),
                              "minimarket_id": (r.get("minimarket_id") or a.mk).strip()})
            except (KeyError, ValueError) as e:
                sys.exit(f"Fila {i} inválida ({e}). Nada se importó.")
    for mk in {f["minimarket_id"] for f in filas}:
        _mk_existe(mk)
    sb.table(TBL).upsert(filas, on_conflict="codigo").execute()
    print(f"OK: {len(filas)} productos importados/actualizados.")


def exportar(a):
    q = sb.table(TBL).select("codigo,nombre,precio,stock,minimarket_id").order("codigo")
    if a.mk:
        q = q.eq("minimarket_id", a.mk)
    filas = q.execute().data
    with open(a.archivo, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["codigo", "nombre", "precio", "stock", "minimarket_id"])
        w.writeheader()
        w.writerows(filas)
    print(f"OK: {len(filas)} productos exportados a {a.archivo}")


def main():
    p = argparse.ArgumentParser(description="Gestión de catálogo IPA")
    s = p.add_subparsers(dest="cmd", required=True)

    def sp(nombre, fn, mk=False):
        x = s.add_parser(nombre)
        x.set_defaults(fn=fn)
        if mk:
            x.add_argument("--mk", default=None)
        return x

    sp("listar", listar, True)
    x = sp("agregar", agregar)
    x.add_argument("codigo"); x.add_argument("nombre"); x.add_argument("precio", type=float)
    x.add_argument("stock", type=int); x.add_argument("--mk", default="FARRO-001")
    x = sp("actualizar", actualizar)
    x.add_argument("codigo"); x.add_argument("--precio", type=float)
    x.add_argument("--stock", type=int); x.add_argument("--nombre")
    x = sp("sumar-stock", sumar_stock)
    x.add_argument("codigo"); x.add_argument("cantidad", type=int)
    x = sp("eliminar", eliminar); x.add_argument("codigo")
    x = sp("importar", importar); x.add_argument("archivo"); x.add_argument("--mk", default="FARRO-001")
    x = sp("exportar", exportar, True); x.add_argument("archivo")

    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
