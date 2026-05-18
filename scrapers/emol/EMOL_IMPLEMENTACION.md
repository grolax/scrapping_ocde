# Implementación - Bot y Extractor de Emol

**Fecha:** 2026-04-27  
**Estado:** ✅ Completado

---

## Resumen

Se ha implementado soporte completo para **Emol** (y sus 12 fuentes asociadas) en la arquitectura modular de scraping de OCDE.

### Cambios realizados:

#### 1. **bot_emol.py** (nuevo)
- Descubre URLs de artículos sobre OCDE en Emol
- Implementa paginación con `from/size` (Elasticsearch API)
- Captura artículos de múltiples fuentes:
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

**Características:**
- API endpoint: `https://newsapi.ecn.cl/NewsApi/emol/buscador`
- Manejo de reintentos automáticos (heredado de BaseBot)
- Rate limiting (0.1s entre requests)
- Logging detallado
- Deduplicación automática de URLs

#### 2. **extractor_emol.py** (nuevo)
- Extrae datos de artículos individuales de Emol
- Parsea HTML con BeautifulSoup
- Genera CSV con campos estándar:
  - medio
  - url
  - titulo
  - autor
  - fecha_publicacion
  - seccion
  - tipo_pieza
  - extracto
  - texto_disponible

**Características:**
- Detección automática de tipo de pieza (Noticia, Opinión, Blog)
- Extracción de metadata (fecha, autor, sección)
- Manejo robusto de errores
- Soporte para múltiples fuentes/formatos de HTML

#### 3. **config.py** (actualizado)
Agregadas configuraciones para Emol:
```python
"emol": {
    "nombre": "Emol",
    "url_base": "https://www.emol.com",
    "api_url": "https://newsapi.ecn.cl/NewsApi/emol/buscador",
    "metodo_descubrimiento": "api",
    "sources": [
        "emol", "inversiones", "mediosregionales", "legal",
        "campo", "blogs", "guioteca", "elmercurio-digital",
        "emoltv", "lasegundaprint", "revistalibros", "mercuriodeportes"
    ],
    "page_size": 25,
}
```

#### 4. **run_all.py** (actualizado)
- Agregada función `ejecutar_emol()`
- Integrada en orquestador principal
- CLI ahora soporta: `python run_all.py emol`

#### 5. **__init__.py** (actualizado)
- Exporta BotEmol y ExtractorEmol
- Mantiene consistencia con el paquete

#### 6. **test_emol.py** (nuevo)
- Script de testing rápido para validar bot y extractor
- No requiere mock, funciona con datos reales
- Procesa primeras 5 URLs como prueba

---

## Cómo usar

### Opción 1: Ejecutar solo Emol
```bash
python run_all.py emol
```

### Opción 2: Ejecutar Emol + La Tercera
```bash
python run_all.py latercera emol
```

### Opción 3: Test rápido (primeras 5 URLs)
```bash
python test_emol.py
```

### Opción 4: Uso programático
```python
from bot_emol import BotEmol
from extractor_emol import ExtractorEmol

# Descubrir URLs
bot = BotEmol()
urls = bot.descubrir_urls(keyword="ocde")
print(f"Encontradas {len(urls)} URLs")

# Extraer datos
extractor = ExtractorEmol()
extractor.procesar_urls(urls, output_csv="datos_emol.csv")
```

---

## Archivos generados (cuando se ejecuta)

- `emol/urls_emol_ocde.txt` - Listado de URLs descubiertas
- `emol/datos_emol_ocde.csv` - Datos estructurados extraídos

---

## Arquitectura

Emol utiliza **Elasticsearch API** con paginación por `from/size`:

```
Request:
GET /NewsApi/emol/buscador/emol,inversiones,blogs,...?q=ocde&size=25&from=0

Response:
{
  "hits": {
    "hits": [
      {
        "_index": "emol",
        "_source": {
          "linkNoticia": "https://www.emol.com/...",
          "titulo": "...",
          ...
        }
      }
    ]
  }
}
```

**Diferencias respecto a La Tercera:**
- La Tercera: API propietaria con `feedOffset/feedSize`
- Emol: Elasticsearch puro con `from/size`
- Emol captura múltiples medios en una sola llamada
- URLs se extraen del campo `linkNoticia` en `_source`

---

## Próximos pasos opcionales

1. **El Mostrador refactor** → Convertir bot_elm.py existente a clase heredada de BaseBot
2. **BioBio** → Investigar y crear bot_biobio.py
3. **CIPER** → Investigar y crear bot_ciper.py
4. **Estadísticas** → Dashboard consolidado de URLs/datos por medio
5. **Persistencia** → Base de datos (SQLite/PostgreSQL) en lugar de solo CSV

---

## Notas técnicas

- **Timeout:** 15 segundos por request
- **Reintentos:** 3 intentos con backoff exponencial
- **Rate limit:** 0.1 segundos entre requests
- **Deduplicación:** Automática mediante set() en el bot
- **Codificación:** UTF-8 para CSV y logs

---

## Testing en tu máquina

Cuando ejecutes en tu máquina con internet real:

```bash
cd ~/Desktop/SCRAPPING\ OCDE/bots_medios_v3/

# Opción 1: Test rápido
python test_emol.py

# Opción 2: Ejecución completa
python run_all.py emol

# Opción 3: Comparar La Tercera + Emol
python run_all.py latercera emol
```

Espera ~5-10 minutos dependiendo de:
- Velocidad de tu conexión
- Cantidad de URLs encontradas
- Capacidad de respuesta de los servidores

---

**¿Preguntas o ajustes?** Avísame qué quieres cambiar:
- Selectores CSS para extracción
- Campos a extraer
- Paginación (tamaño de página)
- Fuentes a incluir/excluir
