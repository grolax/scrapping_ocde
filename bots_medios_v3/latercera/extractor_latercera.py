"""
Extractor La Tercera - Extrae metadata y contenido de artículos.

Procesa los artículos de La Tercera extrayendo datos del script
fusion-metadata que está embebido en el HTML.
"""

import re
import json
import csv
import sys
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from base_bot import BaseBot


BASE_DIR = Path(__file__).resolve().parent


class ExtractorLatercera(BaseBot):
    """Extractor de datos para artículos de La Tercera."""

    def __init__(self):
        super().__init__(medio_nombre="La Tercera (Extractor)", timeout=15.0)
        self.csv_fields = [
            "medio",
            "url",
            "titulo",
            "autor",
            "fecha_publicacion",
            "seccion",
            "tipo_pieza",
            "extracto",
            "texto_disponible"
        ]

    def descubrir_urls(self, keyword: str = "ocde") -> List[str]:
        """No implementado en el extractor."""
        raise NotImplementedError("Usa BotLatercera para descubrir URLs")

    def procesar_urls(self, urls: List[str], output_csv: str = "datos_latercera.csv") -> None:
        """
        Procesa una lista de URLs y extrae datos de cada una.

        Args:
            urls: Lista de URLs a procesar
            output_csv: Ruta del archivo CSV de salida
        """
        self._log(f"Procesando {len(urls)} URLs")
        resultados = []
        procesados = 0
        errores = 0

        for i, url in enumerate(urls, 1):
            if i % 10 == 0 or i == len(urls):
                self._log(f"Progreso: {i}/{len(urls)} ({len(resultados)} datos extraídos)")

            dato = self._extraer_articulo(url)
            if dato:
                resultados.append(dato)
                procesados += 1
            else:
                errores += 1

        self._log(f"Extracción completada: {procesados} éxito, {errores} errores")
        self._guardar_csv(resultados, output_csv)

    def _extraer_articulo(self, url: str) -> Optional[Dict[str, str]]:
        """
        Extrae datos de un artículo individual.

        Args:
            url: URL del artículo

        Returns:
            Dict con datos del artículo o None si falla
        """
        response = self._request_con_retry(url)
        if not response:
            return None

        try:
            html = response.text
            fusion_data = self._extraer_fusion_metadata(html)

            if not fusion_data:
                return None

            # Construir el diccionario de datos
            dato = {
                "medio": "La Tercera",
                "url": url,
                "titulo": self._extraer_titulo(fusion_data),
                "autor": self._extraer_autor(fusion_data),
                "fecha_publicacion": self._extraer_fecha(fusion_data),
                "seccion": self._extraer_seccion(fusion_data),
                "tipo_pieza": "noticia",  # La Tercera generalmente publica noticias
                "extracto": self._extraer_extracto(fusion_data),
                "texto_disponible": self._extraer_cuerpo(fusion_data)
            }

            return dato

        except Exception as e:
            self._log(f"Error extrayendo {url}: {e}")
            return None

    def _extraer_fusion_metadata(self, html: str) -> Optional[dict]:
        """
        Extrae el objeto Fusion.globalContent del HTML.

        Args:
            html: HTML de la página

        Returns:
            Dict con los datos o None si no encuentra
        """
        # Buscar el script con fusion-metadata
        pattern = r'<script[^>]*id="fusion-metadata"[^>]*type="application/javascript">(.*?)</script>'
        match = re.search(pattern, html, re.DOTALL)

        if not match:
            return None

        script_content = match.group(1)

        # Buscar Fusion.globalContent = {...}
        pattern = r'Fusion\.globalContent\s*=\s*(\{.*?\});'
        match = re.search(pattern, script_content, re.DOTALL)

        if not match:
            return None

        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            return None

    def _extraer_titulo(self, fusion_data: dict) -> str:
        """Extrae el título del artículo."""
        # Buscar en headlines.basic
        if "headlines" in fusion_data:
            return fusion_data["headlines"].get("basic", "")
        return ""

    def _extraer_autor(self, fusion_data: dict) -> str:
        """Extrae el autor del artículo. La Tercera lo pone en credits.by, no en authors."""
        candidatos = fusion_data.get("credits", {}).get("by") or fusion_data.get("authors") or []
        nombres = [
            a.get("name", "").strip()
            for a in candidatos
            if isinstance(a, dict) and a.get("name", "").strip()
        ]
        return "; ".join(nombres)

    def _extraer_fecha(self, fusion_data: dict) -> str:
        """Extrae la fecha de publicación."""
        fecha = fusion_data.get("first_publish_date", "")
        if fecha:
            # Formato ISO a YYYY-MM-DD
            return fecha[:10]
        return ""

    def _extraer_seccion(self, fusion_data: dict) -> str:
        """Extrae la sección/categoría del artículo."""
        sections = fusion_data.get("taxonomy", {}).get("sections", [])
        if sections and isinstance(sections, list) and len(sections) > 0:
            return sections[0].get("name", "")
        return ""

    def _extraer_extracto(self, fusion_data: dict) -> str:
        """Extrae el extracto/descripción."""
        description = fusion_data.get("description", {})
        if isinstance(description, dict):
            return description.get("basic", "")
        return str(description)

    def _extraer_cuerpo(self, fusion_data: dict) -> str:
        """Extrae el cuerpo del artículo."""
        content_elements = fusion_data.get("content_elements", [])
        cuerpo_parts = []

        for element in content_elements:
            if isinstance(element, dict):
                # Solo procesar elementos de tipo texto
                if element.get("type") == "text":
                    content = element.get("content", "")
                    if content:
                        # Remover tags HTML simples
                        content = re.sub(r"<[^>]+>", "", content)
                        cuerpo_parts.append(content)

        return " ".join(cuerpo_parts)

    def _guardar_csv(self, resultados: List[dict], filepath: str) -> None:
        """Guarda los resultados en un archivo CSV."""
        output_path = Path(filepath)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=self.csv_fields)
            writer.writeheader()
            for row in resultados:
                writer.writerow({field: row.get(field, "") for field in self.csv_fields})

        self._log(f"Datos guardados en {filepath}")


if __name__ == "__main__":
    # Leer URLs de archivo
    try:
        with open(BASE_DIR / "urls_latercera_ocde.txt", "r", encoding="utf-8") as f:
            urls = [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        print("Error: No encontré latercera/urls_latercera_ocde.txt")
        print("Ejecuta primero: python latercera/bot_latercera.py")
        exit(1)

    # Procesar
    extractor = ExtractorLatercera()
    extractor.procesar_urls(urls, output_csv=str(BASE_DIR / "datos_latercera_ocde.csv"))
