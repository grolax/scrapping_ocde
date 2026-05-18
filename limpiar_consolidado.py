"""
Limpieza del CSV consolidado de noticias OCDE.

Lee:  datos_ocde_consolidado.csv  (en la misma carpeta)
Escribe: datos_ocde_limpio.csv    (en la misma carpeta)

Pasos:
  1. Eliminar filas sin fecha válida (YYYY-MM-DD)
  2. Eliminar artículos anteriores a 2004
  3. Eliminar títulos de páginas de paywall / error
  4. Eliminar filas sin URL válida
  5. Deduplicar por título normalizado
     (prioridad: La Tercera > Emol > BioBío > El Mostrador > CIPER)
  6. Agregar columnas derivadas:
     anio, mes, tiene_texto, menciona_ocde_titulo, largo_texto
"""

import csv
import re
import collections
from pathlib import Path

# ------------------------------------------------------------------ #
#  Rutas                                                               #
# ------------------------------------------------------------------ #

BASE_DIR   = Path(__file__).resolve().parent
INPUT_CSV  = BASE_DIR / "datos_ocde_consolidado.csv"
OUTPUT_CSV = BASE_DIR / "datos_ocde_limpio.csv"

# ------------------------------------------------------------------ #
#  Constantes                                                          #
# ------------------------------------------------------------------ #

TITULO_PLACEHOLDERS = {
    "[Sin título]", "Atención al Cliente", "Atención al cliente",
    "atencion al cliente", "Access Denied", "403 Forbidden",
    "Error", "Page Not Found", "404", "Login",
}

TEXTO_PLACEHOLDERS = {"[Contenido bloqueado]", "[Sin texto]", ""}

MEDIO_PRIORIDAD = {
    "La Tercera":  0,
    "Emol":        1,
    "BioBío":      2,
    "El Mostrador":3,
    "CIPER":       4,
}

AÑO_MINIMO = 2004

# ------------------------------------------------------------------ #
#  Helpers                                                             #
# ------------------------------------------------------------------ #

def titulo_norm(titulo: str) -> str:
    """Normaliza un título para comparación: minúsculas, sin puntuación."""
    t = titulo.lower().strip()
    t = re.sub(r"[^\w\s]", "", t)
    t = re.sub(r"\s+", " ", t)
    return t


def tiene_texto(row: dict) -> str:
    texto = row.get("texto_disponible", "").strip()
    return "si" if texto and texto not in TEXTO_PLACEHOLDERS and len(texto) > 20 else "no"


def menciona_ocde_titulo(row: dict) -> str:
    titulo = row.get("titulo", "").lower()
    return "si" if "ocde" in titulo or "oecd" in titulo else "no"


# ------------------------------------------------------------------ #
#  Pipeline                                                            #
# ------------------------------------------------------------------ #

def limpiar():
    log = {}

    # Leer
    with open(INPUT_CSV, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)

    log["01_original"] = len(rows)

    # 1. Sin fecha válida
    rows = [r for r in rows if re.match(r"\d{4}-\d{2}-\d{2}", r.get("fecha_publicacion", ""))]
    log["02_sin_fecha"] = len(rows)

    # 2. Anteriores al año mínimo
    rows = [r for r in rows if int(r["fecha_publicacion"][:4]) >= AÑO_MINIMO]
    log["03_pre_2004"] = len(rows)

    # 3. Títulos de paywall / error
    rows = [r for r in rows if r.get("titulo", "").strip() not in TITULO_PLACEHOLDERS]
    log["04_paywall_titulo"] = len(rows)

    # 4. Sin URL válida
    rows = [r for r in rows if r.get("url", "").strip().startswith("http")]
    log["05_sin_url"] = len(rows)

    # 5. Deduplicar por título normalizado
    #    Ordenar: fecha asc, luego prioridad de medio
    rows.sort(key=lambda r: (
        r["fecha_publicacion"],
        MEDIO_PRIORIDAD.get(r["medio"], 99),
    ))

    vistos = {}
    deduplicados = []
    for r in rows:
        key = titulo_norm(r.get("titulo", ""))
        if key and key not in vistos:
            vistos[key] = True
            deduplicados.append(r)

    rows = deduplicados
    log["06_deduplicados"] = len(rows)

    # 6. Columnas derivadas
    out_fields = fields + ["anio", "mes", "tiene_texto", "menciona_ocde_titulo", "largo_texto"]

    rows_out = []
    for r in rows:
        fecha = r.get("fecha_publicacion", "")
        texto = r.get("texto_disponible", "").strip()
        r_out = dict(r)
        r_out["anio"]                = fecha[:4] if len(fecha) >= 4 else ""
        r_out["mes"]                 = fecha[5:7] if len(fecha) >= 7 else ""
        r_out["tiene_texto"]         = tiene_texto(r)
        r_out["menciona_ocde_titulo"]= menciona_ocde_titulo(r)
        r_out["largo_texto"]         = str(len(texto)) if texto else "0"
        rows_out.append(r_out)

    # Escribir
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=out_fields)
        writer.writeheader()
        writer.writerows(rows_out)

    # Reporte
    etapas = [
        ("Original",                     "01_original"),
        ("Tras eliminar sin fecha",       "02_sin_fecha"),
        ("Tras eliminar pre-2004",        "03_pre_2004"),
        ("Tras eliminar títulos paywall", "04_paywall_titulo"),
        ("Tras eliminar sin URL",         "05_sin_url"),
        ("Tras deduplicar títulos",       "06_deduplicados"),
    ]

    print("=" * 55)
    print("  LIMPIEZA COMPLETADA")
    print("=" * 55)
    prev = None
    for label, key in etapas:
        n = log[key]
        diff = f"  (-{prev - n})" if prev is not None else ""
        print(f"  {label:<34} {n:>5}{diff}")
        prev = n

    print(f"\n  Columnas nuevas: anio, mes, tiene_texto,")
    print(f"                   menciona_ocde_titulo, largo_texto")

    print("\n=== Artículos por medio ===")
    for medio, count in sorted(collections.Counter(r["medio"] for r in rows_out).items()):
        print(f"  {medio}: {count}")

    fechas = [r["fecha_publicacion"] for r in rows_out]
    print(f"\n=== Rango de fechas ===")
    print(f"  Más antigua : {min(fechas)}")
    print(f"  Más reciente: {max(fechas)}")

    print(f"\n=== Tiene texto ===")
    for val, count in collections.Counter(r["tiene_texto"] for r in rows_out).items():
        print(f"  {val}: {count} ({count / len(rows_out) * 100:.1f}%)")

    print(f"\n=== Menciona OCDE en título ===")
    for val, count in collections.Counter(r["menciona_ocde_titulo"] for r in rows_out).items():
        print(f"  {val}: {count} ({count / len(rows_out) * 100:.1f}%)")

    print(f"\n  CSV limpio → {OUTPUT_CSV}")


# ------------------------------------------------------------------ #
#  Entrada                                                             #
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    limpiar()
