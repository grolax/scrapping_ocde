#!/usr/bin/env python3
"""
Tests para normalización y consolidación del orquestador maestro.
"""

import csv
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from run_all import (
    CSV_FIELDS,
    consolidate_media,
    normalize_ciper_row,
    normalize_date,
    normalize_elmostrador_row,
)


def test_normalize_date() -> None:
    assert normalize_date("26-12-2024") == "2024-12-26"
    assert normalize_date("2015/02/11") == "2015-02-11"
    assert normalize_date("2024-01-07T09:30:00") == "2024-01-07"


def test_normalize_ciper_row() -> None:
    row = {
        "titulo": "Informe OCDE y educación",
        "url": "https://www.ciperchile.cl/2024/12/17/informe-ocde-y-educacion/",
        "fecha": "17-12-2024",
        "autor": "Autora CIPER",
        "cuerpo": "Texto amplio de CIPER sobre OCDE.",
    }
    normalized = normalize_ciper_row(row)
    assert normalized["medio"] == "CIPER"
    assert normalized["fecha_publicacion"] == "2024-12-17"
    assert normalized["tipo_pieza"] == "Noticia"
    assert normalized["extracto"] == "Texto amplio de CIPER sobre OCDE."


def test_normalize_elmostrador_row() -> None:
    row = {
        "url": "https://www.elmostrador.cl/noticias/opinion/columnas/2015/02/11/la-ocde-y-grecia/",
        "date": "2015/02/11",
        "title": "La OCDE y Grecia",
        "author": "efe",
        "description": "",
        "body": "Cuerpo largo del artículo sobre la OCDE y Grecia.",
    }
    normalized = normalize_elmostrador_row(row)
    assert normalized["medio"] == "El Mostrador"
    assert normalized["fecha_publicacion"] == "2015-02-11"
    assert normalized["seccion"] == "Noticias"
    assert normalized["tipo_pieza"] == "Opinión"
    assert normalized["extracto"] == "Cuerpo largo del artículo sobre la OCDE y Grecia."


def test_consolidate_media_deduplicates_by_url() -> None:
    with tempfile.TemporaryDirectory() as tmp_dir:
        output_csv = Path(tmp_dir) / "consolidado.csv"

        duplicated_url = "https://ejemplo.cl/noticia/ocde"
        latercera_rows = [
            {
                "medio": "La Tercera",
                "url": duplicated_url,
                "titulo": "Titulo LT",
                "autor": "Autor LT",
                "fecha_publicacion": "2025-01-01",
                "seccion": "Pulso",
                "tipo_pieza": "Noticia",
                "extracto": "Extracto LT",
                "texto_disponible": "Texto LT",
            }
        ]
        emol_rows = [
            {
                "medio": "Emol",
                "url": duplicated_url,
                "titulo": "Titulo Emol",
                "autor": "Autor Emol",
                "fecha_publicacion": "2025-01-02",
                "seccion": "Economía",
                "tipo_pieza": "Noticia",
                "extracto": "Extracto Emol",
                "texto_disponible": "Texto Emol",
            },
            {
                "medio": "Emol",
                "url": "https://ejemplo.cl/noticia/ocde-2",
                "titulo": "Titulo Emol 2",
                "autor": "Autor Emol 2",
                "fecha_publicacion": "2025-01-03",
                "seccion": "Economía",
                "tipo_pieza": "Noticia",
                "extracto": "Extracto Emol 2",
                "texto_disponible": "Texto Emol 2",
            },
        ]

        summary = consolidate_media(
            media_order=["latercera", "emol"],
            output_csv=output_csv,
            media_loaders={
                "latercera": lambda: latercera_rows,
                "emol": lambda: emol_rows,
            },
        )

        assert summary is not None
        assert summary["total_before"] == 3
        assert summary["total_after"] == 2
        assert summary["rows_after"]["La Tercera"] == 1
        assert summary["rows_after"]["Emol"] == 1

        with open(output_csv, "r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 2
        assert rows[0]["titulo"] == "Titulo LT"


def main() -> None:
    print("\n" + "=" * 70)
    print("  TESTS - run_all.py")
    print("=" * 70)

    test_normalize_date()
    print("✓ Normalización de fechas")

    test_normalize_ciper_row()
    print("✓ Mapeo CIPER")

    test_normalize_elmostrador_row()
    print("✓ Mapeo El Mostrador")

    test_consolidate_media_deduplicates_by_url()
    print("✓ Consolidación con deduplicación por URL")

    print("\n✅ Todos los tests de run_all.py pasaron")


if __name__ == "__main__":
    main()
