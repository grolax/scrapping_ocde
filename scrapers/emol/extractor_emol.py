"""
Extractor Emol - Extrae datos de artículos individuales de Emol y dominios afines.

El "API de Emol" (newsapi.ecn.cl) devuelve URLs de múltiples sitios:
- www.emol.com, www.elmercurio.com, blogs.elmercurio.com, www.soychile.cl, etc.
- Cada dominio tiene HTML distinto, por eso config.py mapea selectores por dominio.

Características:
- Skip por dominio (digital.elmercurio.com tiene estructura incompatible).
- Detección de paywall (etiqueta "[Contenido bloqueado]" en lugar de basura).
- Escritura streaming del CSV (resiste crashes a mitad de corrida larga).
- Backoff adaptativo entre URLs cuando el servidor empieza a rechazar.
"""

import csv
import re
import sys
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from urllib.parse import urlparse
from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from base_bot import BaseBot
from config import CONFIG, SELECTORES, CSV_FIELDS


PAYWALL_TEXTO_BLOQUEADO = "[Contenido bloqueado]"
BASE_DIR = Path(__file__).resolve().parent


class ExtractorEmol(BaseBot):
    """Extractor de artículos para URLs descubiertas por BotEmol."""

    def __init__(self):
        self.config = CONFIG["medios"]["emol"]
        super().__init__(medio_nombre=self.config["nombre"])
        self.selectores = SELECTORES["emol"]
        self.dominios = self.selectores["dominios"]
        self.skip_domains = set(self.selectores["skip_domains"])
        self.paywall_indicators = self.selectores["paywall_indicators"]
        self.paywall_titles = set(self.selectores["paywall_titles"])
        self.fallback_selectors = self.selectores["fallback"]

        # Backoff adaptativo
        self.sleep_base = CONFIG["sleep_seconds"]
        self.sleep_max = CONFIG["max_sleep_seconds"]
        self.sleep_seconds = self.sleep_base
        self.consecutive_failures = 0

        # Stats agregadas
        self.stats = {
            "ok": 0,
            "paywall": 0,
            "skipped": 0,
            "error_request": 0,
            "error_parse": 0,
        }
        self._error_logged = {"error_request": False, "error_parse": False}
        self._skip_logged = set()

        self._log(f"📄 Extractor {self.medio_nombre} inicializado")

    def descubrir_urls(self, keyword: str = "ocde"):
        raise NotImplementedError("ExtractorEmol no descubre URLs. Usa BotEmol.descubrir_urls()")

    # -------- API pública --------

    def procesar_urls(self, urls: List[str], output_csv: str = "datos_emol_ocde.csv") -> None:
        """Procesa URLs y escribe CSV en streaming."""
        urls = [self._normalizar_url(u) for u in urls]
        total = len(urls)
        self._log(f"🔄 Procesando {total} URLs (streaming a {output_csv})")

        flush_every = CONFIG["csv_flush_every"]

        with open(output_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            writer.writeheader()
            f.flush()

            for idx, url in enumerate(urls, 1):
                if self._should_skip(url):
                    self.stats["skipped"] += 1
                    self._log_skip_once(url)
                    continue

                try:
                    dato = self._extraer_articulo(url)
                except Exception as e:
                    self.stats["error_parse"] += 1
                    if not self._error_logged["error_parse"]:
                        self._log(f"⚠️  Error de parsing en {url[:80]}: {e} (futuros silenciados)")
                        self._error_logged["error_parse"] = True
                    self._bump_sleep()
                    continue

                if dato is None:
                    self.stats["error_request"] += 1
                    if not self._error_logged["error_request"]:
                        self._log(f"⚠️  Error de request en {url[:80]} (futuros silenciados)")
                        self._error_logged["error_request"] = True
                    self._bump_sleep()
                    continue

                writer.writerow(dato)
                self._reset_sleep()

                if idx % flush_every == 0:
                    f.flush()
                if idx % 50 == 0 or idx == total:
                    self._log(
                        f"[{idx:04d}/{total}] ok={self.stats['ok']} "
                        f"paywall={self.stats['paywall']} skip={self.stats['skipped']} "
                        f"err={self.stats['error_request'] + self.stats['error_parse']} "
                        f"sleep={self.sleep_seconds:.1f}s"
                    )

        self._log_resumen(total, output_csv)

    # -------- Pipeline interno --------

    @staticmethod
    def _normalizar_url(url: str) -> str:
        """Fuerza https://. www.emol.com rechaza HTTP a nivel TCP; otros lo aceptan/redirigen."""
        if url.startswith("http://"):
            return "https://" + url[len("http://"):]
        return url

    def _should_skip(self, url: str) -> bool:
        try:
            netloc = urlparse(url).netloc
        except Exception:
            return False

        # Skip por dominio (SSL expirado, estructura incompatible, etc.)
        if netloc in self.skip_domains:
            return True

        # Skip por patrón en la URL (redirect a login, paywall duro, etc.)
        skip_patterns = self.selectores.get("skip_url_patterns", [])
        if any(pat in url for pat in skip_patterns):
            return True

        return False

    def _log_skip_once(self, url: str) -> None:
        netloc = urlparse(url).netloc
        if netloc not in self._skip_logged:
            self._skip_logged.add(netloc)
            self._log(f"🚫 Saltando dominio {netloc} (no soportado, primer caso: {url[:80]})")

    def _extraer_articulo(self, url: str) -> Optional[Dict[str, str]]:
        response = self._request_con_retry(url=url, method="GET")
        if response is None or response.status_code != 200:
            return None

        soup = BeautifulSoup(response.text, "html.parser")
        domain = urlparse(url).netloc
        sels = self.dominios.get(domain, self.fallback_selectors)

        titulo = self._extraer_campo(soup, sels["titulo"])
        autor = self._extraer_campo(soup, sels["autor"])
        fecha = self._extraer_fecha(soup, sels["fecha"])
        contenido_elem = self._buscar_contenedor(soup, sels["contenido"])

        extracto, texto_completo = self._extraer_texto_cuerpo(contenido_elem)

        es_paywall = self._es_paywall(titulo, texto_completo)
        if es_paywall:
            extracto = PAYWALL_TEXTO_BLOQUEADO
            texto_completo = PAYWALL_TEXTO_BLOQUEADO
            self.stats["paywall"] += 1
        else:
            self.stats["ok"] += 1

        seccion = self._extraer_seccion(soup, url)
        tipo_pieza = self._detectar_tipo_pieza(url, soup)

        return {
            "medio": self.medio_nombre,
            "url": url,
            "titulo": titulo or "[Sin título]",
            "autor": autor or "[No identificado]",
            "fecha_publicacion": fecha or "[Sin fecha]",
            "seccion": seccion,
            "tipo_pieza": tipo_pieza,
            "extracto": extracto,
            "texto_disponible": texto_completo,
        }

    # -------- Extracción de campos --------

    def _extraer_campo(self, soup: BeautifulSoup, selectores: List[str]) -> str:
        """Itera selectores; primer match no vacío gana. Lee text/content/datetime según tag."""
        for sel in selectores:
            try:
                elem = soup.select_one(sel)
            except Exception:
                continue
            if not elem:
                continue
            valor = self._valor_de_elemento(elem)
            if valor:
                return valor
        return ""

    @staticmethod
    def _valor_de_elemento(elem) -> str:
        tag = elem.name.lower() if elem.name else ""
        if tag == "meta":
            return (elem.get("content") or "").strip()
        if tag == "time":
            dt = elem.get("datetime")
            if dt:
                return dt.strip()
            return elem.get_text(strip=True)
        return elem.get_text(strip=True)

    def _extraer_fecha(self, soup: BeautifulSoup, selectores: List[str]) -> str:
        """Extrae fecha y normaliza a YYYY-MM-DD."""
        raw = self._extraer_campo(soup, selectores)
        if raw:
            iso = self._normalizar_fecha_iso(raw)
            if iso:
                return iso

        # Fallback: regex sobre cualquier span con clase típica
        for span in soup.find_all("span", class_=["date", "news-date", "publish-date"]):
            texto = span.get_text(strip=True)
            match = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", texto)
            if match:
                day, month, year = match.groups()
                return f"{year}-{int(month):02d}-{int(day):02d}"
        return ""

    @staticmethod
    def _normalizar_fecha_iso(raw: str) -> str:
        """Acepta 'YYYY-MM-DD...', 'YYYY-MM-DDTHH:MM:SS', 'YYYY/MM/DD', etc. Retorna 'YYYY-MM-DD' o ''."""
        # Caso ISO directo
        match = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", raw)
        if match:
            year, month, day = match.groups()
            return f"{year}-{int(month):02d}-{int(day):02d}"
        # Caso DD/MM/YYYY
        match = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", raw)
        if match:
            day, month, year = match.groups()
            return f"{year}-{int(month):02d}-{int(day):02d}"
        return ""

    def _buscar_contenedor(self, soup: BeautifulSoup, selectores: List[str]):
        for sel in selectores:
            try:
                elem = soup.select_one(sel)
            except Exception:
                continue
            if elem:
                return elem
        return None

    @staticmethod
    def _extraer_texto_cuerpo(contenedor) -> Tuple[str, str]:
        if not contenedor:
            return "", ""
        parrafos = contenedor.find_all("p")
        if parrafos:
            textos = [p.get_text(strip=True) for p in parrafos if p.get_text(strip=True)]
            if textos:
                extracto = " ".join(textos[:2])[:300]
                completo = "\n\n".join(textos)
                return extracto, completo
        # Fallback: el contenedor usa <br> u otro separador (caso Emol)
        texto = contenedor.get_text(separator=" ", strip=True)
        if not texto:
            return "", ""
        return texto[:300], texto

    # -------- Paywall --------

    def _es_paywall(self, titulo: str, contenido: str) -> bool:
        if titulo in self.paywall_titles:
            return True
        cuerpo = f"{titulo} {contenido}"
        return any(ind in cuerpo for ind in self.paywall_indicators)

    # -------- Sección y tipo --------

    def _extraer_seccion(self, soup: BeautifulSoup, url: str) -> str:
        breadcrumb = soup.find("ol", class_="breadcrumb")
        if breadcrumb:
            items = breadcrumb.find_all("li")
            if len(items) > 1:
                texto = items[-2].get_text(strip=True)
                if texto:
                    return texto

        meta_section = soup.find("meta", property="article:section")
        if meta_section and meta_section.get("content"):
            return meta_section["content"].strip()

        partes = urlparse(url).path.strip("/").split("/")
        if partes and partes[0]:
            return partes[0].replace("-", " ").title()
        return "General"

    @staticmethod
    def _detectar_tipo_pieza(url: str, soup: BeautifulSoup) -> str:
        url_low = url.lower()
        if "opinion" in url_low or "columna" in url_low or "/opinion/" in url_low:
            return "Opinión"
        if "blog" in url_low:
            return "Blog"

        meta_section = soup.find("meta", property="article:section")
        if meta_section:
            sec = (meta_section.get("content") or "").lower()
            if "opin" in sec or "columna" in sec:
                return "Opinión"
            if "blog" in sec:
                return "Blog"
        return "Noticia"

    # -------- Backoff adaptativo --------

    def _bump_sleep(self) -> None:
        self.consecutive_failures += 1
        prev = self.sleep_seconds
        self.sleep_seconds = min(self.sleep_seconds * 2, self.sleep_max)
        if self.sleep_seconds == self.sleep_max and prev != self.sleep_max:
            self._log(f"⏱️  Backoff llegó al cap ({self.sleep_max}s) tras {self.consecutive_failures} fallos seguidos")

    def _reset_sleep(self) -> None:
        if self.consecutive_failures > 0:
            self.consecutive_failures = 0
            self.sleep_seconds = self.sleep_base

    # -------- Resumen --------

    def _log_resumen(self, total: int, output_csv: str) -> None:
        s = self.stats
        self._log("=" * 60)
        self._log(f"📊 Resumen extracción {self.medio_nombre} ({total} URLs)")
        self._log(f"   ✅ ok               : {s['ok']}")
        self._log(f"   🔒 paywall (marcado): {s['paywall']}")
        self._log(f"   🚫 skipped (dominio): {s['skipped']}")
        self._log(f"   ⚠️  error request    : {s['error_request']}")
        self._log(f"   ⚠️  error parse      : {s['error_parse']}")
        self._log(f"💾 CSV: {output_csv}")


if __name__ == "__main__":
    from emol.bot_emol import BotEmol

    print("\n" + "=" * 70)
    print("  EMOL - Descubrimiento y Extracción")
    print("=" * 70)

    bot = BotEmol()
    urls = bot.descubrir_urls(keyword="ocde")

    if not urls:
        print("⚠️  No se descubrieron URLs. Abortando.")
    else:
        bot.guardar_urls(str(BASE_DIR / "urls_emol_ocde.txt"))
        extractor = ExtractorEmol()
        extractor.procesar_urls(urls, output_csv=str(BASE_DIR / "datos_emol_ocde.csv"))
