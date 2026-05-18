"""
Bot Emol - Descubre URLs de noticias sobre OCDE en Emol y sus secciones.

Usa el API de búsqueda de Emol (Elasticsearch) que captura múltiples fuentes:
- emol (portal principal)
- inversiones
- mediosregionales
- legal
- campo
- blogs
- guioteca
- elmercurio-digital
- emoltv
- lasegundaprint
- revistalibros
- mercuriodeportes
"""

import json
import sys
from datetime import date
from pathlib import Path
from typing import List, Dict, Any
from urllib.parse import urlparse

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from base_bot import BaseBot
from config import CONFIG, SELECTORES


BASE_DIR = Path(__file__).resolve().parent


class BotEmol(BaseBot):
    """
    Bot para descubrir URLs de noticias sobre OCDE en Emol.

    Utiliza el API de búsqueda de Emol (newsapi.ecn.cl) que implementa
    Elasticsearch con paginación por from/size.
    """

    def __init__(self):
        """Inicializa el bot con configuración de Emol."""
        self.config = CONFIG["medios"]["emol"]
        medio_nombre = self.config["nombre"]
        super().__init__(medio_nombre=medio_nombre)
        self.api_url = self.config["api_url"]
        self.sources = self.config["sources"]
        self.page_size = self.config["page_size"]

        # Headers específicos para Emol API (requiere origin y referer)
        self.session.headers.update({
            "Origin": "https://www.emol.com",
            "Referer": "https://www.emol.com/",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Sec-Fetch-Site": "cross-site",
            "Sec-Fetch-Mode": "cors",
        })

        self._log(f"🤖 Bot {self.medio_nombre} inicializado")

    def descubrir_urls(self, keyword: str = "ocde") -> List[str]:
        """
        Descubre todas las URLs sobre el keyword en Emol.

        Args:
            keyword: Término de búsqueda (default: "ocde")

        Returns:
            Lista de URLs descubiertas
        """
        self._log(f"🔍 Iniciando descubrimiento en {self.medio_nombre} (keyword: {keyword})")

        urls_encontradas = set()
        from_offset = 0

        while True:
            try:
                # Construir URL del API con paginación
                api_endpoint = f"{self.api_url}/{','.join(self.sources)}"

                params = {
                    "q": keyword,
                    "size": self.page_size,
                    "from": from_offset,
                    "fechaPublicacion": date.today().isoformat(),
                }

                response = self._request_con_retry(
                    url=api_endpoint,
                    method="GET",
                    params=params
                )

                if response.status_code != 200:
                    self._log(f"⚠️  Status {response.status_code} en offset {from_offset}")
                    break

                data = response.json()

                # Extraer hits del response de Elasticsearch
                hits = data.get("hits", {}).get("hits", [])

                if not hits:
                    self._log(f"✅ Fin de resultados (offset: {from_offset})")
                    break

                # Procesar cada artículo
                for hit in hits:
                    source = hit.get("_source", {})

                    # Emol devuelve la URL en el campo "permalink"
                    url = source.get("permalink")

                    if url and url.startswith("/"):
                        url = f"{self.config['url_base']}{url}"

                    if url and url not in urls_encontradas:
                        urls_encontradas.add(url)

                urls_nuevas = len(hits)
                self._log(
                    f"[Offset {from_offset:05d}] URLs encontradas: {urls_nuevas} | "
                    f"Total acumulado: {len(urls_encontradas)}"
                )

                # Avanzar paginación
                from_offset += self.page_size

            except json.JSONDecodeError as e:
                self._log(f"❌ Error parsing JSON en offset {from_offset}: {e}")
                break
            except Exception as e:
                self._log(f"❌ Error en offset {from_offset}: {e}")
                # Continuar con siguiente offset
                from_offset += self.page_size
                if from_offset > 10000:  # Límite de seguridad
                    break

        self._log(f"✅ Descubrimiento completado: {len(urls_encontradas)} URLs")

        # Filtro de dominios incompatibles (defensa secundaria; el extractor también filtra)
        skip_domains = set(SELECTORES["emol"].get("skip_domains", []))
        if skip_domains:
            urls_filtradas = [u for u in urls_encontradas if urlparse(u).netloc not in skip_domains]
            descartadas = len(urls_encontradas) - len(urls_filtradas)
            if descartadas > 0:
                self._log(f"🚫 Filtradas {descartadas} URLs de dominios ignorados ({', '.join(sorted(skip_domains))})")
            self.urls_descubiertas = set(urls_filtradas)
            return urls_filtradas

        self.urls_descubiertas = urls_encontradas
        return list(urls_encontradas)


if __name__ == "__main__":
    bot = BotEmol()
    urls = bot.descubrir_urls(keyword="ocde")
    bot.guardar_urls(str(BASE_DIR / "urls_emol_ocde.txt"))
    print(f"\n📊 Total de URLs descubiertas: {len(urls)}")
    print("\nPrimeras 5 URLs:")
    for url in list(urls)[:5]:
        print(f"  • {url}")
