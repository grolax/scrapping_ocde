#!/usr/bin/env python3
"""
Orquestador - Ejecuta todos los bots y extractores en secuencia.

Uso:
    python run_all.py
    python run_all.py latercera
    python run_all.py emol ciper
    python run_all.py all
"""

import csv
import json
import re
import sys
from argparse import ArgumentParser
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional
from urllib.parse import urlparse

from config import CSV_FIELDS
from biobio.bot_biobio import BotBiobio
from ciper.bot_ciper import scrape_ciper
from ciper.ciper_pages import extract_ciper_content
from elmostrador.bot_elm import get_ocde_urls
from elmostrador.elm_pages import extract_news_data
from emol.bot_emol import BotEmol
from emol.extractor_emol import ExtractorEmol
from latercera.bot_latercera import BotLatercera


BASE_DIR = Path(__file__).resolve().parent
LATERCERA_DIR = BASE_DIR / "latercera"
EMOL_DIR = BASE_DIR / "emol"
CIPER_DIR = BASE_DIR / "ciper"
ELMOSTRADOR_DIR = BASE_DIR / "elmostrador"
BIOBIO_DIR = BASE_DIR / "biobio"
MULTIMEDIO_DIR = BASE_DIR / "multimedio"
CONSOLIDATED_CSV = MULTIMEDIO_DIR / "datos_ocde_consolidado.csv"

MEDIA_ORDER = ("latercera", "emol", "biobio", "ciper", "elmostrador")
MEDIA_LABELS = {
    "latercera": "La Tercera",
    "emol": "Emol",
    "biobio": "BioBío",
    "ciper": "CIPER",
    "elmostrador": "El Mostrador",
}


def log_header(message: str) -> None:
    """Imprime un header formateado."""
    print("\n" + "=" * 70)
    print(f"  {message}")
    print("=" * 70 + "\n")


def _write_text_lines(path: Path, lines: Iterable[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for line in lines:
            f.write(f"{line}\n")


def _count_csv_rows(path: Path) -> int:
    if not path.exists() or path.stat().st_size == 0:
        return 0
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return sum(1 for _ in reader)


def _load_json_list(path: Path) -> List[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def _normalize_whitespace(text: object) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _build_extracto(text: object, limit: int = 300) -> str:
    return _normalize_whitespace(text)[:limit]


def normalize_date(raw: object) -> str:
    """Normaliza fechas comunes del proyecto a YYYY-MM-DD."""
    text = _normalize_whitespace(raw)
    if not text:
        return ""

    match = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text)
    if match:
        year, month, day = match.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"

    match = re.match(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", text)
    if match:
        day, month, year = match.groups()
        return f"{year}-{int(month):02d}-{int(day):02d}"

    match = re.match(r"(\d{4})-(\d{2})-(\d{2})T", text)
    if match:
        return match.group(0)[:10]

    return text[:10] if len(text) >= 10 else text


def infer_tipo_pieza(url: str) -> str:
    url_lower = (url or "").lower()
    if "opinion" in url_lower or "columna" in url_lower or "columnas" in url_lower:
        return "Opinión"
    return "Noticia"


def infer_elmostrador_seccion(url: str) -> str:
    parts = [part for part in urlparse(url).path.split("/") if part]
    if not parts:
        return ""

    first = parts[0]
    if re.fullmatch(r"\d{4}", first):
        return ""

    return first.replace("-", " ").title()


def normalize_ciper_row(row: dict) -> dict:
    cuerpo = row.get("cuerpo", "")
    url = _normalize_whitespace(row.get("url", ""))
    return {
        "medio": "CIPER",
        "url": url,
        "titulo": _normalize_whitespace(row.get("titulo", "")),
        "autor": _normalize_whitespace(row.get("autor", "")),
        "fecha_publicacion": normalize_date(row.get("fecha", "")),
        "seccion": "",
        "tipo_pieza": infer_tipo_pieza(url),
        "extracto": _build_extracto(cuerpo),
        "texto_disponible": str(cuerpo or "").strip(),
    }


def normalize_elmostrador_row(row: dict) -> dict:
    url = _normalize_whitespace(row.get("url", ""))
    body = row.get("body", "")
    description = _normalize_whitespace(row.get("description", ""))
    return {
        "medio": "El Mostrador",
        "url": url,
        "titulo": _normalize_whitespace(row.get("title", "")),
        "autor": _normalize_whitespace(row.get("author", "")),
        "fecha_publicacion": normalize_date(row.get("date", "")),
        "seccion": infer_elmostrador_seccion(url),
        "tipo_pieza": infer_tipo_pieza(url),
        "extracto": description or _build_extracto(body),
        "texto_disponible": str(body or "").strip(),
    }


def load_standard_csv_rows(path: Path) -> List[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []

    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            rows.append({field: row.get(field, "") for field in CSV_FIELDS})
        return rows


def load_ciper_rows(path: Path) -> List[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []

    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return [normalize_ciper_row(row) for row in reader]


def load_elmostrador_rows(path: Path) -> List[dict]:
    rows = _load_json_list(path)
    return [normalize_elmostrador_row(row) for row in rows]


def build_media_loaders() -> Dict[str, Callable[[], List[dict]]]:
    return {
        "latercera": lambda: load_standard_csv_rows(LATERCERA_DIR / "datos_latercera_ocde.csv"),
        "emol": lambda: load_standard_csv_rows(EMOL_DIR / "datos_emol_ocde.csv"),
        "biobio": lambda: load_standard_csv_rows(BIOBIO_DIR / "datos_biobio_ocde.csv"),
        "ciper": lambda: load_ciper_rows(CIPER_DIR / "news_ciper_data.csv"),
        "elmostrador": lambda: load_elmostrador_rows(ELMOSTRADOR_DIR / "news_ocde_data.json"),
    }


def consolidate_media(
    media_order: List[str],
    output_csv: Path = CONSOLIDATED_CSV,
    media_loaders: Optional[Dict[str, Callable[[], List[dict]]]] = None,
) -> Optional[dict]:
    loaders = media_loaders or build_media_loaders()
    output_csv.parent.mkdir(parents=True, exist_ok=True)

    rows_before = Counter()
    rows_after = Counter()
    total_before = 0
    total_after = 0
    seen_urls = set()

    with open(output_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()

        for media_key in media_order:
            loader = loaders.get(media_key)
            if loader is None:
                continue

            rows = loader()
            for row in rows:
                total_before += 1
                rows_before[row.get("medio", media_key)] += 1

                url = _normalize_whitespace(row.get("url", ""))
                if not url or url in seen_urls:
                    continue

                seen_urls.add(url)
                sanitized = {field: row.get(field, "") for field in CSV_FIELDS}
                writer.writerow(sanitized)
                total_after += 1
                rows_after[sanitized["medio"]] += 1

    if total_after == 0:
        output_csv.unlink(missing_ok=True)
        return None

    return {
        "output_csv": output_csv,
        "rows_before": dict(rows_before),
        "rows_after": dict(rows_after),
        "total_before": total_before,
        "total_after": total_after,
    }


def ejecutar_latercera() -> bool:
    """
    Ejecuta el bot de La Tercera.

    El bot consulta la API Arc Publishing y escribe el CSV directamente
    durante la paginación. No se necesita una fase separada de extracción.
    """
    log_header("LA TERCERA - Descubrimiento y extracción vía API Arc Publishing")

    bot = BotLatercera()
    urls = bot.descubrir_urls(keyword="ocde")

    output_urls = LATERCERA_DIR / "urls_latercera_ocde.txt"
    bot.guardar_urls(str(output_urls))

    output_csv = LATERCERA_DIR / "datos_latercera_ocde.csv"
    ok = _count_csv_rows(output_csv) > 0
    print("\n✅ La Tercera completado" if ok else "\n⚠️  La Tercera terminó sin filas")
    return ok


def ejecutar_emol() -> bool:
    """Ejecuta bot y extractor de Emol."""
    log_header("EMOL - Fase 1: Descubrimiento de URLs")

    bot = BotEmol()
    urls = bot.descubrir_urls(keyword="ocde")
    output_urls = EMOL_DIR / "urls_emol_ocde.txt"
    bot.guardar_urls(str(output_urls))

    if not urls:
        print("⚠️  No se descubrieron URLs. Abortando extracción.")
        return False

    log_header("EMOL - Fase 2: Extracción de datos")

    extractor = ExtractorEmol()
    output_csv = EMOL_DIR / "datos_emol_ocde.csv"
    extractor.procesar_urls(urls, output_csv=str(output_csv))

    ok = _count_csv_rows(output_csv) > 0
    print("\n✅ Emol completado" if ok else "\n⚠️  Emol terminó sin filas")
    return ok


def ejecutar_biobio() -> bool:
    """
    Ejecuta el bot de BioBío.

    El bot consulta la API interna y escribe el CSV directamente
    durante la paginación. No se necesita una fase separada de extracción.
    """
    log_header("BIOBÍO - Descubrimiento y extracción vía API interna")

    bot = BotBiobio()
    urls = bot.descubrir_urls(keyword="ocde")

    output_urls = BIOBIO_DIR / "urls_biobio_ocde.txt"
    bot.guardar_urls(str(output_urls))

    output_csv = BIOBIO_DIR / "datos_biobio_ocde.csv"
    ok = _count_csv_rows(output_csv) > 0
    print("\n✅ BioBío completado" if ok else "\n⚠️  BioBío terminó sin filas")
    return ok


def ejecutar_ciper() -> bool:
    """Ejecuta scraper legacy de CIPER."""
    log_header("CIPER - Fase 1: Descubrimiento de URLs")
    scrape_ciper()

    urls_path = CIPER_DIR / "urls_ciper_ocde.json"
    urls = _load_json_list(urls_path)
    if not urls:
        print("⚠️  No se descubrieron URLs en CIPER. Abortando extracción.")
        return False

    log_header("CIPER - Fase 2: Extracción de datos")
    extract_ciper_content()

    output_csv = CIPER_DIR / "news_ciper_data.csv"
    ok = _count_csv_rows(output_csv) > 0
    print("\n✅ CIPER completado" if ok else "\n⚠️  CIPER terminó sin filas")
    return ok


def ejecutar_elmostrador() -> bool:
    """Ejecuta scraper legacy de El Mostrador."""
    log_header("EL MOSTRADOR - Fase 1: Descubrimiento de URLs")
    urls = get_ocde_urls()

    if not urls:
        print("⚠️  No se descubrieron URLs en El Mostrador. Abortando extracción.")
        return False

    urls_path = ELMOSTRADOR_DIR / "urls_ocde.txt"
    _write_text_lines(urls_path, urls)

    log_header("EL MOSTRADOR - Fase 2: Extracción de datos")
    extract_news_data()

    output_json = ELMOSTRADOR_DIR / "news_ocde_data.json"
    ok = len(_load_json_list(output_json)) > 0
    print("\n✅ El Mostrador completado" if ok else "\n⚠️  El Mostrador terminó sin filas")
    return ok


def resolve_media_selection(requested_media: List[str]) -> List[str]:
    if not requested_media:
        return ["latercera"]

    normalized = [media.lower() for media in requested_media]
    if "all" in normalized:
        return list(MEDIA_ORDER)

    selected = []
    seen = set()
    for media in normalized:
        if media in MEDIA_ORDER and media not in seen:
            selected.append(media)
            seen.add(media)
    return selected


def main() -> int:
    parser = ArgumentParser(
        description="Orquestador de bots de medios específicos",
        epilog="Ejemplo: python run_all.py all",
    )
    parser.add_argument(
        "medios",
        nargs="*",
        default=["latercera"],
        help="Medios a procesar: all, latercera, emol, biobio, ciper, elmostrador",
    )

    args = parser.parse_args()
    selected_media = resolve_media_selection(args.medios)

    print(f"\n{'=' * 70}")
    print("  OCDE BOTS - Ejecución iniciada")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'=' * 70}\n")

    runner_map = {
        "latercera": ejecutar_latercera,
        "emol": ejecutar_emol,
        "biobio": ejecutar_biobio,
        "ciper": ejecutar_ciper,
        "elmostrador": ejecutar_elmostrador,
    }

    medios_procesados = []
    medios_fallidos = []

    for media in MEDIA_ORDER:
        if media not in selected_media:
            continue

        runner = runner_map[media]
        try:
            if runner():
                medios_procesados.append(media)
            else:
                medios_fallidos.append(media)
        except Exception as exc:
            print(f"❌ Error en {MEDIA_LABELS[media]}: {exc}")
            medios_fallidos.append(media)

    consolidacion = None
    if len(selected_media) > 1 and medios_procesados:
        log_header("MULTIMEDIO - Consolidación CSV único")
        consolidacion = consolidate_media(medios_procesados)
        if consolidacion:
            print(f"✅ Consolidado generado en {consolidacion['output_csv']}")
        else:
            print("⚠️  No se pudo generar el consolidado: no hubo filas válidas.")

    log_header("RESUMEN FINAL")
    print(f"✅ Medios procesados: {len(medios_procesados)}")
    if medios_procesados:
        print(f"   {', '.join(MEDIA_LABELS[m] for m in medios_procesados)}")
    if medios_fallidos:
        print(f"❌ Medios con errores: {', '.join(MEDIA_LABELS[m] for m in medios_fallidos)}")

    if consolidacion:
        print("\n📊 Consolidado:")
        print(f"   - Ruta: {consolidacion['output_csv']}")
        print(f"   - Filas antes de deduplicar: {consolidacion['total_before']}")
        print(f"   - Filas después de deduplicar: {consolidacion['total_after']}")
        print("   - Filas por medio en consolidado:")
        for medio, count in sorted(consolidacion["rows_after"].items()):
            print(f"     * {medio}: {count}")

    print(f"\n⏱️  Finalizado: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("\n📁 Archivos generados (si se procesaron):")
    print("   - latercera/urls_latercera_ocde.txt / latercera/datos_latercera_ocde.csv")
    print("   - emol/urls_emol_ocde.txt / emol/datos_emol_ocde.csv")
    print("   - biobio/urls_biobio_ocde.txt / biobio/datos_biobio_ocde.csv")
    print("   - ciper/urls_ciper_ocde.json / ciper/news_ciper_data.csv")
    print("   - elmostrador/urls_ocde.txt / elmostrador/news_ocde_data.json")
    if consolidacion:
        print("   - multimedio/datos_ocde_consolidado.csv")

    if not medios_procesados:
        return 1
    if len(selected_media) > 1 and consolidacion is None:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
