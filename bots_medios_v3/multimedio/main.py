#!/usr/bin/env python3
# VERSIÓN 2 — Mejoras sobre scraping_ocde_chile.py
# Cambios principales: Google News sitemaps, páginas de tag, reintentos,
# log de errores, modo resume, extracción HTML para LT y BioBio,
# estadísticas detalladas, fix MENTION_RE, tipo_pieza mejorado.
from __future__ import annotations

import asyncio
import argparse
import csv
import html
import json
import re
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit

import requests


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "es-CL,es;q=0.9,en;q=0.8"}
DEFAULT_TIMEOUT_SECONDS = 15.0
DEFAULT_SLEEP_SECONDS = 0.05
DEFAULT_MAX_RETRIES = 3
DEFAULT_MAX_WORKERS = 12
DEFAULT_DISCOVERY_WORKERS = 6
NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
NS_NEWS = {"news": "http://www.google.com/schemas/sitemap-news/0.9"}
# Combinación de namespaces: se usa al buscar elementos <news:*> dentro de un <sm:url>.
NS_COMBINED = {**NS, **NS_NEWS}
LATERCERA_TAG_URL = "https://www.latercera.com/etiqueta/ocde/"
LATERCERA_TAG_API_URL = (
    "https://www.latercera.com/pf/api/v3/content/fetch/story-feed-tag-fetch"
)
ELMOSTRADOR_CLAVES_URL = "https://www.elmostrador.cl/claves/ocde/"
EMOL_NEWS_SITEMAP = "https://www.emol.com/sitemap/sitemap-google-news.xml"
BIOBIO_NEWS_SITEMAP = "https://www.biobiochile.cl/static/news-sitemap.xml"
BIOBIO_TAG_URL = "https://www.biobiochile.cl/lista/tag/ocde"
EMOL_SEARCH_URL = "https://www.emol.com/noticias/buscar/"
DEFAULT_DOMAIN_INTERVALS = {
    "emol.com": 0.18,
    "biobiochile.cl": 0.18,
    "latercera.com": 0.15,
    "elmostrador.cl": 0.22,
    "ciperchile.cl": 0.22,
}
# \b al inicio de OCDE y OECD evita matchear dentro de otras palabras (ej: FOECD).
MENTION_RE = re.compile(
    r"\bOCDE\b|\bOECD\b|Organizaci[oó]n para la Cooperaci[oó]n y el Desarrollo Econ[oó]mic(?:o|os)",
    re.IGNORECASE,
)
SENTENCE_TAG_RE = re.compile(r"<[^>]+>")
SCRIPT_RE = re.compile(
    r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)
META_RE_TEMPLATE = (
    r"<meta[^>]+(?:property|name)=[\"']{key}[\"'][^>]+content=[\"']([^\"']+)[\"'][^>]*>"
)
URL_KEYWORD_PATTERNS = [
    "ocde",
    "oecd",
    "cooperacion-y-el-desarrollo-econom",
    "cooperation-and-development",
]
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}
NO_RETRY_STATUS_CODES = {403, 404, 410}
CSV_FIELDS = [
    "medio",
    "url",
    "titulo",
    "autor",
    "fecha_publicacion",
    "seccion",
    "tipo_pieza",
    "extracto",
    "texto_disponible",
]
PROVIDER_ORDER = (
    "emol",
    "emol_search",
    "biobio",
    "biobio_tag",
    "ciper",
    "latercera",
    "elmostrador",
)
_THREAD_LOCAL = threading.local()
_LOG_LOCK = threading.Lock()


@dataclass(frozen=True)
class RuntimeConfig:
    """Config runtime compartida por discovery y extracción."""

    sleep_seconds: float
    timeout_seconds: float
    max_retries: int
    rate_limiter: "DomainRateLimiter"


@dataclass
class WorkerResult:
    """Resultado unitario de una tarea de extracción."""

    status: str
    url: str
    row: dict[str, str] | None = None
    error_type: str = ""
    error_detail: str = ""


class DomainRateLimiter:
    """Rate limiter simple por dominio usando reservas de slots con reloj monotónico."""

    _BACKOFF_FACTOR = 1.8
    _RECOVERY_FACTOR = 0.94
    _MIN_INTERVAL_FLOOR = 0.05
    _MAX_INTERVAL_CEILING = 4.0

    def __init__(
        self, min_interval_by_domain: dict[str, float], fallback_interval: float
    ) -> None:
        self.min_interval_by_domain = dict(min_interval_by_domain)
        self.fallback_interval = max(0.0, fallback_interval)
        self._lock = threading.Lock()
        self._next_allowed: dict[str, float] = {}
        self._current_interval: dict[str, float] = {}

    def wait(self, url: str) -> None:
        key = self._domain_key(url)
        interval = self._current_interval.get(
            key, self.min_interval_by_domain.get(key, self.fallback_interval)
        )
        if interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            allowed_at = self._next_allowed.get(key, now)
            wait_seconds = max(0.0, allowed_at - now)
            self._next_allowed[key] = max(now, allowed_at) + interval
        if wait_seconds > 0:
            time.sleep(wait_seconds)

    def penalize(self, url: str) -> None:
        """Baja la agresividad tras un bloqueo o error retryable."""
        key = self._domain_key(url)
        base_interval = self.min_interval_by_domain.get(key, self.fallback_interval)
        with self._lock:
            current = self._current_interval.get(key, base_interval)
            current = max(current, base_interval)
            self._current_interval[key] = min(
                self._MAX_INTERVAL_CEILING,
                max(self._MIN_INTERVAL_FLOOR, current * self._BACKOFF_FACTOR),
            )

    def reward(self, url: str) -> None:
        """Recupera agresividad gradualmente tras respuestas exitosas."""
        key = self._domain_key(url)
        base_interval = self.min_interval_by_domain.get(key, self.fallback_interval)
        with self._lock:
            current = self._current_interval.get(key, base_interval)
            current = max(base_interval, current)
            next_interval = max(base_interval, current * self._RECOVERY_FACTOR)
            self._current_interval[key] = max(self._MIN_INTERVAL_FLOOR, next_interval)

    @staticmethod
    def _domain_key(url: str) -> str:
        netloc = urlsplit(url).netloc.lower()
        root = ET.fromstring(xml_text)
        rows: list[dict[str, str]] = []
        for url_el in root.findall(".//sm:url", NS):
            loc = url_el.findtext("sm:loc", default="", namespaces=NS)
            lastmod = url_el.findtext("sm:lastmod", default="", namespaces=NS)
            if loc:
                rows.append({"loc": loc.strip(), "lastmod": lastmod.strip()})
        return rows


    def parse_xml_sitemaps(xml_text: str) -> list[dict[str, str]]:
        """Extrae <loc>/<lastmod> de un sitemap índice (sitemapindex)."""
        root = ET.fromstring(xml_text)
        rows: list[dict[str, str]] = []
        for sitemap_el in root.findall(".//sm:sitemap", NS):
            loc = sitemap_el.findtext("sm:loc", default="", namespaces=NS)
            lastmod = sitemap_el.findtext("sm:lastmod", default="", namespaces=NS)
            if loc:
                rows.append({"loc": loc.strip(), "lastmod": lastmod.strip()})
        return rows


    def parse_news_sitemap(xml_text: str) -> list[dict[str, str]]:
        """Parsea un Google News sitemap (<news:news> bajo cada <sm:url>)."""
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return []
        rows: list[dict[str, str]] = []
        found_news = False
        for url_el in root.findall(".//sm:url", NS_COMBINED):
            news_el = url_el.find("news:news", NS_COMBINED)
            loc = url_el.findtext("sm:loc", default="", namespaces=NS_COMBINED).strip()
            lastmod = url_el.findtext(
                "sm:lastmod", default="", namespaces=NS_COMBINED
            ).strip()
            title = ""
            pub_date = ""
            keywords = ""
            if news_el is not None:
                found_news = True
                title = (
                    news_el.findtext("news:title", default="", namespaces=NS_COMBINED) or ""
                ).strip()
                pub_date = (
                    news_el.findtext(
                        "news:publication_date", default="", namespaces=NS_COMBINED
                    )
                    or ""
                ).strip()
                keywords = (
                    news_el.findtext("news:keywords", default="", namespaces=NS_COMBINED)
                    or ""
                ).strip()
            if loc:
                rows.append(
                    {
                        "loc": loc,
                        "lastmod": lastmod,
                        "title": title,
                        "publication_date": pub_date,
                        "keywords": keywords,
                    }
                )
        return rows if found_news else []


    def news_row_mentions_ocde(row: dict[str, str]) -> bool:
        """True si el título o los keywords del news sitemap mencionan OCDE/OECD."""
        text = " ".join([row.get("title", ""), row.get("keywords", "")])
        return bool(MENTION_RE.search(text))


    def url_keyword_candidate(url: str) -> bool:
        """Heurística: la URL contiene alguna pista OCDE/OECD en su path."""
        key = normalize_key(urlsplit(url).path)
        return any(
            pattern in key.replace(" ", "-") or pattern in url.lower()
            for pattern in URL_KEYWORD_PATTERNS
        )


    def looks_like_elmostrador_article(url: str) -> bool:
        """True si la URL de El Mostrador tiene forma de artículo (no tag, autor, etc.)."""
        parsed = urlsplit(url)
        path = parsed.path.lower()
        if "elmostrador.cl" not in parsed.netloc.lower():
            return False
        if not re.search(r"/(?:19|20)\d{2}/", path):
            return False
        if any(
            marker in path
            for marker in (
                "/claves/",
                "/tag/",
                "/author/",
                "/category/",
                "/wp-content/",
                "/_templates/",
            )
        ):
            return False
        if re.search(r"\.(?:jpg|jpeg|png|gif|webp|svg|xml|pdf)$", path):
            return False
        return True
        r"[_-]((?:19|20)\d{2})(?:[_\-.]|$)",
        r"((?:19|20)\d{2})",
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return int(match.group(1))
    return None


def parse_iso_date(value: str | None) -> date | None:
    """Parsea fecha ISO (primeros 10 chars) o devuelve None."""
    if not value:
        return None
    token = (value or "").strip()[:10]
    try:
        return date.fromisoformat(token)
    except ValueError:
        return None


def infer_medio(url: str) -> str:
    """Deriva el medio a partir del netloc."""
    netloc = urlsplit(url).netloc.lower()
    if "biobiochile.cl" in netloc:
        return "BioBioChile"
    if "latercera.com" in netloc:
        return "La Tercera"
    if "elmostrador.cl" in netloc:
        return "El Mostrador"
    if "ciperchile.cl" in netloc:
        return "CIPER"
    if "emol.com" in netloc:
        return "Emol"
    return netloc


def infer_piece_type(url: str, article_section: str, title: str) -> str:
    """Clasifica el artículo como noticia, columna, opinión, editorial, carta o tribuna."""
    path = urlsplit(url).path.lower()
    url_lower = url.lower()
    section = normalize_key(article_section)
    title_key = normalize_key(title)
    if "/editorial/" in path:
        return "editorial"
    if "/cartas/" in path or "/cartas-al-director/" in path:
        return "carta"
    if "/columnas/" in path or "columna" in section or "columnas" in section:
        return "columna"
    if "/opinion/tu-voz/" in path or "/tribuna/" in path or "tribuna" in title_key:
        return "tribuna"
    if "/opinion/" in path:
        return "opinión"
    # Reglas específicas por medio.
    if "latercera.com" in url_lower:
        if "/paula/columnas/" in path or "/que-pasa/" in path:
            return "columna"
    if "biobiochile.cl" in url_lower:
        if "/radio/opinion/" in path:
            return "opinión"
    if "editorial" in section:
        return "editorial"
    return "noticia"


def in_requested_range(day: date | None, start_year: int, end_date: date) -> bool:
    """True si la fecha cae en [start_year, end_date] o es None (desconocida)."""
    if day is None:
        return True
    return day.year >= start_year and day <= end_date


def _coerce_runtime(runtime: RuntimeConfig | None) -> RuntimeConfig:
    """Entrega un runtime válido cuando se usan helpers fuera del flujo principal."""
    return runtime or build_runtime_config()


def _request(
    session: requests.Session,
    url: str,
    *,
    mode: str,
    runtime: RuntimeConfig,
    params: dict[str, str] | None = None,
    canonicalize: bool = True,
) -> str | dict:
    """Ejecuta una request HTTP bajo timeout y rate limiting compartidos."""
    request_url = canonicalize_url(url) if canonicalize else url.strip()
    runtime.rate_limiter.wait(request_url)
    response = session.get(
        request_url, params=params, headers=HEADERS, timeout=runtime.timeout_seconds
    )
    try:
        response.raise_for_status()
    except requests.HTTPError:
        if getattr(response, "status_code", None) in RETRY_STATUS_CODES:
            runtime.rate_limiter.penalize(request_url)
        raise
    runtime.rate_limiter.reward(request_url)
    if mode == "json":
        return response.json()
    if mode == "xml":
        response.encoding = "utf-8"
        return response.text
    response.encoding = response.apparent_encoding or response.encoding or "utf-8"
    return response.text


def fetch(
    url: str,
    session: requests.Session,
    runtime: RuntimeConfig | None = None,
    *,
    canonicalize: bool = True,
) -> str:
    """Descarga HTML con codificación detectada (cortesía de requests.apparent_encoding)."""
    return str(
        _request(
            session,
            url,
            mode="html",
            runtime=_coerce_runtime(runtime),
            canonicalize=canonicalize,
        )
    )


def fetch_xml(
    url: str,
    session: requests.Session,
    runtime: RuntimeConfig | None = None,
    *,
    canonicalize: bool = True,
) -> str:
    """Descarga texto forzando UTF-8 (para sitemaps XML)."""
    return str(
        _request(
            session,
            url,
            mode="xml",
            runtime=_coerce_runtime(runtime),
            canonicalize=canonicalize,
        )
    )


def fetch_json(
    url: str,
    session: requests.Session,
    params: dict[str, str] | None = None,
    runtime: RuntimeConfig | None = None,
    *,
    canonicalize: bool = True,
) -> dict:
    """Descarga y parsea JSON (para APIs internas como la de La Tercera)."""
    payload = _request(
        session,
        url,
        mode="json",
        params=params,
        runtime=_coerce_runtime(runtime),
        canonicalize=canonicalize,
    )
    return payload if isinstance(payload, dict) else {}


def _should_retry(exc: Exception) -> bool:
    """Clasifica una excepción como recuperable (timeout/connection/5xx/429) o no."""
    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True
    if isinstance(exc, requests.HTTPError):
        status = getattr(exc.response, "status_code", None)
        if status in NO_RETRY_STATUS_CODES:
            return False
        return status in RETRY_STATUS_CODES
    return False


def fetch_with_retry(
    url: str,
    session: requests.Session,
    mode: str = "html",
    max_retries: int | None = None,
    params: dict[str, str] | None = None,
    runtime: RuntimeConfig | None = None,
    *,
    canonicalize: bool = True,
) -> str | dict:
    """Wrapper sobre fetch/fetch_xml/fetch_json con backoff exponencial 1s/2s/4s."""
    runtime = _coerce_runtime(runtime)
    retries = max(1, max_retries or runtime.max_retries)
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            if mode == "xml":
                return fetch_xml(
                    url, session, runtime=runtime, canonicalize=canonicalize
                )
            if mode == "json":
                return fetch_json(
                    url,
                    session,
                    params=params,
                    runtime=runtime,
                    canonicalize=canonicalize,
                )
            return fetch(url, session, runtime=runtime, canonicalize=canonicalize)
        except Exception as exc:
            last_exc = exc
            if not _should_retry(exc) or attempt >= retries:
                raise
            time.sleep(2 ** (attempt - 1))
    if last_exc is not None:
        raise last_exc
    return ""


def log_error(log_path: Path | None, url: str, error_type: str, detail: str) -> None:
    """Añade una línea al log de errores: timestamp | url | tipo | detalle."""
    if log_path is None:
        return
    log_path.parent.mkdir(parents=True, exist_ok=True)
    line = f"{datetime.now().isoformat(timespec='seconds')} | {url} | {error_type} | {detail}\n"
    with _LOG_LOCK:
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(line)


def log_progress(message: str) -> None:
    """Imprime un log de progreso con timestamp para seguir el pipeline."""
    line = f"{datetime.now().isoformat(timespec='seconds')} | {message}"
    with _LOG_LOCK:
        print(line, flush=True)


def parse_xml_locs(xml_text: str) -> list[dict[str, str]]:
    """Extrae <loc>/<lastmod> de un sitemap de URLs."""
    json_ld_nodes = parse_json_ld_blocks(html_text)
    article = first_article_schema(json_ld_nodes)
    medio = infer_medio(url)

    title = normalize_text(str(article.get("headline", ""))) or find_meta(
        html_text, "og:title"
    )
    description = (
        normalize_text(str(article.get("description", "")))
        or find_meta(html_text, "description")
        or find_meta(html_text, "og:description")
    )
    author = parse_author(article.get("author")) or find_meta(html_text, "author")
    date_published = normalize_text(str(article.get("datePublished", ""))) or find_meta(
        html_text, "article:published_time"
    )
    raw_section = article.get("articleSection")
    if isinstance(raw_section, list):
        article_section = "; ".join(
            normalize_text(str(item)) for item in raw_section if item
        )
    else:
        article_section = normalize_text(str(raw_section))

    body_from_json = article.get("articleBody")
    body_text = normalize_text(str(body_from_json)) if body_from_json else ""
    page_tags = collect_page_tags(html_text)

    metadata_probe = " ".join(
        item
        for item in [
            title,
            description,
            author,
            date_published,
            article_section,
            page_tags,
            body_text,
        ]
        if item
    )
    if metadata_probe and not MENTION_RE.search(metadata_probe) and not MENTION_RE.search(html_text):
        return None

    site_body_text = ""
    site_excerpt = ""
    if not body_text or not description or not article_section:
        site_body_text, site_excerpt = extract_text_by_site(url, html_text)
    if not body_text:
        body_text = site_body_text
    if not article_section:
        article_section = find_meta(html_text, "article:section")
    if not article_section:
        article_section = find_meta(html_text, "section")
    if not article_section:
        article_section = find_meta(html_text, "og:section")

    if medio == "Emol" and not author:
        match = re.search(
            r'info-notaemol-porfecha">\s*([^<]+)\|\s*<a[^>]*>Por\s*([^<]+)</a>',
            html_text,
            re.DOTALL,
        )
        if match:
            date_published = normalize_text(match.group(1))
            author = normalize_text(match.group(2))

    if medio == "El Mostrador" and not date_published:
        match = re.search(
            r'<time class="d-the-single__date[^"]*" datetime="([^"]+)"', html_text
        )
        if match:
            date_published = normalize_text(match.group(1))

    excerpt = description or site_excerpt
    if site_excerpt and (
        not excerpt
        or normalize_key(excerpt) == normalize_key(title)
        or "medio de investigación periodística independiente" in excerpt.lower()
    ):
        excerpt = site_excerpt

    excerpt = trim_site_artifacts(excerpt, medio)
    body_text = trim_site_artifacts(body_text, medio)

    combined = " ".join(item for item in [title, excerpt, body_text] if item)
    if not combined or not MENTION_RE.search(combined):
        return None

    return {
        "medio": medio,
        "url": canonicalize_url(url),
        "titulo": title,
        "autor": author,
        "fecha_publicacion": date_published,
        "seccion": article_section,
        "tipo_pieza": infer_piece_type(url, article_section, title),
        "extracto": excerpt,
        "texto_disponible": body_text or excerpt,
    }


def looks_like_elmostrador_article(url: str) -> bool:
    """True si la URL de El Mostrador tiene forma de artículo (no tag, autor, etc.)."""
    parsed = urlsplit(url)
    path = parsed.path.lower()
    if "elmostrador.cl" not in parsed.netloc.lower():
        return False
    if not re.search(r"/(?:19|20)\d{2}/", path):
        return False
    if any(
        marker in path
        for marker in (
            "/claves/",
            "/tag/",
            "/author/",
            "/category/",
            "/wp-content/",
            "/_templates/",
        )
    ):
        return False
    if re.search(r"\.(?:jpg|jpeg|png|gif|webp|svg|xml|pdf)$", path):
        return False
    return True


def looks_like_elmostrador_article(url: str) -> bool:
    """True si la URL de El Mostrador tiene forma de artículo (no tag, autor, etc.)."""
    parsed = urlsplit(url)
    path = parsed.path.lower()
    if "elmostrador.cl" not in parsed.netloc.lower():
        return False
    if not re.search(r"/(?:19|20)\d{2}/", path):
        return False
    if any(
        marker in path
        for marker in (
            "/claves/",
            "/tag/",
            "/author/",
            "/category/",
            "/wp-content/",
            "/_templates/",
        )
    ):
        return False
    if re.search(r"\.(?:jpg|jpeg|png|gif|webp|svg|xml|pdf)$", path):
        return False
    return True


def parse_json_ld_blocks(html_text: str) -> list[dict]:
    """Extrae y parsea todos los bloques <script type='application/ld+json'> del HTML."""
    items: list[dict] = []
    for block in SCRIPT_RE.findall(html_text):
        raw = html.unescape(block).strip()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        items.extend(flatten_json_ld(payload))
    return items


def flatten_json_ld(payload: object) -> list[dict]:
    """Aplana estructuras JSON-LD anidadas (incluye @graph) a una lista de dicts."""
    if isinstance(payload, dict):
        items = [payload]
        if isinstance(payload.get("@graph"), list):
            for node in payload["@graph"]:
                items.extend(flatten_json_ld(node))
        return items
    if isinstance(payload, list):
        items: list[dict] = []
        for node in payload:
            items.extend(flatten_json_ld(node))
        return items
    return []


def first_article_schema(nodes: list[dict]) -> dict:
    """Devuelve el primer nodo JSON-LD cuyo @type contiene 'Article'."""
    for node in nodes:
        node_type = node.get("@type", "")
        types = node_type if isinstance(node_type, list) else [node_type]
        if any("Article" in str(item) for item in types):
            return node
    return {}


def find_meta(html_text: str, key: str) -> str:
    """Busca el content de un <meta property/name='{key}'> en el HTML."""
    pattern = META_RE_TEMPLATE.format(key=re.escape(key))
    match = re.search(pattern, html_text, re.IGNORECASE)
    return html.unescape(match.group(1)).strip() if match else ""


def find_meta_values(html_text: str, key: str) -> list[str]:
    """Busca todos los content de <meta property/name='{key}'> en el HTML."""
    pattern = META_RE_TEMPLATE.format(key=re.escape(key))
    return [html.unescape(value).strip() for value in re.findall(pattern, html_text, re.IGNORECASE)]


def collect_page_tags(html_text: str) -> str:
    """Agrupa metadatos tipo tags/keywords en un texto normalizado único."""
    tags: list[str] = []
    for key in ("article:tag", "keywords", "news_keywords", "parsely-tags", "tag"):
        for raw_value in find_meta_values(html_text, key):
            for token in re.split(r"[,;|]", raw_value):
                cleaned = normalize_text(token)
                if cleaned:
                    tags.append(cleaned)

    seen: set[str] = set()
    unique_tags: list[str] = []
    for tag in tags:
        normalized = normalize_key(tag)
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        unique_tags.append(tag)
    return "; ".join(unique_tags)


def parse_author(author_value: object) -> str:
    """Normaliza el campo author de JSON-LD (str, dict con 'name' o lista)."""
    if isinstance(author_value, str):
        return normalize_text(author_value)
    if isinstance(author_value, dict):
        return normalize_text(str(author_value.get("name", "")))
    if isinstance(author_value, list):
        authors = [parse_author(item) for item in author_value]
        return "; ".join([item for item in authors if item])
    return ""


def extract_between(text: str, start_marker: str, end_marker: str) -> str:
    """Devuelve el segmento entre dos marcadores (o el resto del documento si no hay cierre)."""
    start = text.find(start_marker)
    if start == -1:
        return ""
    start += len(start_marker)
    end = text.find(end_marker, start)
    if end == -1:
        end = len(text)
    return text[start:end]


def extract_text_by_site(url: str, html_text: str) -> tuple[str, str]:
    """Extrae (cuerpo, extracto) del HTML usando selectores específicos del medio."""
    netloc = urlsplit(url).netloc.lower()
    if "emol.com" in netloc:
        segment = extract_between(
            html_text,
            '<div id="cuDetalle_cuTexto_textoNoticia" class="EmolText">',
            "cajaComentarios",
        )
        return normalize_text(segment), ""
    if "elmostrador.cl" in netloc:
        excerpt = extract_between(
            html_text,
            '<p class="d-the-single__excerpt | u-fw-600">',
            "</p>",
        )
        body = extract_between(
            html_text,
            '<div class="d-the-single-wrapper__text">',
            '<aside class="d-the-single-wrapper__aside">',
        )
        return html_fragment_to_text(body), html_fragment_to_text(excerpt)
    if "ciperchile.cl" in netloc:
        excerpt_match = re.search(
            r'<p class="article-big-text__excerpt[^"]*">\s*<p>(.*?)</p>',
            html_text,
            re.DOTALL,
        )
        excerpt = html_fragment_to_text(excerpt_match.group(1)) if excerpt_match else ""
        paragraphs = re.findall(
            r'<p class="texto-nota">(.*?)</p>', html_text, re.DOTALL
        )
        body = " ".join(html_fragment_to_text(p) for p in paragraphs)
        return normalize_text(body), excerpt
    if "latercera.com" in netloc:
        body = ""
        try:
            segment = extract_between(
                html_text, '<div class="Article-content', "</article>"
            )
            body = html_fragment_to_text(segment)
        except Exception:
            body = ""
        if not body:
            try:
                paragraphs = re.findall(
                    r'<p class="Paragraph[^"]*"[^>]*>(.*?)</p>', html_text, re.DOTALL
                )
                body = " ".join(html_fragment_to_text(p) for p in paragraphs)
            except Exception:
                body = ""
        return body, ""
    if "biobiochile.cl" in netloc:
        body = ""
        try:
            segment = extract_between(
                html_text, '<div class="article-body', "</article>"
            )
            body = html_fragment_to_text(segment)
        except Exception:
            body = ""
        if not body:
            try:
                segment = extract_between(
                    html_text, '<div class="bbc-article-body', "</article>"
                )
                body = html_fragment_to_text(segment)
            except Exception:
                body = ""
        if not body:
            try:
                paragraphs = re.findall(r"<p[^>]*>(.*?)</p>", html_text, re.DOTALL)
                body = " ".join(html_fragment_to_text(p) for p in paragraphs)
            except Exception:
                body = ""
        return body, ""
    return "", ""


def extract_record(url: str, html_text: str) -> dict[str, str] | None:
    """Parsea un artículo HTML y devuelve el dict CSV (o None si no menciona OCDE)."""
    json_ld_nodes = parse_json_ld_blocks(html_text)
    article = first_article_schema(json_ld_nodes)
    medio = infer_medio(url)

    title = normalize_text(str(article.get("headline", ""))) or find_meta(
        html_text, "og:title"
    )
    description = (
        normalize_text(str(article.get("description", "")))
        or find_meta(html_text, "description")
        or find_meta(html_text, "og:description")
    )
    author = parse_author(article.get("author")) or find_meta(html_text, "author")
    date_published = normalize_text(str(article.get("datePublished", ""))) or find_meta(
        html_text, "article:published_time"
    )
    raw_section = article.get("articleSection")
    if isinstance(raw_section, list):
        article_section = "; ".join(
            normalize_text(str(item)) for item in raw_section if item
        )
    else:
        article_section = normalize_text(str(raw_section))

    body_from_json = article.get("articleBody")
        page_tags = collect_page_tags(html_text)

        metadata_probe = " ".join(
            item
            for item in [
                title,
                description,
                author,
                date_published,
                article_section,
                page_tags,
                body_text,
            ]
            if item
        )
        if metadata_probe and not MENTION_RE.search(metadata_probe) and not MENTION_RE.search(html_text):
            return None

        site_body_text = ""
        site_excerpt = ""
        if not body_text or not description or not article_section:
            site_body_text, site_excerpt = extract_text_by_site(url, html_text)
    site_body_text, site_excerpt = extract_text_by_site(url, html_text)
    if not body_text:
        body_text = site_body_text
    if not article_section:
        if not article_section:
            article_section = find_meta(html_text, "section")
        if not article_section:
            article_section = find_meta(html_text, "og:section")
        article_section = find_meta(html_text, "article:section")

    if medio == "Emol" and not author:
        match = re.search(
            r"info-notaemol-porfecha\">\s*([^<]+)\|\s*<a[^>]*>Por\s*([^<]+)</a>",
            html_text,
            re.DOTALL,
        )
        if match:
            date_published = normalize_text(match.group(1))
            author = normalize_text(match.group(2))

    if medio == "El Mostrador" and not date_published:
        match = re.search(
            r'<time class="d-the-single__date[^"]*" datetime="([^"]+)"', html_text
        )
        if match:
            date_published = normalize_text(match.group(1))

    excerpt = description or site_excerpt
    if site_excerpt and (
        not excerpt
        or normalize_key(excerpt) == normalize_key(title)
        or "medio de investigación periodística independiente" in excerpt.lower()
    ):
        excerpt = site_excerpt

    excerpt = trim_site_artifacts(excerpt, medio)
    body_text = trim_site_artifacts(body_text, medio)

    combined = " ".join(item for item in [title, excerpt, body_text] if item)
    if not combined or not MENTION_RE.search(combined):
        return None

    return {
        "medio": medio,
        "url": canonicalize_url(url),
        "titulo": title,
        "autor": author,
        "fecha_publicacion": date_published,
        "seccion": article_section,
        "tipo_pieza": infer_piece_type(url, article_section, title),
        "extracto": excerpt,
        "texto_disponible": body_text or excerpt,
    }


def _fetch_news_or_normal(
    loc: str,
    session: requests.Session,
    runtime: RuntimeConfig,
    log_path: Path | None,
) -> tuple[list[dict], bool]:
    """Descarga un sitemap y devuelve (rows, is_news_sitemap)."""
    try:
        xml_text = fetch_with_retry(loc, session, mode="xml", runtime=runtime)
    except Exception as exc:
        log_error(log_path, loc, type(exc).__name__, str(exc)[:200])
        return [], False
    news_rows = parse_news_sitemap(xml_text)
    if news_rows:
        return news_rows, True
    try:
        normal_rows = parse_xml_locs(xml_text)
    except ET.ParseError as exc:
        log_error(log_path, loc, "ParseError", str(exc)[:200])
        return [], False
    return normal_rows, False


def _fetch_news_or_normal_thread(
    loc: str,
    runtime: RuntimeConfig,
    log_path: Path | None,
) -> tuple[str, list[dict], bool]:
    """Wrapper apto para ejecución concurrente: obtiene su propia Session por thread."""
    session = get_thread_session()
    rows, is_news = _fetch_news_or_normal(loc, session, runtime, log_path)
    return loc, rows, is_news


def discover_emol(
    session: requests.Session,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
) -> list[str]:
    """Descubre URLs de Emol vía sitemap index (+ Google News sitemap si existe)."""
    urls: list[str] = []
    try:
        xml_text = fetch_with_retry(
            EMOL_NEWS_SITEMAP, session, mode="xml", runtime=runtime
        )
        news_rows = parse_news_sitemap(xml_text)
        for row in news_rows:
            if news_row_mentions_ocde(row) or url_keyword_candidate(row["loc"]):
                urls.append(canonicalize_url(row["loc"]))
    except Exception as exc:
        log_error(log_path, EMOL_NEWS_SITEMAP, type(exc).__name__, str(exc)[:200])

    try:
        xml_text = fetch_with_retry(
            "https://www.emol.com/sitemap/sitemapIndex.xml",
            session,
            mode="xml",
            runtime=runtime,
        )
    except Exception as exc:
        log_error(log_path, "emol:sitemapIndex", type(exc).__name__, str(exc)[:200])
        return unique_urls(urls)

    child_sitemaps = parse_xml_sitemaps(xml_text)
    sitemap_urls = []
    for row in child_sitemaps:
        year_hint = year_from_string(row["loc"])
        if year_hint is None or year_hint < start_year or year_hint > end_date.year:
            continue
        sitemap_urls.append(row["loc"].replace("http://", "https://"))

    if sitemap_urls:
        max_concurrency = max(1, min(DEFAULT_DISCOVERY_WORKERS, len(sitemap_urls)))

        def fetch_sitemap(sitemap_url: str) -> tuple[str, list[dict], bool]:
            return _fetch_news_or_normal_thread(sitemap_url, runtime, log_path)

        results = asyncio.run(
            _map_blocking_concurrently(sitemap_urls, fetch_sitemap, max_concurrency)
        )
        for _, rows, is_news in results:
            for row in rows:
                url = canonicalize_url(row["loc"])
                if is_news:
                    if news_row_mentions_ocde(row) or url_keyword_candidate(url):
                        urls.append(url)
                elif url_keyword_candidate(url):
                    urls.append(url)
    return unique_urls(urls)


def discover_biobio(
    session: requests.Session,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
) -> list[str]:
    """Descubre URLs de BioBio vía sitemap mensual (+ Google News sitemap si existe)."""
    urls: list[str] = []

    try:
        xml_text = fetch_with_retry(
            BIOBIO_NEWS_SITEMAP, session, mode="xml", runtime=runtime
        )
        news_rows = parse_news_sitemap(xml_text)
        for row in news_rows:
            if news_row_mentions_ocde(row) or url_keyword_candidate(row["loc"]):
                urls.append(canonicalize_url(row["loc"]))
    except Exception as exc:
        log_error(log_path, BIOBIO_NEWS_SITEMAP, type(exc).__name__, str(exc)[:200])

    try:
        xml_text = fetch_with_retry(
            "https://www.biobiochile.cl/static/sitemap.xml",
            session,
            mode="xml",
            runtime=runtime,
        )
    except Exception as exc:
        log_error(log_path, "biobio:sitemap", type(exc).__name__, str(exc)[:200])
        return unique_urls(urls)

    child_sitemaps = parse_xml_sitemaps(xml_text)

    sitemap_urls: list[str] = []
    for row in child_sitemaps:
        loc = row["loc"].replace("http://", "https://")
        match = re.search(r"sitemap-(\d{4})-(\d{2})\.xml", loc)
        if not match:
            continue
        year, month = int(match.group(1)), int(match.group(2))
        if year < start_year:
            continue
        if date(year, month, 1) > end_date.replace(day=1):
            continue
        sitemap_urls.append(loc)

    if sitemap_urls:
        max_concurrency = max(1, min(DEFAULT_DISCOVERY_WORKERS, len(sitemap_urls)))

        def fetch_sitemap(sitemap_url: str) -> tuple[str, list[dict], bool]:
            return _fetch_news_or_normal_thread(sitemap_url, runtime, log_path)

        results = asyncio.run(
            _map_blocking_concurrently(sitemap_urls, fetch_sitemap, max_concurrency)
        )
        for _, items, is_news in results:
            for item in items:
                url = canonicalize_url(item["loc"].replace("http://", "https://"))
                if is_news:
                    if news_row_mentions_ocde(item) or url_keyword_candidate(url):
                        urls.append(url)
                elif url_keyword_candidate(url):
                    urls.append(url)
    return unique_urls(urls)


def discover_ciper(
    session: requests.Session,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
) -> list[str]:
    """Descubre URLs de CIPER vía sitemap WordPress (post-sitemap-*.xml)."""
    try:
        xml_text = fetch_with_retry(
            "https://www.ciperchile.cl/sitemap_index.xml",
            session,
            mode="xml",
            runtime=runtime,
        )
    except Exception as exc:
        log_error(log_path, "ciper:sitemap_index", type(exc).__name__, str(exc)[:200])
        return []
    child_sitemaps = parse_xml_sitemaps(xml_text)
    urls: list[str] = []

    sitemap_urls = [
        row["loc"] for row in child_sitemaps if "/post-sitemap" in row["loc"]
    ]

    if sitemap_urls:
        max_concurrency = max(1, min(DEFAULT_DISCOVERY_WORKERS, len(sitemap_urls)))

        def fetch_sitemap(sitemap_url: str) -> tuple[str, list[dict], bool]:
            return _fetch_news_or_normal_thread(sitemap_url, runtime, log_path)

        results = asyncio.run(
            _map_blocking_concurrently(sitemap_urls, fetch_sitemap, max_concurrency)
        )
        for _, items, _ in results:
            for item in items:
                url = canonicalize_url(item["loc"])
                year_hint = year_from_string(url)
                if year_hint is not None and (
                    year_hint < start_year or year_hint > end_date.year
                ):
                    continue
                if url_keyword_candidate(url):
                    urls.append(url)
    return urls


def discover_latercera(
    session: requests.Session,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
) -> list[str]:
    """Descubre URLs de La Tercera vía API paginada del tag 'ocde'."""
    urls: list[str] = []
    seen_urls: set[str] = set()
    offset = 0
    page_size = 24

    while True:
        try:
            payload = fetch_with_retry(
                LATERCERA_TAG_API_URL,
                session,
                mode="json",
                params={
                    "query": json.dumps(
                        {
                            "feedOffset": offset,
                            "feedSize": page_size,
                            "fromComponent": "result-list",
                            "tagSlug": "ocde",
                        },
                        separators=(",", ":"),
                    ),
                    "d": "1130",
                    "_website": "la-tercera",
                },
                runtime=runtime,
            )
        except Exception as exc:
            log_error(
                log_path,
                f"latercera:offset={offset}",
                type(exc).__name__,
                str(exc)[:200],
            )
            break

        if not isinstance(payload, dict):
            break
        elements = payload.get("content_elements") or []
        if not elements:
            break

        page_days: list[date] = []
        for item in elements:
            rel_url = (
                item.get("websites", {}).get("la-tercera", {}).get("website_url", "")
            )
            if not rel_url:
                continue
            url = canonicalize_url(
                urljoin("https://www.latercera.com", html.unescape(rel_url))
            )
            if url in seen_urls:
                continue
            publish_day = parse_iso_date(str(item.get("first_publish_date", "")))
            if publish_day:
                page_days.append(publish_day)
                if not in_requested_range(publish_day, start_year, end_date):
                    continue
            seen_urls.add(url)
            urls.append(url)

        if page_days and all(day.year < start_year for day in page_days):
            break

        next_offset = payload.get("next")
        if next_offset in (None, "", False):
            break
        next_offset = int(next_offset)
        if next_offset <= offset:
            break
        offset = next_offset
    return urls


def discover_elmostrador(
    session: requests.Session,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
) -> list[str]:
    """Descubre URLs de El Mostrador vía páginas de 'claves/ocde' con paginación link-next."""
    urls: list[str] = []
    seen_urls: set[str] = set()
    visited_pages: set[str] = set()
    next_page = ELMOSTRADOR_CLAVES_URL

    while next_page and next_page not in visited_pages:
        visited_pages.add(next_page)
        try:
            html_text = fetch_with_retry(
                next_page,
                session,
                mode="html",
                runtime=runtime,
                canonicalize=False,
            )
        except Exception as exc:
            log_error(log_path, next_page, type(exc).__name__, str(exc)[:200])
            break

        section_start = html_text.find('<section id="claves"')
        if section_start != -1:
            section_end = html_text.find('<div class="the-pagination', section_start)
            if section_end == -1:
                section_end = html_text.find("</section>", section_start)
            archive_html = (
                html_text[section_start:section_end]
                if section_end != -1
                else html_text[section_start:]
            )
        else:
            archive_html = html_text

        candidates = re.findall(
            r'<a href="([^"]+)"[^>]+class="d-tag-card__permalink"', archive_html
        )
        for candidate in candidates:
            url = canonicalize_url(urljoin(next_page, html.unescape(candidate)))
            if not looks_like_elmostrador_article(url):
                continue
            if url in seen_urls:
                continue
            year_hint = year_from_string(url)
            if year_hint is not None and (
                year_hint < start_year or year_hint > end_date.year
            ):
                continue
            seen_urls.add(url)
            urls.append(url)

        next_candidates = re.findall(r'<link rel="next" href="([^"]+)"', html_text)
        next_match = next(
            (
                candidate
                for candidate in next_candidates
                if "/claves/ocde/" in candidate
            ),
            "",
        )
        next_page = (
            urljoin(next_page, next_match).split("#", 1)[0] if next_match else ""
        )
    return urls


def discover_biobio_tag(
    session: requests.Session,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
) -> list[str]:
    """Descubre URLs de BioBio vía páginas del tag 'ocde' con paginación ?page=N."""
    urls: list[str] = []
    seen_urls: set[str] = set()
    page = 1
    max_pages = 200
    consecutive_empty = 0

    while page <= max_pages:
        page_url = BIOBIO_TAG_URL if page == 1 else f"{BIOBIO_TAG_URL}?page={page}"
        try:
            html_text = fetch_with_retry(
                page_url, session, mode="html", runtime=runtime, canonicalize=False
            )
        except Exception as exc:
            log_error(log_path, page_url, type(exc).__name__, str(exc)[:200])
            break

        candidates = re.findall(
            r'<a[^>]+href="(https?://(?:www\.)?biobiochile\.cl/[^"]*/(?:19|20)\d{2}/\d{2}/\d{2}/[^"]+\.shtml)"',
            html_text,
        )
        new_found = 0
        page_years: list[int] = []
        for candidate in candidates:
            url = canonicalize_url(html.unescape(candidate))
            if url in seen_urls:
                continue
            year_hint = year_from_string(url)
            if year_hint is not None:
                page_years.append(year_hint)
                if year_hint < start_year or year_hint > end_date.year:
                    continue
            seen_urls.add(url)
            urls.append(url)
            new_found += 1

        if new_found == 0:
            consecutive_empty += 1
            if consecutive_empty >= 2:
                break
        else:
            consecutive_empty = 0

        if page_years and all(y < start_year for y in page_years):
            break
        page += 1
    return urls


def discover_emol_search(
    session: requests.Session,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
) -> list[str]:
    """Descubre URLs de Emol vía búsqueda web por 'OCDE' (paginación ?pag=N)."""
    urls: list[str] = []
    seen_urls: set[str] = set()
    page = 1
    max_pages = 100
    consecutive_empty = 0

    while page <= max_pages:
        params = {"query": "OCDE", "pag": str(page)} if page > 1 else {"query": "OCDE"}
        try:
            html_text = fetch_with_retry(
                EMOL_SEARCH_URL,
                session,
                mode="html",
                params=params,
                runtime=runtime,
                canonicalize=False,
            )
        except Exception as exc:
            log_error(
                log_path,
                f"{EMOL_SEARCH_URL}?pag={page}",
                type(exc).__name__,
                str(exc)[:200],
            )
            break

        candidates = re.findall(
            r'<a[^>]+href="(https?://(?:www\.)?emol\.com/[^"]+\.html)"',
            html_text,
        )
        new_found = 0
        page_years: list[int] = []
        for candidate in candidates:
            url = canonicalize_url(html.unescape(candidate))
            if url in seen_urls:
                continue
            year_hint = year_from_string(url)
            if year_hint is not None:
                page_years.append(year_hint)
                if year_hint < start_year or year_hint > end_date.year:
                    continue
            seen_urls.add(url)
            urls.append(url)
            new_found += 1

        if new_found == 0:
            consecutive_empty += 1
            if consecutive_empty >= 2:
                break
        else:
            consecutive_empty = 0

        if page_years and all(y < start_year for y in page_years):
            break
        page += 1
    return urls


def unique_urls(urls: list[str]) -> list[str]:
    """Deduplica manteniendo orden."""
    seen: set[str] = set()
    ordered: list[str] = []
    for url in urls:
        canon = canonicalize_url(url)
        if canon in seen:
            continue
        seen.add(canon)
        ordered.append(canon)
    return ordered


def _run_discovery_provider(
    provider: str,
    fn,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None,
) -> tuple[str, list[str], str]:
    """Ejecuta un provider de discovery en su propio thread/session."""
    session = get_thread_session()
    try:
        urls = fn(session, start_year, end_date, runtime, log_path)
        return provider, urls, ""
    except Exception as exc:
        log_error(log_path, f"discover:{provider}", type(exc).__name__, str(exc)[:200])
        return provider, [], type(exc).__name__


def discover_urls(
    providers: list[str],
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
    discovery_workers: int = DEFAULT_DISCOVERY_WORKERS,
) -> list[str]:
    """Orquesta el descubrimiento para todos los providers y deduplica el resultado."""
    provider_map = {
        "emol": discover_emol,
        "emol_search": discover_emol_search,
        "biobio": discover_biobio,
        "biobio_tag": discover_biobio_tag,
        "ciper": discover_ciper,
        "latercera": discover_latercera,
        "elmostrador": discover_elmostrador,
    }
    valid_providers: list[str] = []
    for provider in providers:
        if provider not in provider_map:
            print(f"Provider desconocido: {provider}")
            continue
        log_progress(f"Discovery | preparando provider={provider}")
        valid_providers.append(provider)

    results: dict[str, tuple[list[str], str]] = {}
    max_workers = max(1, min(discovery_workers, len(valid_providers) or 1))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(
                _run_discovery_provider,
                provider,
                provider_map[provider],
                start_year,
                end_date,
                runtime,
                log_path,
            ): provider
            for provider in valid_providers
        }
        for future in as_completed(future_map):
            provider, urls, error_name = future.result()
            results[provider] = (urls, error_name)

    all_urls: list[str] = []
    for provider in valid_providers:
        urls, error_name = results.get(provider, ([], "UnknownError"))
        if error_name:
            log_progress(f"Discovery | provider={provider} error={error_name}")
            continue
        log_progress(f"Discovery | provider={provider} urls={len(urls)}")
        all_urls.extend(urls)
    return unique_urls(all_urls)


def _extract_one(
    url: str,
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
) -> WorkerResult:
    """Unidad de trabajo de extracción: descarga, parsea y clasifica una sola URL."""
    session = get_thread_session()
    try:
        html_text = fetch_with_retry(url, session, mode="html", runtime=runtime)
    except Exception as exc:
        return WorkerResult(
            status="error",
            url=url,
            error_type=type(exc).__name__,
            error_detail=str(exc)[:200],
        )

    try:
        row = extract_record(url, html_text)
    except Exception as exc:
        return WorkerResult(
            status="error",
            url=url,
            error_type=f"extract:{type(exc).__name__}",
            error_detail=str(exc)[:200],
        )

    if row is None:
        return WorkerResult(status="no_mention", url=url)

    pub_day = parse_iso_date(row["fecha_publicacion"])
    if not in_requested_range(pub_day, start_year, end_date):
        return WorkerResult(status="out_of_range", url=row["url"], row=row)

    return WorkerResult(status="kept", url=row["url"], row=row)


def scrape_records(
    urls: list[str],
    start_year: int,
    end_date: date,
    runtime: RuntimeConfig,
    log_path: Path | None = None,
    already_seen: set[str] | None = None,
    max_workers: int = DEFAULT_MAX_WORKERS,
) -> tuple[list[dict[str, str]], dict[str, int]]:
    """Descarga cada URL, extrae el record y devuelve (rows, contadores)."""
    rows: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    counters = {
        "skipped_resume": 0,
        "errors": 0,
        "no_mention": 0,
        "out_of_range": 0,
        "duplicate": 0,
        "kept": 0,
    }
    already_seen = already_seen or set()
    urls_to_process = [url for url in urls if url not in already_seen]
    counters["skipped_resume"] = len(urls) - len(urls_to_process)
    total = len(urls_to_process)
    if total == 0:
        log_progress("Extraction | no hay URLs nuevas para procesar")
        return rows, counters

    log_progress(
        f"Extraction | inicio total={total} resume_saltadas={counters['skipped_resume']}"
    )

    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, total))) as executor:
        futures = {
            executor.submit(_extract_one, url, start_year, end_date, runtime): url
            for url in urls_to_process
        }
        for completed, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            if completed % 25 == 0 or completed == total:
                log_progress(f"Extraction | avance={completed}/{total}")

            if result.status == "error":
                counters["errors"] += 1
                log_error(log_path, result.url, result.error_type, result.error_detail)
                continue
            if result.status == "no_mention":
                counters["no_mention"] += 1
                continue
            if result.status == "out_of_range":
                counters["out_of_range"] += 1
                continue
            if result.row is None:
                counters["errors"] += 1
                log_error(
                    log_path,
                    result.url,
                    "WorkerResultError",
                    "Resultado sin fila para status=kept",
                )
                continue

            canon = result.row["url"]
            if canon in seen_urls or canon in already_seen:
                counters["duplicate"] += 1
                continue

            seen_urls.add(canon)
            rows.append(result.row)
            counters["kept"] += 1

    log_progress(
        "Extraction | fin kept={kept} errors={errors} no_mention={no_mention} out_of_range={out_of_range} duplicates={duplicate}".format(
            kept=counters["kept"],
            errors=counters["errors"],
            no_mention=counters["no_mention"],
            out_of_range=counters["out_of_range"],
            duplicate=counters["duplicate"],
        )
    )
    return rows, counters


def sort_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Ordena por fecha, medio y título (para que el CSV sea estable entre corridas)."""

    def sort_key(row: dict[str, str]) -> tuple[str, str, str]:
        return (
            row.get("fecha_publicacion", ""),
            row.get("medio", ""),
            row.get("titulo", ""),
        )

    return sorted(rows, key=sort_key)


def load_seen_urls(csv_path: Path) -> set[str]:
    """Lee un CSV existente y devuelve el set de URLs ya procesadas (columna 'url')."""
    seen: set[str] = set()
    if not csv_path.exists():
        return seen
    try:
        with csv_path.open("r", newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                url = (row.get("url") or "").strip()
                if url:
                    seen.add(url)
    except Exception:
        return seen
    return seen


def load_existing_rows(csv_path: Path) -> list[dict[str, str]]:
    """Lee todas las filas de un CSV existente."""
    rows: list[dict[str, str]] = []
    if not csv_path.exists():
        return rows
    try:
        with csv_path.open("r", newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                rows.append({field: (row.get(field) or "") for field in CSV_FIELDS})
    except Exception:
        return []
    return rows


def write_csv(rows: list[dict[str, str]], output_path: Path) -> None:
    """Escribe el CSV final con BOM (utf-8-sig) para compatibilidad con Excel."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in CSV_FIELDS})


def parse_args() -> argparse.Namespace:
    """Parsea argumentos CLI."""
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Scraping de noticias y opinión sobre OCDE en medios chilenos (v2)"
    )
    parser.add_argument("--start-year", type=int, default=2004)
    parser.add_argument("--end-date", default=date.today().isoformat())
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=DEFAULT_SLEEP_SECONDS,
        help="Delay fallback por request en dominios no configurados explícitamente.",
    )
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Timeout por request HTTP en segundos.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=DEFAULT_MAX_WORKERS,
        help="Cantidad de workers para la extracción concurrente.",
    )
    parser.add_argument(
        "--discovery-workers",
        type=int,
        default=DEFAULT_DISCOVERY_WORKERS,
        help="Cantidad de workers para discovery concurrente por provider.",
    )
    parser.add_argument(
        "--providers",
        default=",".join(PROVIDER_ORDER),
        help="Lista separada por comas: emol,emol_search,biobio,biobio_tag,ciper,latercera,elmostrador",
    )
    parser.add_argument(
        "--output", default=str(base_dir / "ocde_chile_scraping_v2.csv")
    )
    parser.add_argument(
        "--log-errors",
        default="",
        help="Ruta del archivo de log de errores (default: <dir-output>/ocde_errores.log)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Si está activo y el CSV de salida existe, salta URLs ya procesadas y añade las nuevas.",
    )
    return parser.parse_args()


def _print_stats(
    rows: list[dict[str, str]],
    candidatas: int,
    counters: dict[str, int],
    log_path: Path | None,
) -> None:
    """Imprime el resumen estadístico al final del scraping."""
    medios = Counter(r.get("medio", "") for r in rows)
    tipos = Counter(r.get("tipo_pieza", "") for r in rows)
    años = Counter(
        r.get("fecha_publicacion", "")[:4]
        for r in rows
        if r.get("fecha_publicacion", "")
    )

    print("")
    print("--- Resumen del scraping ---")
    print(f"Total registros: {len(rows)}")
    print("Por medio:")
    for medio, count in medios.most_common():
        print(f"  {medio}: {count}")
    print("Por tipo de pieza:")
    for tipo, count in tipos.most_common():
        print(f"  {tipo}: {count}")
    print("Por año (top 5 más activos):")
    for year, count in años.most_common(5):
        print(f"  {year}: {count}")
    print(f"URLs candidatas descubiertas: {candidatas}")
    descartadas = (
        candidatas - counters.get("kept", 0) - counters.get("skipped_resume", 0)
    )
    print(f"URLs descartadas (sin OCDE, fuera de rango o duplicadas): {descartadas}")
    if counters.get("skipped_resume", 0):
        print(f"URLs saltadas por --resume: {counters['skipped_resume']}")
    err_count = counters.get("errors", 0)
    if err_count:
        print(f"URLs con error de descarga/extracción: {err_count} (ver {log_path})")
    else:
        print("URLs con error de descarga/extracción: 0")


def main() -> None:
    """Entry point: parsea args, descubre, extrae, escribe CSV y muestra stats."""
    args = parse_args()
    end_date = date.fromisoformat(args.end_date)
    providers = [item.strip() for item in args.providers.split(",") if item.strip()]
    runtime = build_runtime_config(
        sleep_seconds=args.sleep_seconds,
        timeout_seconds=args.timeout_seconds,
        max_retries=DEFAULT_MAX_RETRIES,
    )

    output_path = Path(args.output)
    if args.log_errors:
        log_path = Path(args.log_errors)
    else:
        log_path = output_path.parent / "ocde_errores.log"

    log_progress(
        f"Pipeline | inicio start_year={args.start_year} end_date={end_date.isoformat()} providers={len(providers)}"
    )

    if log_path.exists() and not args.resume:
        try:
            log_path.unlink()
        except Exception:
            pass

    already_seen: set[str] = set()
    existing_rows: list[dict[str, str]] = []
    if args.resume and output_path.exists():
        already_seen = load_seen_urls(output_path)
        existing_rows = load_existing_rows(output_path)
        log_progress(f"Pipeline | resume_activo ya_procesadas={len(already_seen)}")

    log_progress("Pipeline | discovery_inicio")
    urls = discover_urls(
        providers=providers,
        start_year=args.start_year,
        end_date=end_date,
        runtime=runtime,
        log_path=log_path,
        discovery_workers=args.discovery_workers,
    )
    log_progress(f"Pipeline | discovery_fin urls_unicas={len(urls)}")

    log_progress("Pipeline | extraction_inicio")
    new_rows, counters = scrape_records(
        urls=urls,
        start_year=args.start_year,
        end_date=end_date,
        runtime=runtime,
        log_path=log_path,
        already_seen=already_seen,
        max_workers=args.max_workers,
    )
    log_progress(f"Pipeline | extraction_fin nuevos_registros={len(new_rows)}")

    combined = list(existing_rows) + new_rows
    seen: set[str] = set()
    deduped: list[dict[str, str]] = []
    for row in combined:
        url = row.get("url", "")
        if url in seen:
            continue
        seen.add(url)
        deduped.append(row)
    deduped = sort_rows(deduped)
    log_progress(f"Pipeline | escritura_inicio filas_finales={len(deduped)}")
    write_csv(deduped, output_path)

    log_progress(f"Pipeline | escritura_fin output={output_path}")
    _print_stats(deduped, len(urls), counters, log_path)


if __name__ == "__main__":
    main()
