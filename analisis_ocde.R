# =============================================================================
# Análisis: Cobertura mediática de la OCDE en Chile (2004–2026)
# Genera 5 gráficos en PNG usando ggplot2
# =============================================================================
# Requisitos: ggplot2, dplyr, tidyr, scales, readr, forcats, stringr
# Instalación: install.packages(c("ggplot2","dplyr","tidyr","scales","readr","forcats","stringr","viridis"))
# =============================================================================

library(ggplot2)
library(dplyr)
library(tidyr)
library(scales)
library(readr)
library(forcats)
library(stringr)
library(viridis)

# --- Configuración general ---
BASE_DIR  <- dirname(rstudioapi::getSourceEditorContext()$path)
# Si no usas RStudio, descomenta la siguiente línea y ajusta la ruta:
# BASE_DIR <- "/Users/franciscoeduardo/Desktop/SCRAPPING OCDE"

CSV_PATH   <- file.path(BASE_DIR, "datos_ocde_limpio.csv")
GRAFICOS   <- file.path(BASE_DIR, "graficos")
dir.create(GRAFICOS, showWarnings = FALSE)

# Paleta monocromática azul
AZUL_OSCURO  <- "#0D3B6B"
AZUL_MEDIO   <- "#1C6EA4"
AZUL_CLARO   <- "#7FB3D3"
AZUL_MUY_CLR <- "#D6EAF8"

# Tipografía consistente
FONT_BASE <- "sans"
TITULO_SIZE <- 14
SUBTITULO_SIZE <- 11
ETIQUETA_SIZE  <- 9

theme_ocde <- function() {
  theme_minimal(base_family = FONT_BASE, base_size = 11) +
    theme(
      plot.title       = element_text(size = TITULO_SIZE, face = "bold",
                                      color = AZUL_OSCURO, margin = margin(b = 6)),
      plot.subtitle    = element_text(size = SUBTITULO_SIZE, color = "grey40",
                                      margin = margin(b = 10)),
      plot.caption     = element_text(size = 8, color = "grey55", hjust = 1),
      axis.title       = element_text(size = ETIQUETA_SIZE, color = "grey30"),
      axis.text        = element_text(size = 8.5, color = "grey30"),
      axis.text.x      = element_text(angle = 45, hjust = 1),
      panel.grid.minor = element_blank(),
      panel.grid.major.x = element_blank(),
      panel.grid.major.y = element_line(color = "grey90", linewidth = 0.4),
      plot.background  = element_rect(fill = "white", color = NA),
      panel.background = element_rect(fill = "white", color = NA),
      legend.position  = "bottom",
      legend.title     = element_text(size = 9, face = "bold"),
      legend.text      = element_text(size = 8.5),
      plot.margin      = margin(t = 12, r = 15, b = 10, l = 10)
    )
}

# --- Carga de datos ---
df <- read_csv(CSV_PATH, show_col_types = FALSE) %>%
  mutate(
    anio = as.integer(anio),
    mes  = as.integer(mes)
  )

cat("Total de artículos cargados:", nrow(df), "\n")
cat("Medios:", paste(unique(df$medio), collapse = ", "), "\n")
cat("Rango años:", min(df$anio), "-", max(df$anio), "\n")


# =============================================================================
# G1 — Serie temporal con línea de tendencia y anotaciones de peaks
# =============================================================================
por_anio <- df %>%
  count(anio) %>%
  filter(!is.na(anio))

peaks <- tibble(
  anio = c(2010, 2011, 2013.5, 2018, 2022),
  label = c(
    "Chile ingresa\na la OCDE",
    "Protestas\nestudiantiles/PISA",
    "Reforma\ntributaria/Piketty",
    "Crisis AFP/\npensiones",
    "Reforma\nprevisional"
  )
)

# Obtener los valores n para cada peak (aproximado)
peaks_n <- por_anio %>%
  filter(anio %in% c(2010, 2011, 2013, 2014, 2018, 2022)) %>%
  group_by(anio = ifelse(anio %in% c(2013, 2014), 2013.5, as.numeric(anio))) %>%
  summarise(n = mean(n), .groups = "drop")

y_max <- max(por_anio$n) * 1.3

g1 <- ggplot(por_anio, aes(x = anio, y = n)) +
  # Barras
  geom_col(fill = AZUL_CLARO, color = NA, width = 0.75) +
  # Línea de tendencia suavizada (loess)
  geom_smooth(method = "loess", se = FALSE, color = AZUL_OSCURO,
              linewidth = 1.2, span = 0.4) +
  # Anotaciones de peaks
  annotate("segment", x = 2010, xend = 2010,
           y = por_anio$n[por_anio$anio == 2010] + 2,
           yend = por_anio$n[por_anio$anio == 2010] * 1.4,
           color = AZUL_OSCURO, linewidth = 0.5, linetype = "dashed") +
  annotate("text", x = 2010,
           y = por_anio$n[por_anio$anio == 2010] * 1.45,
           label = "Chile ingresa\na la OCDE",
           size = 2.8, color = AZUL_OSCURO, hjust = 0.5, fontface = "italic") +
  annotate("segment", x = 2011, xend = 2011,
           y = por_anio$n[por_anio$anio == 2011] + 2,
           yend = por_anio$n[por_anio$anio == 2011] * 1.35,
           color = AZUL_MEDIO, linewidth = 0.5, linetype = "dashed") +
  annotate("text", x = 2011,
           y = por_anio$n[por_anio$anio == 2011] * 1.42,
           label = "Protestas\nestudiantiles/PISA",
           size = 2.8, color = AZUL_MEDIO, hjust = 0.5, fontface = "italic") +
  annotate("segment", x = 2014, xend = 2014,
           y = por_anio$n[por_anio$anio == 2014] + 2,
           yend = por_anio$n[por_anio$anio == 2014] * 1.35,
           color = AZUL_OSCURO, linewidth = 0.5, linetype = "dashed") +
  annotate("text", x = 2014,
           y = por_anio$n[por_anio$anio == 2014] * 1.42,
           label = "Reforma\ntributaria/Piketty",
           size = 2.8, color = AZUL_OSCURO, hjust = 0.5, fontface = "italic") +
  annotate("segment", x = 2018, xend = 2018,
           y = por_anio$n[por_anio$anio == 2018] + 2,
           yend = por_anio$n[por_anio$anio == 2018] * 1.3,
           color = AZUL_MEDIO, linewidth = 0.5, linetype = "dashed") +
  annotate("text", x = 2018,
           y = por_anio$n[por_anio$anio == 2018] * 1.37,
           label = "Crisis AFP/\npensiones",
           size = 2.8, color = AZUL_MEDIO, hjust = 0.5, fontface = "italic") +
  annotate("segment", x = 2022, xend = 2022,
           y = por_anio$n[por_anio$anio == 2022] + 2,
           yend = por_anio$n[por_anio$anio == 2022] * 1.3,
           color = AZUL_OSCURO, linewidth = 0.5, linetype = "dashed") +
  annotate("text", x = 2022,
           y = por_anio$n[por_anio$anio == 2022] * 1.37,
           label = "Reforma\nprevisional",
           size = 2.8, color = AZUL_OSCURO, hjust = 0.5, fontface = "italic") +
  scale_x_continuous(breaks = seq(2004, 2026, 2)) +
  scale_y_continuous(expand = expansion(mult = c(0, 0.08)),
                     limits = c(0, y_max)) +
  labs(
    title    = "Cobertura mediática de la OCDE en Chile (2004–2026)",
    subtitle = "Número de artículos publicados por año. Línea: tendencia LOESS",
    x = "Año",
    y = "N.° de artículos",
    caption  = "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER"
  ) +
  theme_ocde()

ggsave(file.path(GRAFICOS, "g1_serie_temporal.png"), g1,
       width = 12, height = 6.5, dpi = 150, bg = "white")
cat("✓ g1_serie_temporal.png guardado\n")


# =============================================================================
# G2 — Barras apiladas por año y medio (2009–2026)
# =============================================================================
COLORES_MEDIO <- c(
  "Emol"          = "#1C6EA4",
  "La Tercera"    = "#2E86AB",
  "BioBío"        = "#A8DADC",
  "El Mostrador"  = "#457B9D",
  "CIPER"         = "#1D3557"
)

por_anio_medio <- df %>%
  filter(anio >= 2009) %>%
  count(anio, medio) %>%
  mutate(medio = factor(medio,
           levels = c("Emol", "La Tercera", "BioBío", "El Mostrador", "CIPER")))

g2 <- ggplot(por_anio_medio, aes(x = factor(anio), y = n, fill = medio)) +
  geom_col(width = 0.8, color = NA) +
  scale_fill_manual(values = COLORES_MEDIO, name = "Medio") +
  scale_y_continuous(expand = expansion(mult = c(0, 0.05))) +
  labs(
    title    = "Distribución de artículos por año y medio (2009–2026)",
    subtitle = "Total de publicaciones sobre la OCDE por medio periodístico",
    x = "Año",
    y = "N.° de artículos",
    caption  = "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER"
  ) +
  theme_ocde() +
  guides(fill = guide_legend(nrow = 1, title.position = "left"))

ggsave(file.path(GRAFICOS, "g2_por_medio.png"), g2,
       width = 13, height = 6.5, dpi = 150, bg = "white")
cat("✓ g2_por_medio.png guardado\n")


# =============================================================================
# G3 — Heatmap estacionalidad (mes × año)
# =============================================================================
meses_nombres <- c("Ene","Feb","Mar","Abr","May","Jun",
                   "Jul","Ago","Sep","Oct","Nov","Dic")

heatmap_data <- df %>%
  filter(!is.na(mes)) %>%
  count(anio, mes) %>%
  mutate(
    mes_label = factor(meses_nombres[mes], levels = rev(meses_nombres))
  )

g3 <- ggplot(heatmap_data, aes(x = factor(anio), y = mes_label, fill = n)) +
  geom_tile(color = "white", linewidth = 0.3) +
  scale_fill_gradient(
    low  = AZUL_MUY_CLR,
    high = AZUL_OSCURO,
    name = "Artículos",
    guide = guide_colorbar(barwidth = 8, barheight = 0.6,
                           title.position = "left",
                           title.vjust = 0.8)
  ) +
  labs(
    title    = "Estacionalidad de la cobertura sobre la OCDE (2004–2026)",
    subtitle = "N.° de artículos por mes y año. Intensidad de azul indica mayor cobertura",
    x = "Año",
    y = NULL,
    caption  = "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER"
  ) +
  theme_ocde() +
  theme(
    axis.text.x       = element_text(angle = 45, hjust = 1, size = 7.5),
    panel.grid.major.y = element_blank(),
    panel.grid.major.x = element_blank(),
    legend.position   = "bottom"
  )

ggsave(file.path(GRAFICOS, "g3_estacionalidad.png"), g3,
       width = 14, height = 5.5, dpi = 150, bg = "white")
cat("✓ g3_estacionalidad.png guardado\n")


# =============================================================================
# G4 — Ratio artículos que mencionan OCDE/OECD en el título
# =============================================================================
ratio_titulo <- df %>%
  group_by(anio) %>%
  summarise(
    total    = n(),
    con_ocde = sum(menciona_ocde_titulo == "si", na.rm = TRUE),
    ratio    = con_ocde / total * 100,
    .groups  = "drop"
  ) %>%
  filter(!is.na(anio))

# Tendencia lineal para destacar la caída
lm_fit <- lm(ratio ~ anio, data = ratio_titulo)
trend_df <- tibble(
  anio  = range(ratio_titulo$anio),
  ratio = predict(lm_fit, newdata = data.frame(anio = range(ratio_titulo$anio)))
)

g4 <- ggplot(ratio_titulo, aes(x = anio, y = ratio)) +
  geom_line(color = AZUL_CLARO, linewidth = 1.1) +
  geom_point(color = AZUL_OSCURO, size = 2.2) +
  geom_line(data = trend_df, aes(x = anio, y = ratio),
            color = "#E74C3C", linewidth = 1, linetype = "dashed",
            inherit.aes = FALSE) +
  annotate("text",
           x = max(ratio_titulo$anio) - 1,
           y = predict(lm_fit, newdata = data.frame(anio = max(ratio_titulo$anio))) + 3,
           label = "Tendencia\ndecreciente",
           color = "#E74C3C", size = 3, fontface = "italic", hjust = 1) +
  scale_x_continuous(breaks = seq(2004, 2026, 2)) +
  scale_y_continuous(labels = function(x) paste0(round(x), "%"),
                     limits = c(0, 100),
                     expand = expansion(mult = c(0.02, 0.05))) +
  labs(
    title    = "Evolución del ratio de artículos con 'OCDE'/'OECD' en el título",
    subtitle = "% de artículos donde el término aparece explícitamente en el título. Línea roja: tendencia lineal",
    x = "Año",
    y = "% artículos con OCDE en título",
    caption  = "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER"
  ) +
  theme_ocde()

ggsave(file.path(GRAFICOS, "g4_ratio_titulo.png"), g4,
       width = 12, height = 5.5, dpi = 150, bg = "white")
cat("✓ g4_ratio_titulo.png guardado\n")


# =============================================================================
# G5 — Tipo de pieza por medio (barras con porcentajes)
# =============================================================================
# Filtrar tipos poco frecuentes
tipo_filtrado <- df %>%
  mutate(tipo_pieza = case_when(
    tipo_pieza %in% c("Blog", "Carta", "Entrevista", "Cultura") ~ "Otro",
    TRUE ~ tipo_pieza
  )) %>%
  count(medio, tipo_pieza) %>%
  group_by(medio) %>%
  mutate(pct = n / sum(n) * 100) %>%
  ungroup() %>%
  mutate(
    tipo_pieza = factor(tipo_pieza,
      levels = c("Noticia", "Opinión", "Otro")),
    medio = factor(medio, levels = c("BioBío", "Emol", "La Tercera",
                                      "El Mostrador", "CIPER"))
  )

COLORES_TIPO <- c(
  "Noticia" = AZUL_OSCURO,
  "Opinión" = AZUL_MEDIO,
  "Otro"    = AZUL_CLARO
)

g5 <- ggplot(tipo_filtrado, aes(x = medio, y = pct, fill = tipo_pieza)) +
  geom_col(position = "fill", width = 0.65, color = "white", linewidth = 0.3) +
  geom_text(aes(label = ifelse(pct >= 5, paste0(round(pct), "%"), "")),
            position = position_fill(vjust = 0.5),
            color = "white", size = 3.2, fontface = "bold") +
  scale_fill_manual(values = COLORES_TIPO, name = "Tipo de pieza") +
  scale_y_continuous(labels = percent_format(accuracy = 1),
                     expand = expansion(mult = c(0, 0.02))) +
  labs(
    title    = "Distribución del tipo de pieza por medio periodístico",
    subtitle = "Porcentaje de artículos según tipo. Etiquetas: porcentajes ≥ 5%",
    x = NULL,
    y = "Proporción",
    caption  = "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER"
  ) +
  theme_ocde() +
  theme(
    axis.text.x      = element_text(angle = 0, hjust = 0.5, size = 10),
    panel.grid.major.y = element_line(color = "grey90", linewidth = 0.4)
  ) +
  guides(fill = guide_legend(nrow = 1, title.position = "left"))

ggsave(file.path(GRAFICOS, "g5_tipo_medio.png"), g5,
       width = 10, height = 5.5, dpi = 150, bg = "white")
cat("✓ g5_tipo_medio.png guardado\n")

cat("\n=== Todos los gráficos generados en:", GRAFICOS, "===\n")
