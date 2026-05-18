"""
Config - Configuración compartida para todos los bots.
"""

from datetime import date

# Configuración global
CONFIG = {
    # Timeouts y delays
    "timeout_seconds": 15.0,
    "sleep_seconds": 0.5,  # Aumentado para evitar bloqueos de servidores
    "max_retries": 3,
    "max_sleep_seconds": 5.0,  # Tope del backoff adaptativo entre URLs
    "csv_flush_every": 50,     # Cada cuántas filas hacer flush() en escritura streaming

    # Búsqueda
    "keyword_default": "ocde",
    "start_year": 2004,
    "end_date": date.today().isoformat(),

    # Medios soportados
    "medios": {
        "latercera": {
            "nombre": "La Tercera",
            "url_base": "https://www.latercera.com",
            "api_url": "https://www.latercera.com/pf/api/v3/content/fetch/story-feed-tag-fetch",
            "metodo_descubrimiento": "api",
            "page_size": 24,
        },
        "elmostrador": {
            "nombre": "El Mostrador",
            "url_base": "https://www.elmostrador.cl",
            "metodo_descubrimiento": "search",
            "search_url": "https://www.elmostrador.cl/search/ocde/page/{page}/",
            "total_pages": 77,
        },
        "emol": {
            "nombre": "Emol",
            "url_base": "https://www.emol.com",
            "api_url": "https://newsapi.ecn.cl/NewsApi/emol/buscador",
            "metodo_descubrimiento": "api",
            "sources": [
                "emol",
                "inversiones",
                "mediosregionales",
                "legal",
                "campo",
                "blogs",
                "guioteca",
                "elmercurio-digital",
                "emoltv",
                "lasegundaprint",
                "revistalibros",
                "mercuriodeportes"
            ],
            "page_size": 25,
        },
        "biobio": {
            "nombre": "BioBío",
            "url_base": "https://www.biobiochile.cl",
            "api_url": "https://www.biobiochile.cl/lista/api/buscador",
            "metodo_descubrimiento": "api_interna",
            "page_size": 100,  # limit por request
        },
        # Próximamente: ciper
    }
}

# Selectores CSS y patrones específicos por medio
SELECTORES = {
    "latercera": {
        "fusion_metadata_id": "fusion-metadata",
        "titulo": "headlines.basic",
        "autor": "authors[*].name",
        "fecha": "first_publish_date",
        "contenido": "content_elements[*].content",
    },
    "elmostrador": {
        "titulo": "h1",
        "autor": "a.the-single-author__media",
        "fecha": 'time.d-the-single__date',
        "contenido": "div.d-the-single-wrapper__text p",
    },
    "biobio": {
        "titulo": [
            "h1.title",
            "h1.single-title",
            "h1.entry-title",
            "h1.article-title",
            "h1.post-title",
            "h1",
            "meta[property='og:title']",
        ],
        "autor": [
            "a.author",
            "span.author-name",
            "p.author",
            "div.author-name",
            ".byline a",
            "a[rel='author']",
            "meta[name='author']",
            "meta[property='article:author']",
        ],
        "fecha": [
            "meta[property='article:published_time']",
            "time[datetime]",
            "meta[property='og:published_time']",
            "span.date",
            "p.date",
            "time.date",
            ".entry-date",
            ".published",
        ],
        "contenido": [
            "div.entry-content",
            "div.single-content",
            "div.article-content",
            "div.post-content",
            "div.content-body",
            "article .content",
            "article",
        ],
        "seccion": [
            "meta[property='article:section']",
            "a.category",
            "span.category",
            ".breadcrumb li:nth-last-child(2)",
            "nav.breadcrumb a:last-child",
        ],
        "paywall_indicators": [
            "Suscríbete para leer",
            "Continúa leyendo con",
            "Este contenido es exclusivo",
            "Para leer este artículo",
            "accede con tu cuenta premium",
        ],
    },
    "emol": {
        # Selectores por dominio: el "API de Emol" devuelve URLs de múltiples sitios
        # con HTML distinto. Cada dominio tiene su propio set ordenado de selectores.
        "dominios": {
            "www.emol.com": {
                "titulo":    ["h1.news-title", "h1"],
                "autor":     ["span.news-author", "[data-author]", "meta[name=author]"],
                "fecha":     ["meta[property='article:published_time']", "time[datetime]", "meta[property='og:published_time']"],
                # Emol usa un id específico con <br> en vez de <p>; el extractor cae a get_text si no hay <p>
                "contenido": ["#cuDetalle_cuTexto_textoNoticia", "div.news-content", "article"],
            },
            "www.elmercurio.com": {
                "titulo":    ["h1", "meta[property='og:title']"],
                "autor":     ["meta[name=author]", "span.author"],
                "fecha":     ["meta[property='article:published_time']", "meta[property='og:published_time']", "time[datetime]"],
                "contenido": ["article", "div.news-body", "div.content"],
            },
            "blogs.elmercurio.com": {
                "titulo":    ["h1", "meta[property='og:title']"],
                "autor":     [".post-author", "meta[name=author]"],
                "fecha":     ["meta[property='article:published_time']", "time[datetime]", ".post-date"],
                "contenido": ["div.post-content", "article", ".entry-content"],
            },
            "www.soychile.cl": {
                "titulo":    ["h1.entry-title", "h1", "meta[property='og:title']"],
                "autor":     [".entry-author", "meta[name=author]"],
                "fecha":     ["meta[property='article:published_time']", "time[datetime]", ".entry-date"],
                "contenido": ["div.entry-content", "article"],
            },
        },
        # Dominios saltados antes de hacer request
        # - digital.elmercurio.com: estructura incompatible
        # - impresa.lasegunda.com: certificado SSL expirado, inaccesible
        # - impresa.elmercurio.com: misma situación que lasegunda
        "skip_domains": [
            "digital.elmercurio.com",
            "impresa.lasegunda.com",
            "impresa.elmercurio.com",
        ],
        # Patrones en la URL que indican redirect a login/paywall duro
        # (se evalúan antes del request para no perder tiempo)
        "skip_url_patterns": [
            "/Registro/Login.aspx",
            "/login",
            "/suscripcion",
            "/paywall",
        ],
        # Frases que indican paywall en cuerpo o título
        "paywall_indicators": [
            "Su contrato de suscripción digital",
            "presione aquí",
            "Suscríbete por",
            "continúa leyendo sin límites",
        ],
        # Títulos que delatan paywall encubierto
        "paywall_titles": ["Atención al Cliente"],
        # Selectores cuando el dominio no está mapeado
        "fallback": {
            "titulo":    ["h1", "meta[property='og:title']"],
            "autor":     ["meta[name=author]"],
            "fecha":     ["meta[property='article:published_time']", "time[datetime]", "meta[property='og:published_time']"],
            "contenido": ["article", "div.content"],
        },
    }
}

# Campos CSV estándar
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

# Headers HTTP
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "es-CL,es;q=0.9,en;q=0.8",
}
