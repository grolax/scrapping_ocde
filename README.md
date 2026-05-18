# El Megazord mediático sobre la OCDE - Scraping a medios de comunicación OCDE Chile

Proyecto de scraping de noticias chilenas relacionadas con la OCDE, desde 2004 hasta 2026. Cada medio tiene su propio bot especializado  y cuando se ejecutan juntos, se ensamblan como un **Megazord**: múltiples piezas independientes que se combinan para formar un sistema de recolección unificado.

## ¿Cómo funciona?

Cada bot es un módulo autónomo diseñado para el comportamiento específico de su medio. Todos comparten la misma estructura base (`base_bot.py`) y producen un CSV con el mismo formato estándar. Al final, sus datos se consolidan en un único dataset limpio.

### Los bots que forman el Megazord

**La Tercera** (`scrapers/latercera/`) — Consulta directamente la API interna de La Tercera para obtener artículos etiquetados con "ocde". Extrae título, autor, fecha y contenido desde el JSON de respuesta, sin necesidad de parsear HTML.

**Emol** (`scrapers/emol/`) — Usa la API pública de búsqueda de El Mercurio Digital (`newsapi.ecn.cl`) para recorrer múltiples fuentes del grupo (Emol, El Mercurio, SoyChile, etc.). Detecta y marca artículos con paywall como `[Contenido bloqueado]`.

**BioBío Chile** (`scrapers/biobio/`) — Consulta la API interna del buscador de BioBíoChile con paginación de hasta 100 resultados por request. Usa múltiples selectores CSS en cascada para adaptarse a distintos layouts del sitio.

**El Mostrador** (`scrapers/elmostrador/`) — Recorre las páginas de resultados de búsqueda del sitio (77 páginas) y extrae los artículos con BeautifulSoup, parseando título, autor, fecha y cuerpo del texto.

**CIPER** (`scrapers/ciper/`) — Scraper especializado para el sitio de periodismo investigativo. Navega la sección de búsqueda y extrae el contenido completo de cada artículo relevante.

### Ensamblaje: correr todos los bots

```bash
cd scrapers
python run_all.py
```

O activar cada pieza del Megazord por separado:

```bash
python run_all.py latercera
python run_all.py emol
python run_all.py biobio
python run_all.py elmostrador
```

## Estructura del proyecto

```text
scrapping_ocde/
├── README.md
├── requirements.txt
├── scrapers/               ← los bots
│   ├── base_bot.py
│   ├── config.py
│   ├── run_all.py
│   ├── latercera/
│   ├── emol/
│   ├── biobio/
│   ├── elmostrador/
│   └── ciper/
├── analysis/               ← scripts de análisis y gráficos
│   ├── analisis_ocde.R
│   ├── generar_graficos.py
│   ├── limpiar_consolidado.py
│   ├── presentacion_ocde.pptx
│   └── graficos/
└── data/
    └── datos_ocde_limpio.csv
```

## Campos CSV estándar

Todos los bots producen un CSV con los mismos campos:

- `medio`
- `url`
- `titulo`
- `autor`
- `fecha_publicacion`
- `seccion`
- `tipo_pieza`
- `extracto`
- `texto_disponible`

## Notas

- `AUDITORIA_ORGANIZACION.md` documenta los hallazgos de orden y trazabilidad del proyecto.
- En `emol/`, el extractor puede incluir artículos abiertos y artículos con paywall marcados como `[Contenido bloqueado]`.
- El dataset consolidado y limpio se encuentra en `data/datos_ocde_limpio.csv`.
