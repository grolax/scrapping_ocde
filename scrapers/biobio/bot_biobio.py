"""
Bot BioBío - Descubre y extrae noticias sobre OCDE desde biobiochile.cl.

Usa la API interna de búsqueda:
  GET https://www.biobiochile.cl/lista/api/buscador
  Params: limit=100 | offset=N | search=ocde | intervalo= | orden=ultimas | t=<ms>

La API devuelve el contenido completo de cada artículo en el JSON
(título, texto, autor, fecha, categoría), por lo que NO es necesario
hacer requests individuales a cada URL.

Paginación:
  - Incrementar offset por len(notas) en cada respuesta
  - Detener cuando notas está vacío o cuando hasta >= total

Output directo:
  - CSV en streaming → biobio/datos_biobio_ocde.csv
  - Lista de URLs → biobio/urls_biobio_ocde.txt  (via guardar_urls())
"""

import csv
import html
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from base_bot import BaseBot
from config import CONFIG, CSV_FIELDS

BASE_DIR = Path(__file__).resolve().parent

API_URL = "https://www.biobiochile.cl/lista/api/buscador"

# Slug de categoría primaria → tipo de pieza
TIPO_PIEZA_MAP = {
    "opinion":   "Opinión",
    "columnas":  "Opinión",
    "blog":      "Blog",
    "entrevista":"Entrevista",
}


class BotBiobio(BaseBot):
    """
    Bot que consulta la API interna de BioBío y escribe el CSV directamente.

    Al terminar, self.urls_descubiertas contiene el conjunto de URLs encontradas
    (para compatibilidad con guardar_urls() de BaseBot).
    """

    def __init__(self):
        super().__init__(medio_nombre="BioBío", timeout=20.0, sleep_seconds=0.3)

        self.session.headers.update({
            "Accept": "application/json, */*;q=0.8",
            "Referer": "https://www.biobiochile.cl/buscador.shtml?s=OCDE",
        })

        self.stats = {
            "ok":          0,
            "sin_texto":   0,
            "error_req":   0,
            "error_parse": 0,
        }

    # ------------------------------------------------------------------ #
    #  Método principal (requerido por BaseBot)                            #
    # ------------------------------------------------------------------ #

    def descubrir_urls(self, keyword: str = "ocde") -> List[str]:
        """
        Recorre la API y TAMBIÉN escribe el CSV directamente.

        Retorna la lista de URLs descubiertas (para guardar_urls()).
        El CSV queda en BASE_DIR/datos_biobio_ocde.csv.
        """
        output_csv = str(BASE_DIR / "datos_biobio_ocde.csv")
        self._log(f"Iniciando extracción BioBío (keyword: '{keyword}')")
        self._log(f"API: {API_URL}")
        self._log(f"CSV destino: {output_csv}")

        urls: List[str] = []
        flush_every = CONFIG.get("csv_flush_every", 50)

        with open(output_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            writer.writeheader()
            f.flush()

            offset = 0
            limit  = 100
            total  = None          # se conoce tras la primera respuesta
            pagina = 0

            while True:
                pagina += 1
                t_ms = int(time.time() * 1000)

                params = {
                    "limit":    limit,
                    "offset":   offset,
                    "search":   keyword,
                    "intervalo": "",
                    "orden":    "ultimas",
                    "t":        t_ms,
                }

                response = self._request_con_retry(API_URL, method="GET", params=params)

                if response is None or response.status_code != 200:
                    status = response.status_code if response else "sin respuesta"
                    self._log(f"  [pág {pagina}] Error: {status} — abortando")
                    self.stats["error_req"] += 1
                    break

                try:
                    data = response.json()
                except Exception as e:
                    self._log(f"  [pág {pagina}] JSON inválido: {e} — abortando")
                    self.stats["error_parse"] += 1
                    break

                if total is None:
                    total = int(data.get("total", 0))
                    self._log(f"  Total artículos reportados por API: {total}")

                notas = data.get("notas", [])
                hasta = int(data.get("hasta", offset + len(notas)))

                if not notas:
                    self._log(f"  [pág {pagina}] Sin más notas. Fin.")
                    break

                filas_en_pagina = 0
                for nota in notas:
                    row = self._parsear_nota(nota)
                    if row is None:
                        continue
                    writer.writerow(row)
                    urls.append(row["url"])
                    filas_en_pagina += 1
                    self.stats["ok"] += 1

                # Flush periódico
                if len(urls) % flush_every < filas_en_pagina:
                    f.flush()

                self._log(
                    f"  [pág {pagina}] offset={offset} → hasta={hasta}/{total} "
                    f"| notas={len(notas)} | acumulado={len(urls)}"
                )

                # Condición de parada
                if hasta >= total or len(notas) == 0:
                    self._log("  Paginación completa.")
                    break

                offset += len(notas)

        self.urls_descubiertas = set(urls)
        self._log_resumen(output_csv)
        return urls

    # ------------------------------------------------------------------ #
    #  Parseo de cada nota                                                 #
    # ------------------------------------------------------------------ #

    def _parsear_nota(self, nota: dict) -> Optional[Dict[str, str]]:
        """Convierte una nota del JSON de la API en un dict CSV."""
        try:
            url      = (nota.get("post_URL_https") or nota.get("post_URL") or "").strip()
            titulo   = html.unescape(nota.get("post_title") or "").strip()
            fecha    = self._normalizar_fecha(nota.get("raw_post_date") or "")
            autor    = self._extraer_autor(nota)
            seccion  = self._extraer_seccion(nota)
            tipo     = self._detectar_tipo(nota)
            extracto, texto = self._extraer_texto(nota)

            if not url:
                return None

            return {
                "medio":             "BioBío",
                "url":               url,
                "titulo":            titulo or "[Sin título]",
                "autor":             autor  or "[No identificado]",
                "fecha_publicacion": fecha  or "[Sin fecha]",
                "seccion":           seccion,
                "tipo_pieza":        tipo,
                "extracto":          extracto,
                "texto_disponible":  texto,
            }
        except Exception as e:
            self._log(f"  ⚠️  Error parseando nota ID={nota.get('ID')}: {e}")
            self.stats["error_parse"] += 1
            return None

    # ------------------------------------------------------------------ #
    #  Helpers de extracción                                               #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _normalizar_fecha(raw: str) -> str:
        """Convierte 'YYYY-MM-DD HH:MM:SS' o ISO a 'YYYY-MM-DD'."""
        if not raw:
            return ""
        m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", raw)
        if m:
            y, mo, d = m.groups()
            return f"{y}-{int(mo):02d}-{int(d):02d}"
        return raw[:10] if len(raw) >= 10 else raw

    @staticmethod
    def _extraer_autor(nota: dict) -> str:
        """Devuelve autor principal y colaboradores como string."""
        nombres = []

        autor_obj = nota.get("author") or {}
        nombre_principal = (autor_obj.get("display_name") or "").strip()
        if nombre_principal:
            nombres.append(nombre_principal)

        for colab in (nota.get("colaborators") or nota.get("coauthors") or []):
            n = (colab.get("display_name") or "").strip()
            if n and n not in nombres:
                nombres.append(n)

        return ", ".join(nombres)

    @staticmethod
    def _extraer_seccion(nota: dict) -> str:
        """Usa la categoría secundaria o primaria como sección."""
        sec = nota.get("post_category_secondary") or {}
        nombre = (sec.get("name") or "").strip()
        if nombre:
            return nombre
        prim = nota.get("post_category_primary") or {}
        return (prim.get("name") or "General").strip()

    @staticmethod
    def _detectar_tipo(nota: dict) -> str:
        """Mapea el campo 'primary' al tipo de pieza."""
        primary = (nota.get("primary") or "").lower()
        for slug, tipo in TIPO_PIEZA_MAP.items():
            if slug in primary:
                return tipo
        url = (nota.get("post_URL_https") or "").lower()
        for slug, tipo in TIPO_PIEZA_MAP.items():
            if f"/{slug}/" in url:
                return tipo
        return "Noticia"

    def _extraer_texto(self, nota: dict):
        """
        Devuelve (extracto, texto_completo) limpiando HTML con BeautifulSoup.

        Prioridad de texto_completo: post_content → post_excerpt
        Prioridad de extracto:      post_excerpt  → primeros 300 chars del texto
        """
        content_html  = nota.get("post_content")  or ""
        excerpt_html  = nota.get("post_excerpt")   or ""

        texto_completo = self._limpiar_html(content_html) if content_html else ""
        extracto_raw   = self._limpiar_html(excerpt_html) if excerpt_html else ""

        if not texto_completo:
            texto_completo = extracto_raw
            self.stats["sin_texto"] += 1

        if extracto_raw:
            extracto = extracto_raw[:300]
        elif texto_completo:
            extracto = texto_completo[:300]
        else:
            extracto = ""

        return extracto, texto_completo

    @staticmethod
    def _limpiar_html(raw_html: str) -> str:
        """Elimina tags HTML y devuelve texto plano normalizado."""
        if not raw_html:
            return ""
        soup = BeautifulSoup(raw_html, "html.parser")
        for tag in soup.find_all(["script", "style"]):
            tag.decompose()
        texto = soup.get_text(separator="\n", strip=True)
        # Colapsar líneas en blanco múltiples
        texto = re.sub(r"\n{3,}", "\n\n", texto)
        return texto.strip()

    # ------------------------------------------------------------------ #
    #  Resumen                                                             #
    # ------------------------------------------------------------------ #

    def _log_resumen(self, output_csv: str) -> None:
        s = self.stats
        total_procesados = s["ok"] + s["sin_texto"] + s["error_req"] + s["error_parse"]
        self._log("=" * 60)
        self._log(f"📊 Resumen BioBío ({total_procesados} notas procesadas)")
        self._log(f"   ✅ con texto completo  : {s['ok'] - s['sin_texto']}")
        self._log(f"   📭 solo excerpt        : {s['sin_texto']}")
        self._log(f"   ⚠️  error request       : {s['error_req']}")
        self._log(f"   ⚠️  error parse         : {s['error_parse']}")
        self._log(f"💾 CSV: {output_csv}")


# ------------------------------------------------------------------ #
#  Ejecución directa                                                   #
# ------------------------------------------------------------------ #

if __name__ == "__main__":
    print("\n" + "=" * 70)
    print("  BIOBÍO - Extracción vía API interna")
    print("=" * 70 + "\n")

    bot = BotBiobio()
    urls = bot.descubrir_urls(keyword="ocde")

    output_urls = BASE_DIR / "urls_biobio_ocde.txt"
    bot.guardar_urls(str(output_urls))

    print(f"\n✓ {len(urls)} artículos extraídos")
    print(f"  CSV  → {BASE_DIR / 'datos_biobio_ocde.csv'}")
    print(f"  URLs → {output_urls}")
    if urls:
        print("\nPrimeras 5 URLs:")
        for u in urls[:5]:
            print(f"  • {u}")
