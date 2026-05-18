"""
generar_graficos.py
===================
Genera los 5 gráficos del análisis de cobertura de la OCDE en medios chilenos.
Requiere: pandas, matplotlib, scipy  (pip install pandas matplotlib scipy)

Uso:
    python generar_graficos.py

Los PNG se guardan en: <directorio del script>/graficos/
"""

import os
import sys
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy.ndimage import gaussian_filter1d
import warnings
warnings.filterwarnings('ignore')

# ─── Rutas ───────────────────────────────────────────────────────────────────
BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
CSV_PATH  = os.path.join(BASE_DIR, "datos_ocde_limpio.csv")
GRAFICOS  = os.path.join(BASE_DIR, "graficos")
os.makedirs(GRAFICOS, exist_ok=True)

# ─── Paleta monocromática azul ────────────────────────────────────────────────
AZUL_OSCURO = "#0D3B6B"
AZUL_MEDIO  = "#1C6EA4"
AZUL_CLARO  = "#7FB3D3"
AZUL_MUY_C  = "#D6EAF8"

# ─── Configuración global de matplotlib ──────────────────────────────────────
plt.rcParams.update({
    'font.family':         'DejaVu Sans',
    'axes.spines.top':     False,
    'axes.spines.right':   False,
    'figure.facecolor':    'white',
    'axes.facecolor':      'white',
})

# ─── Carga de datos ───────────────────────────────────────────────────────────
print(f"Leyendo: {CSV_PATH}")
df = pd.read_csv(CSV_PATH, encoding='utf-8-sig')
df['anio'] = pd.to_numeric(df['anio'], errors='coerce').astype('Int64')
df['mes']  = pd.to_numeric(df['mes'],  errors='coerce').astype('Int64')
df = df.dropna(subset=['anio'])
df['anio_int'] = df['anio'].astype(int)
print(f"  Total: {len(df)} artículos | Años: {df['anio_int'].min()}–{df['anio_int'].max()}")
print(f"  Medios: {', '.join(sorted(df['medio'].unique()))}\n")


# =============================================================================
# G1 — Serie temporal con tendencia suavizada y anotaciones de peaks
# =============================================================================
def g1_serie_temporal():
    por_anio = df.groupby('anio_int').size().reset_index(name='n').sort_values('anio_int')
    years  = por_anio['anio_int'].values
    counts = por_anio['n'].values
    ymax   = int(max(counts))

    fig, ax = plt.subplots(figsize=(13, 6.5))

    # Barras
    ax.bar(years, counts, color=AZUL_CLARO, width=0.75, zorder=2)

    # Tendencia suavizada (Gaussian, equivalente a LOESS con span bajo)
    smooth = gaussian_filter1d(counts.astype(float), sigma=1.5)
    ax.plot(years, smooth, color=AZUL_OSCURO, linewidth=2.2, zorder=3,
            label='Tendencia suavizada')

    # Anotaciones de peaks
    peaks = {
        2010: "Chile ingresa\na la OCDE",
        2011: "Protestas\nestudiantiles/PISA",
        2014: "Reforma\ntributaria/Piketty",
        2018: "Crisis AFP/\npensiones",
        2022: "Reforma\nprevisional",
    }
    for yr, lbl in peaks.items():
        if yr in years:
            idx  = list(years).index(yr)
            yval = counts[idx]
            ax.annotate(
                lbl,
                xy=(yr, yval),
                xytext=(yr, yval + ymax * 0.28),
                arrowprops=dict(arrowstyle='-', color=AZUL_OSCURO,
                                lw=0.8, linestyle='dashed'),
                ha='center', va='bottom', fontsize=7.5,
                color=AZUL_OSCURO, fontstyle='italic',
                bbox=dict(boxstyle='round,pad=0.2', fc='white', ec='none', alpha=0.8),
            )

    ax.set_xlim(years[0] - 0.8, years[-1] + 0.8)
    ax.set_ylim(0, ymax * 1.70)
    ax.set_xticks(years[::2])
    ax.set_xticklabels(years[::2], rotation=45, ha='right', fontsize=8.5)
    ax.yaxis.grid(True, color='#f0f0f0', linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    ax.set_xlabel("Año", fontsize=9, color='#444')
    ax.set_ylabel("N.° de artículos", fontsize=9, color='#444')
    ax.set_title(
        "Cobertura mediática de la OCDE en Chile (2004–2026)",
        fontsize=14, fontweight='bold', color=AZUL_OSCURO, pad=12,
    )
    ax.text(0.5, 1.005,
            "N.° de artículos por año · Tendencia  suavizada",
            transform=ax.transAxes, ha='center', fontsize=9.5,
            color='#666', style='italic')
    ax.text(0.99, -0.14,
            "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER",
            transform=ax.transAxes, ha='right', fontsize=8, color='#888')

    out = os.path.join(GRAFICOS, "g1_serie_temporal.png")
    plt.tight_layout()
    plt.savefig(out, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()
    print(f"  ✓ {out}")


# =============================================================================
# G2 — Barras apiladas por año y medio (2009–2026)
# =============================================================================
def g2_por_medio():
    COLORES_MEDIO = {
        'Emol':         '#1C6EA4',
        'La Tercera':   '#2E86AB',
        'BioBío':       '#A8DADC',
        'El Mostrador': '#457B9D',
        'CIPER':        '#1D3557',
    }
    MEDIOS_ORDER = ['Emol', 'La Tercera', 'BioBío', 'El Mostrador', 'CIPER']

    df2 = df[df['anio_int'] >= 2009].copy()
    pivot = df2.groupby(['anio_int', 'medio']).size().unstack(fill_value=0)
    pivot = pivot[[m for m in MEDIOS_ORDER if m in pivot.columns]]
    years2 = pivot.index.values

    fig, ax = plt.subplots(figsize=(14, 6.5))
    bottom = np.zeros(len(pivot))

    for medio in pivot.columns:
        vals = pivot[medio].values
        ax.bar(years2, vals, bottom=bottom,
               color=COLORES_MEDIO[medio], label=medio, width=0.75, zorder=2)
        bottom += vals

    ax.set_xticks(years2)
    ax.set_xticklabels(years2, rotation=45, ha='right', fontsize=8.5)
    ax.yaxis.grid(True, color='#f0f0f0', linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    ax.set_xlim(years2[0] - 0.8, years2[-1] + 0.8)
    ax.set_ylim(0, bottom.max() * 1.12)
    ax.set_xlabel("Año", fontsize=9, color='#444')
    ax.set_ylabel("N.° de artículos", fontsize=9, color='#444')
    ax.set_title(
        "Distribución de artículos por año y medio (2009–2026)",
        fontsize=14, fontweight='bold', color=AZUL_OSCURO, pad=12,
    )
    ax.text(0.5, 1.005,
            "Total de publicaciones sobre la OCDE por medio",
            transform=ax.transAxes, ha='center', fontsize=9.5,
            color='#666', style='italic')
    ax.text(0.99, -0.14,
            "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER",
            transform=ax.transAxes, ha='right', fontsize=8, color='#888')
    ax.legend(loc='upper left', fontsize=9, framealpha=0.9, ncol=5)

    out = os.path.join(GRAFICOS, "g2_por_medio.png")
    plt.tight_layout()
    plt.savefig(out, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()
    print(f"  ✓ {out}")


# =============================================================================
# G3 — Heatmap estacionalidad mes × año
# =============================================================================
def g3_estacionalidad():
    MESES = ["Ene","Feb","Mar","Abr","May","Jun",
             "Jul","Ago","Sep","Oct","Nov","Dic"]

    heat = df.dropna(subset=['mes']).copy()
    heat['mes_int'] = heat['mes'].astype(int)
    grp = heat.groupby(['anio_int', 'mes_int']).size().reset_index(name='n')
    pivot_h = grp.pivot(index='mes_int', columns='anio_int', values='n').fillna(0)
    pivot_h.index = [MESES[i - 1] for i in pivot_h.index]
    pivot_h = pivot_h.iloc[::-1]   # enero arriba

    fig, ax = plt.subplots(figsize=(16, 5.5))
    im = ax.imshow(pivot_h.values, aspect='auto', cmap='Blues',
                   interpolation='nearest', vmin=0)

    col_years = [str(int(c)) for c in pivot_h.columns]
    ax.set_xticks(range(len(col_years)))
    ax.set_xticklabels(col_years, rotation=45, ha='right', fontsize=8)
    ax.set_yticks(range(len(pivot_h.index)))
    ax.set_yticklabels(pivot_h.index, fontsize=9)

    # Líneas de cuadrícula blancas
    for x in np.arange(-0.5, len(col_years) - 0.5, 1):
        ax.axvline(x, color='white', lw=0.5)
    for y in np.arange(-0.5, len(pivot_h.index) - 0.5, 1):
        ax.axhline(y, color='white', lw=0.5)

    cbar = plt.colorbar(im, ax=ax, orientation='horizontal',
                        pad=0.12, shrink=0.35, aspect=20)
    cbar.set_label("N.° artículos", fontsize=9)
    cbar.ax.tick_params(labelsize=8)

    ax.set_title(
        "Estacionalidad de la cobertura sobre la OCDE (2004–2026)",
        fontsize=14, fontweight='bold', color=AZUL_OSCURO, pad=12,
    )
    ax.text(0.5, 1.005,
            "N.° de artículos por mes y año · Mayor intensidad = más cobertura · Enero arriba",
            transform=ax.transAxes, ha='center', fontsize=9.5,
            color='#666', style='italic')
    ax.text(0.99, -0.22,
            "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER",
            transform=ax.transAxes, ha='right', fontsize=8, color='#888')

    out = os.path.join(GRAFICOS, "g3_estacionalidad.png")
    plt.tight_layout()
    plt.savefig(out, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()
    print(f"  ✓ {out}")


# =============================================================================
# G4 — Ratio artículos con OCDE/OECD en el título por año
# =============================================================================
def g4_ratio_titulo():
    ratio = (
        df.groupby('anio_int')
        .apply(lambda x: pd.Series({
            'total':    len(x),
            'con_ocde': (x['menciona_ocde_titulo'] == 'si').sum(),
        }), include_groups=False)
        .reset_index()
    )
    ratio['pct'] = ratio['con_ocde'] / ratio['total'] * 100
    ratio = ratio.sort_values('anio_int').dropna()
    yrs  = ratio['anio_int'].values.astype(int)
    pcts = ratio['pct'].values

    # Tendencia lineal
    z = np.polyfit(yrs, pcts, 1)
    p = np.poly1d(z)
    trend_x = np.array([yrs[0], yrs[-1]])
    trend_y = p(trend_x)

    fig, ax = plt.subplots(figsize=(12, 5.5))
    ax.plot(yrs, pcts, color=AZUL_CLARO, linewidth=1.8, zorder=2)
    ax.scatter(yrs, pcts, color=AZUL_OSCURO, s=45, zorder=3)
    ax.plot(trend_x, trend_y, color='#E74C3C', linewidth=1.5,
            linestyle='--', zorder=4, label='Tendencia lineal')
    ax.text(trend_x[-1] - 1, trend_y[-1] + 5,
            "Tendencia\ndecreciente",
            color='#E74C3C', fontsize=8.5, ha='right', style='italic')

    ax.set_xticks(yrs[::2])
    ax.set_xticklabels(yrs[::2], rotation=45, ha='right', fontsize=8.5)
    ax.yaxis.grid(True, color='#f0f0f0', linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    ax.set_xlim(yrs[0] - 0.8, yrs[-1] + 0.8)
    ax.set_ylim(0, 100)
    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda x, _: f"{int(x)}%"))
    ax.set_xlabel("Año", fontsize=9, color='#444')
    ax.set_ylabel("% artículos con OCDE en título", fontsize=9, color='#444')
    ax.set_title(
        "Evolución del ratio de artículos con 'OCDE'/'OECD' en el título",
        fontsize=13.5, fontweight='bold', color=AZUL_OSCURO, pad=12,
    )
    ax.text(0.5, 1.005,
            "% de artículos donde el término aparece en el título",
            transform=ax.transAxes, ha='center', fontsize=9.5,
            color='#666', style='italic')
    ax.text(0.99, -0.14,
            "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER",
            transform=ax.transAxes, ha='right', fontsize=8, color='#888')

    out = os.path.join(GRAFICOS, "g4_ratio_titulo.png")
    plt.tight_layout()
    plt.savefig(out, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()
    print(f"  ✓ {out}")


# =============================================================================
# G5 — Tipo de pieza por medio (barras 100% apiladas con porcentajes)
# =============================================================================
def g5_tipo_medio():
    COLORES_TIPO = {
        'Noticia': AZUL_OSCURO,
        'Opinión': AZUL_MEDIO,
        'Otro':    AZUL_CLARO,
    }
    TIPOS_ORDER  = ['Noticia', 'Opinión', 'Otro']
    MEDIOS_ORDER = ['BioBío', 'Emol', 'La Tercera', 'El Mostrador', 'CIPER']

    df5 = df.copy()
    df5['tipo2'] = df5['tipo_pieza'].map(
        lambda x: x if x in ('Noticia', 'Opinión') else 'Otro')

    pivot5 = df5.groupby(['medio', 'tipo2']).size().unstack(fill_value=0)
    pivot5 = pivot5[[t for t in TIPOS_ORDER if t in pivot5.columns]]
    pct5   = pivot5.div(pivot5.sum(axis=1), axis=0) * 100
    pct5   = pct5.reindex([m for m in MEDIOS_ORDER if m in pct5.index])

    x      = np.arange(len(pct5))
    bottom = np.zeros(len(pct5))

    fig, ax = plt.subplots(figsize=(10, 5.5))
    for tipo in pct5.columns:
        vals = pct5[tipo].values
        ax.bar(x, vals, bottom=bottom,
               color=COLORES_TIPO[tipo], label=tipo, width=0.55, zorder=2)
        for i, (val, bot) in enumerate(zip(vals, bottom)):
            if val >= 5:
                ax.text(i, bot + val / 2, f"{val:.0f}%",
                        ha='center', va='center',
                        fontsize=9.5, color='white', fontweight='bold')
        bottom += vals

    ax.set_xticks(x)
    ax.set_xticklabels(pct5.index, fontsize=11)
    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda v, _: f"{int(v)}%"))
    ax.set_ylim(0, 108)
    ax.yaxis.grid(True, color='#f0f0f0', linewidth=0.6, zorder=0)
    ax.set_axisbelow(True)
    ax.set_ylabel("Proporción", fontsize=9, color='#444')
    ax.set_title(
        "Distribución del tipo de pieza por medio periodístico",
        fontsize=14, fontweight='bold', color=AZUL_OSCURO, pad=12,
    )
    ax.text(0.5, 1.005,
            "Porcentaje de artículos según tipo de pieza · Etiquetas: valores ≥ 5%",
            transform=ax.transAxes, ha='center', fontsize=9.5,
            color='#666', style='italic')
    ax.text(0.99, -0.12,
            "Fuente: Emol, La Tercera, El Mostrador, BioBío, CIPER",
            transform=ax.transAxes, ha='right', fontsize=8, color='#888')
    ax.legend(loc='upper right', fontsize=9.5, framealpha=0.9, ncol=3)

    out = os.path.join(GRAFICOS, "g5_tipo_medio.png")
    plt.tight_layout()
    plt.savefig(out, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()
    print(f"  ✓ {out}")


# ─── Ejecución ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Generando gráficos...\n")
    g1_serie_temporal()
    g2_por_medio()
    g3_estacionalidad()
    g4_ratio_titulo()
    g5_tipo_medio()
    print(f"\n=== 5 gráficos guardados en: {GRAFICOS} ===")
