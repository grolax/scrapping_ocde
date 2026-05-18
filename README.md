# Bots de Medios Específicos - OCDE

Proyecto de scraping y organización documental sobre noticias chilenas relacionadas con la OCDE.

## Estructura actual

```text
bots_medios_v3/
├── base_bot.py
├── config.py
├── run_all.py
├── README.md
├── AUDITORIA_ORGANIZACION.md
├── emol/
├── latercera/
├── ciper/
├── elmostrador/
├── multimedio/
└── venv/
```

## Criterio de organización

- `emol/`: código, datos, backups, logs y pruebas que refieren a Emol.
- `latercera/`: código, datos, backups, logs y pruebas que refieren a La Tercera.
- `ciper/`: scraper y artefactos específicos de CIPER.
- `elmostrador/`: scraper y salidas de El Mostrador.
- `multimedio/`: scripts o datasets que mezclan varios medios.
- raíz: archivos comunes a todo el proyecto.

## Uso rápido

### Ejecutar La Tercera

```bash
python run_all.py latercera
```

Archivos de salida:

- `latercera/urls_latercera_ocde.txt`
- `latercera/datos_latercera_ocde.csv`

### Ejecutar Emol

```bash
python run_all.py emol
```

Archivos de salida:

- `emol/urls_emol_ocde.txt`
- `emol/datos_emol_ocde.csv`

### Ejecutar scripts directos por medio

```bash
python latercera/bot_latercera.py
python latercera/extractor_latercera.py
python emol/bot_emol.py
python emol/extractor_emol.py
```

## Campos CSV estándar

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

- `AUDITORIA_ORGANIZACION.md` documenta los hallazgos de orden y trazabilidad.
- `multimedio/ocde_chile_scraping_v2.csv` corresponde a una corrida legacy consolidada.
- En `emol/`, el extractor puede incluir artículos abiertos y artículos con paywall marcados como `[Contenido bloqueado]`.
