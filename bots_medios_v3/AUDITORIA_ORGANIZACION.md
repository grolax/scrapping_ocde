# Auditoría de Organización Documental y Datos

> Nota: este documento describe el estado auditado antes de la reorganización física por medio aplicada el 2026-04-27. La estructura vigente del proyecto ya fue reordenada en carpetas `emol/`, `latercera/`, `ciper/`, `elmostrador/` y `multimedio/`.

**Proyecto:** `bots_medios_v3`  
**Fecha de revisión:** 2026-04-27  
**Objetivo:** ordenar y hacer trazable un proyecto de scraping sobre cobertura mediática chilena relacionada con la OCDE.

## 1. Lectura general del proyecto

La carpeta contiene dos capas distintas de trabajo:

1. Una **arquitectura modular reciente** para medios específicos, hoy funcional para `La Tercera` y `Emol`.
2. Un **bloque legacy** concentrado en la carpeta `bot ciper`, que en realidad no es solo CIPER: mezcla salidas y scripts de `CIPER`, `El Mostrador`, `BioBioChile`, `Emol` y un scraper consolidado anterior.

Esto significa que el desorden principal no es solo de archivos, sino de **versiones, etapas y lógicas de trabajo superpuestas**.

## 2. Inventario funcional por tipo

### Código principal vigente

- `base_bot.py`
- `bot_latercera.py`
- `extractor_latercera.py`
- `bot_emol.py`
- `extractor_emol.py`
- `config.py`
- `run_all.py`
- `__init__.py`

### Documentación

- `README.md`
- `EMOL_IMPLEMENTACION.md`

### Datos principales vigentes

- `urls_latercera_ocde.txt`
- `datos_latercera_ocde.csv`
- `urls_emol_ocde.txt`
- `datos_emol_ocde.csv`

### Respaldos y versiones intermedias

- `datos_latercera_ocde.csv.bak`
- `datos_emol_ocde.csv.bak`
- `datos_emol_ocde_v2_partial.csv`

### Pruebas y salidas de prueba

- `test_mock.py`
- `test_emol.py`
- `test_latercera_datos.csv`
- `test_latercera_autor.csv`
- `test_emol_datos.csv`
- `test_emol_https.csv`

### Logs

- `latercera_run.log`
- `emol_run.log`
- `bot ciper/ocde_errores.log`

### Bloque legacy / histórico mezclado

- `bot ciper/main.py`
- `bot ciper/bot_ciper.py`
- `bot ciper/bot_elm.py`
- `bot ciper/ciper_pages.py`
- `bot ciper/elm_pages.py`
- `bot ciper/fix_data.py`
- `bot ciper/urls_ocde.txt`
- `bot ciper/urls_ciper_ocde.json`
- `bot ciper/news_ocde_data.json`
- `bot ciper/news_ciper_data.csv`
- `bot ciper/ocde_chile_scraping_v2.csv`
- `bot ciper/temp_ciper.html`
- `bot ciper/temp_ciper_article.html`
- `bot ciper/temp_ciper_article_2.html`
- `bot ciper/temp_ciper_article_utf8.html`

### Archivos ambiguos o de soporte dudoso

- `grolox (1).rar`
- `bot ciper/requeriments.txt`
- `bot ciper/gitignore.txt`
- `.DS_Store`
- `venv/`

## 3. Qué hace realmente cada bloque

### 3.1 Bloque modular actual

El proyecto actual gira alrededor de una arquitectura reusable:

- `base_bot.py` centraliza sesión HTTP, reintentos y logging.
- `bot_latercera.py` descubre URLs mediante API interna de La Tercera.
- `extractor_latercera.py` extrae metadata desde `fusion-metadata`.
- `bot_emol.py` descubre resultados desde API de búsqueda de Emol.
- `extractor_emol.py` trabaja sobre múltiples dominios (`emol.com`, `elmercurio.com`, `soychile.cl`, `guioteca.com`) con selectores diferenciados.

### 3.2 Bloque legacy `bot ciper`

La carpeta `bot ciper` está mal nombrada para su contenido real.

Contiene al menos tres capas:

1. Scraper específico para CIPER:
   - `bot_ciper.py`
   - `ciper_pages.py`
   - `urls_ciper_ocde.json`
   - `news_ciper_data.csv`
   - HTML temporales de depuración

2. Scraper específico para El Mostrador:
   - `bot_elm.py`
   - `elm_pages.py`
   - `urls_ocde.txt`

3. Scraper consolidado antiguo:
   - `main.py`
   - `news_ocde_data.json`
   - `ocde_chile_scraping_v2.csv`
   - `ocde_errores.log`

En otras palabras, `bot ciper` funciona como una **carpeta de laboratorio histórico**, no como una unidad semántica limpia.

## 4. Hallazgos técnicos clave

### 4.1 Inconsistencias de nombres

- `bot ciper` tiene espacio en el nombre, lo que vuelve más frágiles scripts y automatizaciones.
- `requeriments.txt` tiene un error ortográfico.
- Se mezclan estilos de nombres:
  - `snake_case`
  - sufijos tipo `v2`
  - sufijos tipo `partial`
  - sufijos tipo `.bak`
  - nombres genéricos como `main.py`, `fix_data.py`

### 4.2 Inconsistencias documentales

- `README.md` ya no representa el estado completo del proyecto: describe una estructura centrada casi solo en La Tercera.
- `EMOL_IMPLEMENTACION.md` sí documenta Emol, pero como documento separado.
- No existe un índice maestro que explique:
  - qué archivos son vigentes,
  - cuáles son legacy,
  - cuáles son pruebas,
  - cuáles son solo depuración.

### 4.3 Inconsistencias de formatos y contenido

- `datos_latercera_ocde.csv` y `datos_emol_ocde.csv` usan campos estandarizados.
- `bot ciper/news_ciper_data.csv` usa otro esquema: `titulo,url,fecha,autor,cuerpo`.
- `bot ciper/news_ocde_data.json` es un JSON de otra lógica de extracción y solo contiene `El Mostrador`.
- `bot ciper/ocde_chile_scraping_v2.csv` sí usa el esquema consolidado estándar, pero pertenece a una corrida anterior y mezcla medios.

### 4.4 Inconsistencias de fechas

- `datos_latercera_ocde.csv` y `datos_emol_ocde.csv` usan `YYYY-MM-DD`.
- `bot ciper/urls_ciper_ocde.json` y `bot ciper/news_ciper_data.csv` usan `DD-MM-YYYY`.
- Esto dificulta ordenar cronológicamente y consolidar sin transformación previa.

### 4.5 Duplicados y pseudo-duplicados

No todos los respaldos `.bak` significan lo mismo:

- `datos_latercera_ocde.csv.bak`
  - Tiene las mismas 409 URLs que `datos_latercera_ocde.csv`.
  - Cambia principalmente la columna `autor`.
  - Debe entenderse como **versión previa del extractor**, no como copia idéntica.

- `datos_emol_ocde.csv.bak`
  - No es una copia del CSV actual.
  - Tiene 1645 filas versus 2104 del archivo actual.
  - Solo comparte 27 URLs con `datos_emol_ocde.csv`.
  - Debe tratarse como **snapshot de corrida distinta**.

- `datos_emol_ocde_v2_partial.csv`
  - Es un archivo intermedio/parcial.
  - No debería convivir en la raíz con resultados definitivos sin una etiqueta de estado más clara.

### 4.6 Problema importante de trazabilidad en Emol

`urls_emol_ocde.txt` guarda **paths relativos** como:

- `/detail/20170619204245185/...`

en lugar de URLs absolutas como:

- `https://www.emol.com/noticias/...`

Esto hace que:

- el archivo sea poco reutilizable por sí solo,
- la fase de descubrimiento quede menos portable,
- la traza entre “URLs descubiertas” y “URLs extraídas” sea peor que en La Tercera.

### 4.7 Paywall y cobertura real de Emol

Hallazgos sobre `datos_emol_ocde.csv`:

- 2104 filas finales.
- 2169 URLs descubiertas y guardadas.
- 903 filas corresponden a `www.elmercurio.com`.
- 903 filas están marcadas como `[Contenido bloqueado]`.

Conclusión: el dataset de Emol en realidad combina:

- contenido abierto,
- referencias útiles pero sin texto disponible,
- piezas de sitios asociados con paywall.

Esto no es un error, pero sí exige clasificar mejor el output.

### 4.8 Bloque legacy con semántica confusa

`bot ciper/news_ocde_data.json` sugiere por nombre un dataset general OCDE, pero contiene solo URLs de `www.elmostrador.cl`.

`bot ciper/ocde_chile_scraping_v2.csv` sí es un consolidado multimedio:

- 1943 filas
- Emol: 755
- La Tercera: 421
- BioBioChile: 409
- El Mostrador: 349
- CIPER: 9

Esto refuerza la necesidad de separar claramente:

- `datos por medio`
- `datos consolidados`
- `datos legacy`

### 4.9 Fechas mal normalizadas en CIPER

En `bot ciper/news_ciper_data.csv` y `bot ciper/urls_ciper_ocde.json`, la fecha aparece como `DD-MM-YYYY`.
No es incorrecto como texto, pero sí es inconsistente frente al resto del proyecto y complica análisis automáticos.

### 4.10 Archivos temporales y de depuración

Los archivos:

- `temp_ciper.html`
- `temp_ciper_article.html`
- `temp_ciper_article_2.html`
- `temp_ciper_article_utf8.html`

parecen conservar muestras HTML de diagnóstico. Son útiles para debugging, pero no deberían vivir junto a datasets finales sin una carpeta específica.

### 4.11 Archivo comprimido ambiguo

`grolox (1).rar` contiene prácticamente el mismo universo de archivos del bloque legacy.
Sin metadatos adicionales, debe tratarse como **archivo externo de respaldo o transferencia**, no como insumo operativo.

## 5. Perfil resumido de datasets relevantes

### `datos_latercera_ocde.csv`

- 409 filas
- 409 URLs únicas
- rango de fechas: `2009-06-11` a `2026-04-20`
- secciones dominantes:
  - `Pulso` (226)
  - `Histórico` (78)
  - `Pulso PM` (19)

Observación: el dataset está relativamente limpio y homogéneo.

### `datos_emol_ocde.csv`

- 2104 filas
- 2104 URLs únicas
- rango de fechas: `2001-01-17` a `2026-04-25`
- dominios:
  - `www.emol.com` (1015)
  - `www.elmercurio.com` (903)
  - `www.soychile.cl` (184)
  - `www.guioteca.com` (2)
- 903 filas con contenido bloqueado

Observación: es un dataset amplio, pero heterogéneo y con fuerte presencia de piezas sin texto.

### `bot ciper/news_ciper_data.csv`

- 144 filas
- 16 URLs duplicadas
- esquema distinto al resto

Observación: requiere normalización antes de consolidar.

### `bot ciper/news_ocde_data.json`

- 728 registros
- dominio único: `www.elmostrador.cl`

Observación: el nombre induce a pensar que es multimedio, pero no lo es.

### `bot ciper/ocde_chile_scraping_v2.csv`

- 1943 filas
- consolidado multimedio
- valor alto como evidencia histórica del proyecto

Observación: no debería eliminarse; debe pasar a categoría `legacy/consolidated`.

## 6. Propuesta de estructura de carpetas

No recomiendo mover todo de una vez. Propongo esta estructura objetivo:

```text
bots_medios_v3/
├── README.md
├── AUDITORIA_ORGANIZACION.md
├── docs/
│   ├── arquitectura/
│   ├── medios/
│   └── inventarios/
├── src/
│   ├── core/
│   ├── bots/
│   └── extractores/
├── data/
│   ├── raw/
│   │   ├── discovery/
│   │   ├── html_samples/
│   │   └── logs/
│   ├── processed/
│   │   ├── emol/
│   │   ├── latercera/
│   │   ├── ciper/
│   │   └── elmostrador/
│   ├── consolidated/
│   └── backups/
├── tests/
│   ├── scripts/
│   ├── fixtures/
│   └── outputs/
├── legacy/
│   ├── ciper_lab/
│   ├── monolith/
│   └── archives/
└── venv/
```

## 7. Reubicación recomendada por archivo

### Mantener como núcleo activo

- `base_bot.py` -> `src/core/base_bot.py`
- `config.py` -> `src/core/config.py`
- `bot_latercera.py` -> `src/bots/bot_latercera.py`
- `extractor_latercera.py` -> `src/extractores/extractor_latercera.py`
- `bot_emol.py` -> `src/bots/bot_emol.py`
- `extractor_emol.py` -> `src/extractores/extractor_emol.py`
- `run_all.py` -> raíz o `scripts/run_all.py`

### Documentación

- `README.md` -> se mantiene en raíz
- `EMOL_IMPLEMENTACION.md` -> `docs/medios/emol.md`
- esta auditoría -> `docs/inventarios/` en una etapa posterior

### Datos activos

- `urls_latercera_ocde.txt` -> `data/raw/discovery/latercera/`
- `datos_latercera_ocde.csv` -> `data/processed/latercera/`
- `urls_emol_ocde.txt` -> `data/raw/discovery/emol/`
- `datos_emol_ocde.csv` -> `data/processed/emol/`

### Respaldos

- `datos_latercera_ocde.csv.bak` -> `data/backups/latercera/`
- `datos_emol_ocde.csv.bak` -> `data/backups/emol/`
- `datos_emol_ocde_v2_partial.csv` -> `data/backups/emol/partial/`

### Tests

- `test_mock.py` -> `tests/scripts/test_mock_latercera.py`
- `test_emol.py` -> `tests/scripts/test_emol_smoke.py`
- `test_latercera_datos.csv` -> `tests/outputs/`
- `test_latercera_autor.csv` -> `tests/outputs/`
- `test_emol_datos.csv` -> `tests/outputs/`
- `test_emol_https.csv` -> `tests/outputs/`

### Legacy

- `bot ciper/` completo -> `legacy/ciper_lab/`
- `grolox (1).rar` -> `legacy/archives/`

## 8. Criterios de clasificación recomendados

Cada archivo debería poder responder cuatro preguntas:

1. **Etapa:** descubrimiento, extracción, limpieza, consolidación, prueba o archivo.
2. **Medio:** emol, latercera, ciper, elmostrador, biobio, multimedio.
3. **Estado:** activo, parcial, respaldo, temporal, legacy.
4. **Fecha de corrida:** cuándo fue generado o revisado.

Si un archivo no deja claras esas cuatro dimensiones por su nombre o carpeta, conviene reclasificarlo.

## 9. Convención sugerida de nombres

### Para archivos de descubrimiento de URLs

```text
{medio}_urls_{keyword}_{fecha_corrida}.txt
```

Ejemplos:

- `latercera_urls_ocde_2026-04-27.txt`
- `emol_urls_ocde_2026-04-27.txt`

### Para datasets procesados

```text
{medio}_articulos_{keyword}_{fecha_corrida}.csv
```

Ejemplos:

- `latercera_articulos_ocde_2026-04-27.csv`
- `emol_articulos_ocde_2026-04-27.csv`

### Para respaldos

```text
{medio}_articulos_{keyword}_{fecha_corrida}_backup_{motivo}.csv
```

Ejemplos:

- `latercera_articulos_ocde_2026-04-27_backup_pre_autor_fix.csv`
- `emol_articulos_ocde_2026-04-27_backup_partial_run.csv`

### Para HTML de depuración

```text
{medio}_html_debug_{contexto}_{fecha_corrida}.html
```

Ejemplo:

- `ciper_html_debug_article_encoding_2026-04-27.html`

## 10. Categorías temáticas sugeridas para análisis posterior

Dado el contenido observado, propongo estas categorías analíticas:

- `economia_macroeconomia`
- `reforma_tributaria`
- `pensiones_prevision`
- `educacion`
- `salud`
- `empleo_productividad`
- `desigualdad_pobreza`
- `medioambiente_sostenibilidad`
- `genero_cuidados`
- `politica_publica_regulacion`
- `ranking_indicadores_ocde`
- `relaciones_internacionales`
- `opinion_editorial`

Estas categorías no deberían inferirse solo por medio o sección. Conviene agregarlas luego como campo derivado.

## 11. Prioridades de revisión

### Prioridad alta

1. Crear una frontera clara entre **activo** y **legacy**.
2. Corregir o reemplazar `urls_emol_ocde.txt` por una versión con URLs absolutas.
3. Registrar qué respaldos `.bak` corresponden a qué cambio funcional.
4. Normalizar fechas de CIPER a `YYYY-MM-DD`.
5. Separar logs y HTML temporales del resto de outputs.

### Prioridad media

1. Renombrar `bot ciper` a una carpeta semántica sin espacios.
2. Renombrar `requeriments.txt`.
3. Actualizar `README.md` para reflejar el estado real del proyecto.
4. Unificar la nomenclatura de pruebas y outputs de prueba.

### Prioridad baja

1. Revisar si `venv/` debe conservarse dentro del proyecto o regenerarse desde un `requirements.txt` real.
2. Evaluar si `grolox (1).rar` debe mantenerse en la carpeta principal o archivarse fuera.

## 12. Plan recomendado de limpieza sin perder información

### Fase 1: documentar

- Mantener todos los archivos.
- Crear un inventario maestro.
- Marcar qué es activo, legacy, prueba, temporal y respaldo.

### Fase 2: reubicar sin alterar contenido

- Mover archivos a carpetas por tipo y estado.
- No renombrar datasets todavía si existen scripts que los referencian.
- Primero ajustar rutas y documentación.

### Fase 3: normalizar

- Reescribir nombres de archivos.
- Estandarizar fechas.
- Convertir URLs relativas en absolutas.
- Documentar backups con motivo.

### Fase 4: consolidar

- Generar un dataset consolidado moderno con esquema único.
- Mantener los datasets legacy intactos como evidencia histórica.

## 13. Archivos ambiguos o difíciles de clasificar

### `grolox (1).rar`

Clasificación sugerida: `archivo externo / respaldo histórico`.

Justificación:
- contiene materiales similares al bloque legacy;
- no está integrado al flujo actual;
- no tiene README asociado ni fecha de origen explícita.

### `datos_emol_ocde_v2_partial.csv`

Clasificación sugerida: `respaldo parcial / corrida incompleta`.

Justificación:
- el nombre indica parcialidad;
- no debe mezclarse con outputs finales.

### `bot ciper/news_ocde_data.json`

Clasificación sugerida: `legacy/elmostrador/processed`.

Justificación:
- por contenido pertenece a El Mostrador, no a todo OCDE Chile.

### `bot ciper/main.py`

Clasificación sugerida: `legacy/monolith`.

Justificación:
- concentra scraping multimedio de una generación anterior;
- convive mal con la arquitectura modular nueva.

## 14. Decisiones técnicas recomendadas

1. **No borrar ningún dataset legacy todavía.**  
   Primero deben quedar inventariados y contextualizados.

2. **No sobrescribir respaldos `.bak`.**  
   Hay evidencia de que algunos representan etapas funcionales distintas.

3. **No fusionar CIPER legacy con el núcleo actual sin mapeo de campos.**  
   El esquema no es homogéneo.

4. **Separar “resultado analítico” de “residuo operativo”.**  
   Logs y HTML temporales son valiosos, pero deben vivir fuera de `processed/`.

5. **Usar una tabla de trazabilidad simple.**  
   Idealmente un CSV o Markdown con:
   - archivo,
   - medio,
   - tipo,
   - estado,
   - fecha,
   - observaciones.

## 15. Conclusión operativa

El proyecto sí contiene material valioso y reutilizable, pero hoy está mezclado en tres ejes:

- arquitectura nueva vs. legacy,
- outputs finales vs. pruebas,
- datos por medio vs. consolidados multimedio.

La mejor estrategia no es “limpiar borrando”, sino **ordenar por capas y conservar contexto**.
La carpeta ya tiene un núcleo bastante sólido para `La Tercera` y `Emol`; el mayor trabajo pendiente es convertir el resto en material bien clasificado, con nombres estables y trazabilidad de versiones.
