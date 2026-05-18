#!/usr/bin/env python3
"""
Test de validación para ExtractorEmol.

Carga URLs ya descubiertas (urls_emol_ocde.txt o datos_emol_ocde.csv como fallback),
elige una muestra balanceada por dominio, corre el extractor sobre ~20 URLs,
e imprime una tabla de métricas para validar antes de procesar las miles.

Incluye smoke check final de ExtractorLatercera (regresión: garantizar que
no rompimos La Tercera).

Uso:
    python test_emol.py                # muestra de 20 URLs
    python test_emol.py 50             # muestra de 50 URLs
"""

import csv
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import List, Dict
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from emol.extractor_emol import ExtractorEmol, PAYWALL_TEXTO_BLOQUEADO


BASE_DIR = Path(__file__).resolve().parent
LATERCERA_DIR = ROOT_DIR / "latercera"


URLS_TXT = BASE_DIR / "urls_emol_ocde.txt"
URLS_CSV = BASE_DIR / "datos_emol_ocde.csv"
TEST_OUTPUT = BASE_DIR / "test_emol_datos.csv"


def cargar_urls() -> List[str]:
    """Carga URLs desde txt; si no existe o está vacío, lee la columna url del CSV."""
    if os.path.exists(URLS_TXT) and os.path.getsize(URLS_TXT) > 0:
        with open(URLS_TXT, encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]

    if os.path.exists(URLS_CSV):
        urls = []
        with open(URLS_CSV, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                u = row.get("url", "").strip()
                if u:
                    urls.append(u)
        return urls

        print(f"❌ No encontré {URLS_TXT} ni {URLS_CSV}. Corre primero: python emol/bot_emol.py")
        sys.exit(1)


def muestra_balanceada(urls: List[str], total: int) -> List[str]:
    """Toma muestra distribuida por dominio (incluye digital.elmercurio.com para validar skip)."""
    por_dominio: Dict[str, List[str]] = defaultdict(list)
    for u in urls:
        por_dominio[urlparse(u).netloc].append(u)

    dominios = sorted(por_dominio.keys())
    cuota = max(1, total // max(1, len(dominios)))

    seleccion: List[str] = []
    for dom in dominios:
        seleccion.extend(por_dominio[dom][:cuota])
    return seleccion[:total]


def cargar_csv(path: str) -> List[Dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def imprimir_tabla(filas: List[Dict[str, str]], muestra_total: int) -> None:
    """Estadísticas por dominio + sanity de fechas."""
    por_dom: Dict[str, Dict[str, int]] = defaultdict(lambda: {
        "n": 0, "titulo_ok": 0, "fecha_ok": 0, "autor_ok": 0, "paywall": 0,
    })

    for row in filas:
        dom = urlparse(row["url"]).netloc
        b = por_dom[dom]
        b["n"] += 1
        if row["titulo"] not in ("[Sin título]", "", "Atención al Cliente"):
            b["titulo_ok"] += 1
        if row["fecha_publicacion"] not in ("[Sin fecha]", ""):
            b["fecha_ok"] += 1
        if row["autor"] not in ("[No identificado]", ""):
            b["autor_ok"] += 1
        if row["texto_disponible"] == PAYWALL_TEXTO_BLOQUEADO:
            b["paywall"] += 1

    en_csv = sum(b["n"] for b in por_dom.values())
    saltadas = muestra_total - en_csv

    print("\n" + "=" * 88)
    print(f"  Métricas por dominio (muestra de {muestra_total} URLs, escritas: {en_csv}, skip: {saltadas})")
    print("=" * 88)
    print(f"{'Dominio':<30} {'N':>3} {'Titulo':>9} {'Fecha':>9} {'Autor':>9} {'Paywall':>9}")
    print("-" * 88)
    for dom in sorted(por_dom):
        b = por_dom[dom]
        print(f"{dom:<30} {b['n']:>3} "
              f"{b['titulo_ok']:>3}/{b['n']:<5} {b['fecha_ok']:>3}/{b['n']:<5} "
              f"{b['autor_ok']:>3}/{b['n']:<5} {b['paywall']:>3}/{b['n']:<5}")
    print()

    # Sanity de fechas: muestra hasta 5 fechas extraídas
    fechas = [r["fecha_publicacion"] for r in filas if r["fecha_publicacion"] not in ("[Sin fecha]", "")]
    print(f"📅 Fechas válidas extraídas: {len(fechas)}/{en_csv}")
    if fechas:
        print("   Ejemplos:", ", ".join(fechas[:5]))
    print()


def smoke_check_latercera() -> bool:
    """Importa ExtractorLatercera y procesa 2 URLs para verificar que no se rompió."""
    print("=" * 88)
    print("  Smoke check: La Tercera")
    print("=" * 88)

    txt = LATERCERA_DIR / "urls_latercera_ocde.txt"
    if not os.path.exists(txt) or os.path.getsize(txt) == 0:
        print(f"⚠️  {txt} no existe; salto el smoke check. Corre `python run_all.py latercera` primero.")
        return False

    with open(txt, encoding="utf-8") as f:
        urls = [line.strip() for line in f if line.strip()][:2]

    if not urls:
        print(f"⚠️  {txt} vacío; salto el smoke check.")
        return False

    try:
        from latercera.extractor_latercera import ExtractorLatercera
    except Exception as e:
        print(f"❌ No pude importar ExtractorLatercera: {e}")
        return False

    output = LATERCERA_DIR / "test_latercera_datos.csv"
    extractor = ExtractorLatercera()
    extractor.procesar_urls(urls, output_csv=str(output))

    filas = cargar_csv(output)
    if not filas:
        print(f"❌ {output} vacío")
        return False

    ok = 0
    con_autor = 0
    for r in filas:
        if r.get("titulo") and r.get("fecha_publicacion"):
            ok += 1
        if r.get("autor"):
            con_autor += 1
    print(f"   La Tercera: {ok}/{len(filas)} filas con titulo+fecha (autor no obligatorio: {con_autor}/{len(filas)})")
    if ok == len(filas):
        print("   ✅ La Tercera sigue funcionando")
        return True
    print("   ❌ La Tercera tiene filas sin titulo o fecha — REVISAR")
    return False


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20

    print("\n" + "🧪 " + "=" * 84 + " 🧪")
    print(f"   TEST - Extractor Emol (muestra de {n} URLs)")
    print("🧪 " + "=" * 84)

    urls = cargar_urls()
    print(f"\n📥 Total URLs disponibles: {len(urls)}")

    sample = muestra_balanceada(urls, n)
    print(f"📋 Muestra seleccionada: {len(sample)} URLs en {len(set(urlparse(u).netloc for u in sample))} dominios")

    extractor = ExtractorEmol()
    extractor.procesar_urls(sample, output_csv=TEST_OUTPUT)

    filas = cargar_csv(TEST_OUTPUT)
    imprimir_tabla(filas, len(sample))

    smoke_check_latercera()

    print("\n" + "=" * 88)
    print("  ✅ TEST COMPLETADO")
    print("=" * 88 + "\n")


if __name__ == "__main__":
    main()
