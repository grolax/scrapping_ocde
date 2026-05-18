"""
Bot La Tercera - Descubre y extrae noticias sobre OCDE desde latercera.com.

API interna de Arc Publishing:
  GET https://www.latercera.com/pf/api/v3/content/fetch/story-feed-tag-fetch
  Params:
    query  = {"feedOffset": N, "feedSize": 12, "fromComponent": "result-list", "tagSlug": "ocde"}
    d      = número de build de Arc Publishing (extraído dinámicamente del HTML)
    mxId   = 00000000
    _website = la-tercera

La API devuelve metadata completa de cada artículo directamente en JSON:
título, autor, fecha, sección, extracto, URL → escribe CSV directo sin extractor separado.

Paginación: campo "next" en la respuesta indica el próximo offset.
            Terminar cuando "next" sea None o no haya content_elements.
"""

import csv
import json
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from base_bot import BaseBot
from config import CSV_FIELDS

BASE_DIR = Path(__file__).resolve().parent

API_URL = "https://www.latercera.com/pf/api/v3/content/fetch/story-feed-tag-fetch"
BASE_URL = "https://www.latercera.com"

# Build number de respaldo (actualizar si hay deployment nuevo y el scraping del HTML falla)
FALLBACK_D = "1159"


class BotLatercera(BaseBot):
    """
    Bot para La Tercera que extrae datos directamente de la API de Arc Publishing.
    Escribe el CSV en streaming durante la paginación.
    """

    def __init__(self):
        super().__init__(medio_nombre="La Tercera", timeout=20.0, sleep_seconds=0.3)

        self.session.headers.update({
            "Accept": "application/json, text/plain, */*",
            "Accept-Encoding": "gzip, deflate, br",
            "Accept-Language": "es-CL,es;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": f"{BASE_URL}/etiqueta/ocde/",
            "Origin": BASE_URL,
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
        })

        self.stats = {
            "ok": 0,
            "sin_extracto": 0,
            "error_parse": 0,
        }

    # ------------------------------------------------------------------ #
    #  Extracción del build number                                         #
    # ------------------------------------------------------------------ #

    def _obtener_build_d(self, keyword: str) -> str:
        """
        Visita la página de etiqueta para obtener cookies y extrae el
        número de build de Arc Publishing del HTML de la página.

        El valor d= aparece en URLs de scripts como:
          <script src="...pf/dist/engine/iife/...d=1159...">
        o en JSON de configuración como:
          "d":"1159"
        """
        tag_url = f"{BASE_URL}/etiqueta/{keyword}/"
        self._log(f"Warm-up: visitando {tag_url}")
        try:
            resp = self.session.get(tag_url, timeout=self.timeout)
            html = resp.text

            # Patrón 1: scripts de Arc Publishing con d=NNNN (3-5 dígitos)
            m = re.search(r'[?&]d=(\d{3,5})[&"\s]', html)
            if m:
                d = m.group(1)
                self._log(f"Build number extraído de script URL: d={d}")
                return d

            # Patrón 2: JSON de configuración "d":"NNNN"
            m = re.search(r'"d"\s*:\s*"(\d{3,5})"', html)
            if m:
                d = m.group(1)
                self._log(f"Build number extraído de JSON config: d={d}")
                return d

            # Patrón 3: pb_ver=NNNN o pf_ver=NNNN
            m = re.search(r'p[bf]_ver[=:](\d{3,5})', html)
            if m:
                d = m.group(1)
                self._log(f"Build number extraído de pf_ver/pb_ver: d={d}")
                return d

        except Exception as e:
            self._log(f"Warm-up falló ({e})")

        self._log(f"Build number no encontrado en HTML, usando respaldo: d={FALLBACK_D}")
        return FALLBACK_D

    # ------------------------------------------------------------------ #
    #  Método principal                                                    #
    # ------------------------------------------------------------------ #

    def descubrir_urls(self, keyword: str = "ocde") -> List[str]:
        """
        Pagina la API de La Tercera y escribe el CSV directamente.
        Retorna lista de URLs para compatibilidad con guardar_urls().
        """
        output_csv = str(BASE_DIR / "datos_latercera_ocde.csv")
        self._log(f"Iniciando extracción La Tercera (keyword: '{keyword}')")
        self._log(f"API: {API_URL}")
        self._log(f"CSV destino: {output_csv}")

        build_d = self._obtener_build_d(keyword)

        urls: List[str] = []
        flush_every = 50
        page_size = 12   # tamaño que usa el sitio (confirmado en DevTools)
        offset = 0
        total = None
        pagina = 0

        with open(output_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            writer.writeheader()
            f.flush()

            while True:
                pagina += 1

                query_params = {
                    "feedOffset": offset,
                    "feedSize": page_size,
                    "fromComponent": "result-list",
                    "tagSlug": keyword,
                }

                params = {
                    "query": json.dumps(query_params, separators=(",", ":")),
                    "d": build_d,
                    "mxId": "00000000",
                    "_website": "la-tercera",
                }

                response = self._request_con_retry(API_URL, method="GET", params=params)

                if response is None or response.status_code != 200:
                    status = response.status_code if response else "sin respuesta"
                    self._log(f"  [pág {pagina}] Error {status} — abortando")
                    break

                try:
                    data = response.json()
                except Exception as e:
                    self._log(f"  [pág {pagina}] JSON inválido: {e} — abortando")
                    break

                if total is None and "count" in data:
                    total = data["count"]
                    self._log(f"  Total artículos reportados por API: {total}")

                elements = data.get("content_elements", [])
                if not elements:
                    self._log(f"  [pág {pagina}] Sin más artículos. Fin.")
                    break

                filas_en_pagina = 0
                for elem in elements:
                    row = self._parsear_elemento(elem)
                    if row is None:
                        continue
                    writer.writerow(row)
                    urls.append(row["url"])
                    filas_en_pagina += 1
                    self.stats["ok"] += 1

                if len(urls) % flush_every < filas_en_pagina:
                    f.flush()

                next_offset = data.get("next")
                self._log(
                    f"  [pág {pagina}] offset={offset} → next={next_offset} "
                    f"| artículos={len(elements)} | acumulado={len(urls)}"
                )

                if next_offset is None or next_offset <= offset:
                    self._log("  Paginación completa.")
                    break

                offset = next_offset

        self.urls_descubiertas = set(urls)
        self._log_resumen(output_csv)
        return urls

    # ------------------------------------------------------------------ #
    #  Parseo de cada elemento                                             #
    # ------------------------------------------------------------------ #

    def _parsear_elemento(self, elem: dict) -> Optional[Dict[str, str]]:
        """Convierte un content_element del JSON en un dict CSV."""
        try:
            # URL: preferir websites.la-tercera.website_url, fallback a canonical_url
            lt_data = (elem.get("websites") or {}).get("la-tercera") or {}
            website_url = (lt_data.get("website_url") or "").strip()
            canonical = (elem.get("canonical_url") or "").strip()
            url_path = website_url or canonical
            if not url_path:
                return None
            url = url_path if url_path.startswith("http") else f"{BASE_URL}{url_path}"

            # Título
            titulo = (elem.get("headlines") or {}).get("basic") or ""
            titulo = titulo.strip()

            # Autor(es)
            by_list = (elem.get("credits") or {}).get("by") or []
            autores = [
                (a.get("name") or "").strip()
                for a in by_list
                if (a.get("name") or "").strip()
            ]
            autor = ", ".join(autores)

            # Fecha → YYYY-MM-DD
            fecha_raw = (
                elem.get("first_publish_date")
                or elem.get("publish_date")
                or ""
            )
            fecha = self._normalizar_fecha(fecha_raw)

            # Sección
            tax = elem.get("taxonomy") or {}
            prim_sec = tax.get("primary_section") or {}
            seccion = (prim_sec.get("name") or "").strip()

            # Tipo de pieza
            sec_path = (prim_sec.get("path") or "").lower()
            subtype = (elem.get("subtype") or "").lower()
            tipo = self._detectar_tipo(sec_path, subtype, url)

            # Extracto
            desc = (elem.get("description") or {}).get("basic") or ""
            extracto = desc.strip()[:300]
            if not extracto:
                self.stats["sin_extracto"] += 1

            return {
                "medio": "La Tercera",
                "url": url,
                "titulo": titulo or "[Sin título]",
                "autor": autor or "[No identificado]",
                "fecha_publicacion": fecha or "[Sin fecha]",
                "seccion": seccion,
                "tipo_pieza": tipo,
                "extracto": extracto,
                "texto_disponible": desc.strip(),  # igual al extracto sin cortar
            }

        except Exception as e:
            self.stats["error_parse"] += 1
            self._log(f"  ⚠️  Error parseando elemento: {e}")
            return None

    # ------------------------------------------------------------------ #
    #  Helpers                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _normalizar_fecha(raw: str) -> str:
        """Convierte ISO 8601 a YYYY-MM-DD."""
        if not raw:
            return ""
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw)
        if m:
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        return raw[:10] if len(raw) >= 10 else raw

    @staticmethod
    def _detectar_tipo(sec_path: str, subtype: str, url: str) -> str:
        """Clasifica el tipo de pieza a partir de la sección y el subtype."""
        if "opinion" in sec_path or "opinion" in url.lower():
            return "Opinión"
        if subtype in ("quote", "carta"):
            return "Carta"
        if "culto" in sec_path or "culto" in url.lower():
            return "Cultura"
        return "Noticia"

    def _log_resumen(self, output_csv: str) -> None:
        s = self.stats
        self._log("=" * 60)
        self._log(f"📊 Resumen La Tercera")
        self._log(f"   ✅ artículos escritos : {s['ok']}")
        self._log(f"   📭 sin extracto       : {s['sin_extracto']}")
        self._log(f"   ⚠️  error parse        : {s['error_parse']}")
        self._log(f"💾 CSV: {output_csv}")


# ------------------------------------------------------------------ #
#  Ejecución directa                                                   #
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("  LA TERCERA - Extracción vía API Arc Publishing")
    print("=" * 70 + "\n")

    bot = BotLatercera()
    urls = bot.descubrir_urls(keyword="ocde")

    output_urls = BASE_DIR / "urls_latercera_ocde.txt"
    bot.guardar_urls(str(output_urls))

    print(f"\n✓ {len(urls)} artículos extraídos")
    print(f"  CSV  → {BASE_DIR / 'datos_latercera_ocde.csv'}")
    print(f"  URLs → {output_urls}")
    if urls:
        print("\nPrimeras 5 URLs:")
        for u in urls[:5]:
            print(f"  • {u}")
