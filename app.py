"""Dashboard BI Interactivo — Subsidios de Vivienda Asignados en Colombia (2003–2026)."""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from build_warehouse import WAREHOUSE_PATH, build_warehouse  # noqa: E402                                                                                                                                  

st.set_page_config(                                                                                                                                                                                        
    page_title="Subsidios de Vivienda Colombia — BI",                                                                                                                                                      
    page_icon="🏠",                                                                                                                                                                                        
    layout="wide",
    initial_sidebar_state="expanded",
)

COLOR_PRIMARY = "#1B4965"
COLOR_ACCENT = "#E07A5F"
MACRO_ESTADO_COLORS = {                                                                                                                                                                                    
    "Asignado / Efectivo": "#2A9D8F",
    "Vencido / Pérdida de Vigencia": "#E9C46A",
    "Renuncia": "#F4A261",
    "Revocado / Restituido / Sancionado": "#E76F51",
    "Anulado / Depuración": "#8D99AE",
}
                                                                                                                                                                                                            

def format_cop_compact(value: float) -> str:
    """Formatea montos en COP nominales a escala legible (Billones / Mil Millones / Millones)."""
    if value >= 1e12:
        return f"${value / 1e12:,.2f} B"
    if value >= 1e9:
        return f"${value / 1e9:,.1f} MM"
    if value >= 1e6:
        return f"${value / 1e6:,.1f} M"
    return f"${value:,.0f}"


def wrap_axis_label(text: str, width: int = 20) -> str:
    """Divide etiquetas largas del eje Y en máximo 2 líneas usando <br>."""
    return textwrap.fill(text, width=width).replace("\n", "<br>")


@st.cache_data(show_spinner="Cargando capa Gold (DuckDB)...")
def load_gold_views() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Asegura que el warehouse exista y consulta las vistas SQL de la capa Gold."""
    if not WAREHOUSE_PATH.exists():
        build_warehouse()

    con = duckdb.connect(str(WAREHOUSE_PATH), read_only=True)
    try:
        df_main = con.sql("SELECT * FROM vw_subsidios_analitico").df()
        df_zeros = con.sql("SELECT * FROM vw_auditoria_registros_cero").df()
    finally:
        con.close()

    df_main["valor_asignado"] = pd.to_numeric(df_main["valor_asignado"], errors="coerce")
    df_main["valor_promedio_hogar"] = pd.to_numeric(df_main["valor_promedio_hogar"], errors="coerce")
    df_main["hogares"] = pd.to_numeric(df_main["hogares"], errors="coerce").astype("int64")
    df_main["anio_asignacion"] = df_main["anio_asignacion"].astype("int64")
    return df_main, df_zeros


def render_checklist_filter(
    title: str,
    options: list[str],
    key_prefix: str,
    all_label: str = "Todas",
    none_label: str = "Ninguna",
) -> list[str]:
    """Checklist con contador y botones Todas/Ninguna usando st.session_state."""
    for opt in options:
        k = f"{key_prefix}_{opt}"
        if k not in st.session_state:
            st.session_state[k] = True

    selected_count = sum(bool(st.session_state[f"{key_prefix}_{opt}"]) for opt in options)

    def _set_all(val: bool) -> None:
        for opt in options:
            st.session_state[f"{key_prefix}_{opt}"] = val

    with st.sidebar.expander(f"{title} ({selected_count}/{len(options)})", expanded=True):
        c1, c2 = st.columns(2)
        c1.button(all_label, key=f"{key_prefix}_all", on_click=_set_all, args=(True,), width="stretch")
        c2.button(none_label, key=f"{key_prefix}_none", on_click=_set_all, args=(False,), width="stretch") 
        return [opt for opt in options if st.checkbox(opt, key=f"{key_prefix}_{opt}")]


def main() -> None:
    df_all, df_zeros = load_gold_views()

# Cabecera autoexplicativa
    st.title("🏠 Subsidios de Vivienda Asignados en Colombia (2003–2026)")                                                                                                                                 
    st.caption(
        "Proyecto BI End-to-End · Arquitectura Medallion (Polars → Parquet → DuckDB Star Schema → Streamlit) · "
        "Montos en COP nominales."
    )

    with st.expander("ℹ️ Metodología y decisiones de calidad de datos"):                                                                                                                                   
        st.markdown(
            """
            - **Grano y no-deduplicación:** El CSV de origen (`87,173` filas) omite ID de resolución y fecha exacta;
                no se borraron filas repetidas para no perder `67,467` hogares (`$1.43B` COP) sin evidencia de error.                                                                                        
            En Gold (`fact_subsidios`) se agregaron al grano único `(DIVIPOLA municipio, programa, estado, año)`.
            - **Estándar DIVIPOLA:** Códigos restaurados a 2 y 5 dígitos para distinguir **62 municipios homónimos**.
            - **Registros en cero:** `47` filas de *Casa Digna Vida Digna* (2026) con `hogares=0` y `valor=$0`
            se excluyen de KPIs pero siguen visibles al final en la sección de auditoría.
            - **Notas:** Montos en **COP nominales** (sin ajuste por inflación) y **2026 es año parcial** (corte nov 2026).
            """
        )

# Barra lateral de filtros
    st.sidebar.header("Filtros de Análisis")
    incluir_parcial = st.sidebar.checkbox("Incluir año parcial 2026 (corte nov 2026)", value=True)
    min_year = int(df_all["anio_asignacion"].min())
    max_year = int(df_all["anio_asignacion"].max()) if incluir_parcial else 2025

    anio_rango = st.sidebar.slider("Rango de años", min_value=min_year, max_value=max_year, value=(min_year, max_year))
    deptos = ["Todos (Nacional)"] + sorted(df_all["departamento"].unique().tolist())
    depto_sel = st.sidebar.selectbox("Departamento", deptos, index=0)                                                                                                                                      
                                                                                                                                                                                                            
    lineas_opts = df_all.groupby("linea_programa")["hogares"].sum().sort_values(ascending=False).index.tolist()                                                                                            
    lineas_sel = render_checklist_filter("Línea de Programa", lineas_opts, "linea", "Todas", "Ninguna")                                                                                                    
                                                                                                                                                                                                            
    estados_opts = df_all.groupby("macro_estado")["hogares"].sum().sort_values(ascending=False).index.tolist()                                                                                             
    estados_sel = render_checklist_filter("Macro-Estado", estados_opts, "estado", "Todos", "Ninguno")                                                                                                      
                                                                                                                                                                                                            
    mask = (                                                                                                                                                                                               
        df_all["anio_asignacion"].between(anio_rango[0], anio_rango[1])                                                                                                                                    
        & df_all["linea_programa"].isin(lineas_sel)                                                                                                                                                        
        & df_all["macro_estado"].isin(estados_sel)                                                                                                                                                         
    )                                                                                                                                                                                                      
    if not incluir_parcial:                                                                                                                                                                                
        mask &= ~df_all["es_anio_parcial"]                                                                                                                                                                 
    if depto_sel != "Todos (Nacional)":                                                                                                                                                                    
        mask &= df_all["departamento"] == depto_sel                                                                                                                                                        
                                                                                                                                                                                                            
    df = df_all.loc[mask].copy()                                                                                                                                                                           
    if df.empty:                                                                                                                                                                                           
        st.warning("No hay datos para la combinación de filtros actual.")                                                                                                                                  
        return                                                                                                                                                                                             
                                                                                                                                                                                                            
    # NIVEL 1 — 4 KPIs Globales                                                                                                                                                                            
    tot_hogares = int(df["hogares"].sum())                                                                                                                                                                 
    hogares_efectivos = int(df.loc[df["es_asignacion_efectiva"], "hogares"].sum())                                                                                                                         
    tasa_efectividad = (100.0 * hogares_efectivos / tot_hogares) if tot_hogares > 0 else 0.0                                                                                                               
    tot_valor = float(df["valor_asignado"].sum())                                                                                                                                                          
    prom_hogar = (tot_valor / tot_hogares) if tot_hogares > 0 else 0.0                                                                                                                                     
    mpios_cubiertos = int(df["codigo_divipola_municipio"].nunique())                                                                                                                                       
                                                                                                                                                                                                            
    k1, k2, k3, k4 = st.columns(4)                                                                                                                                                                         
    k1.metric("Hogares Subsidiados", f"{tot_hogares:,}", f"{mpios_cubiertos:,} municipios", delta_color="off")                                                                                             
    k2.metric("Tasa de Efectividad", f"{tasa_efectividad:.1f}%", f"{hogares_efectivos:,} efectivos", delta_color="off")                                                                                    
    k3.metric("Valor Asignado (COP Nominal)", format_cop_compact(tot_valor), f"${tot_valor / 1e9:,.0f} mil millones", delta_color="off")                                                                   
    k4.metric("Subsidio Promedio / Hogar", f"${prom_hogar:,.0f}", "COP nominales", delta_color="off")                                                                                                      
                                                                                                                                                                                                            
    st.divider()                                                                                                                                                                                           
                                                                                                                                                                                                            
    # NIVEL 2 — Evolución Temporal + Líneas de Programa
    col_left, col_right = st.columns((1.2, 1.0))
                                                                                                                                                                                                            
    with col_left:                                                                                                                                                                                         
        st.subheader("Evolución anual: hogares vs. subsidio promedio")                                                                                                                                     
        anual = (                                                                                                                                                                                          
            df.groupby(["anio_asignacion", "es_anio_parcial"], as_index=False)                                                                                                                             
            .agg(hogares=("hogares", "sum"), valor=("valor_asignado", "sum"))                                                                                                                              
            .sort_values("anio_asignacion")                                                                                                                                                                
        )                                                                                                                                                                                                  
        anual["prom_hogar_m"] = (anual["valor"] / anual["hogares"]) / 1e6                                                                                                                                  
        bar_colors = ["#90A4AE" if parcial else COLOR_PRIMARY for parcial in anual["es_anio_parcial"]]                                                                                                     
                                                                                                                                                                                                            
        fig_ts = make_subplots(specs=[[{"secondary_y": True}]])                                                                                                                                            
        fig_ts.add_trace(                                                                                                                                                                                  
            go.Bar(                                                                                                                                                                                        
                x=anual["anio_asignacion"],                                                                                                                                                                
                y=anual["hogares"],                                                                                                                                                                        
                name="Hogares",                                                                                                                                                                            
                marker_color=bar_colors,                                                                                                                                                                   
                hovertemplate="<b>%{x}</b><br>Hogares: %{y:,.0f}<extra></extra>",                                                                                                                          
            ),                                                                                                                                                                                             
            secondary_y=False,                                                                                                                                                                             
        )                                                                                                                                                                                                  
        fig_ts.add_trace(                                                                                                                                                                                  
            go.Scatter(                                                                                                                                                                                    
                x=anual["anio_asignacion"],                                                                                                                                                                
                y=anual["prom_hogar_m"],                                                                                                                                                                   
                name="Promedio / Hogar (M COP)",                                                                                                                                                           
                mode="lines+markers",                                                                                                                                                                      
                line=dict(color=COLOR_ACCENT, width=2.5),                                                                                                                                                  
                hovertemplate="<b>%{x}</b><br>Promedio: $%{y:,.1f}M COP<extra></extra>",                                                                                                                   
            ),                                                                                                                                                                                             
            secondary_y=True,                                                                                                                                                                              
        )                                                                                                                                                                                                  
        fig_ts.update_layout(                                                                                                                                                                              
            height=380,                                                                                                                                                                                    
            margin=dict(l=10, r=10, t=20, b=10),                                                                                                                                                           
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),                                                                                                                  
            hovermode="x unified",                                                                                                                                                                         
        )                                                                                                                                                                                                  
        fig_ts.update_yaxes(title_text="Hogares", secondary_y=False)                                                                                                                                       
        fig_ts.update_yaxes(title_text="Promedio / Hogar (M COP)", secondary_y=True, showgrid=False)                                                                                                       
        st.plotly_chart(fig_ts, width="stretch")                                                                                                                                                           
        st.caption("Barra gris = 2026 (año parcial). El salto 2013–2015 refleja Vivienda Gratuita; el volumen 2021–2022, Mi Casa Ya.")                                                                     
                                                                                                                                                                                                            
    with col_right:
        st.subheader("Hogares y efectividad por línea de programa")
        prog_df = (
            df.groupby("linea_programa", as_index=False)
            .agg(
                hogares=("hogares", "sum"),
                efectivos=("hogares", lambda s: s[df.loc[s.index, "es_asignacion_efectiva"]].sum()),
            )
            .sort_values("hogares", ascending=True)
        )
        prog_df["tasa_efectividad"] = 100.0 * prog_df["efectivos"] / prog_df["hogares"]
        prog_df["linea_corta"] = prog_df["linea_programa"].apply(lambda s: wrap_axis_label(s, width=20))
        prog_df["etiqueta"] = prog_df.apply(lambda r: f"{int(r['hogares']):,} ({r['tasa_efectividad']:.1f}%)", axis=1)
        x_max = float(prog_df["hogares"].max()) if not prog_df.empty else 1.0

        fig_prog = px.bar(
            prog_df,
            x="hogares",
            y="linea_corta",
            orientation="h",
            color="tasa_efectividad",
            color_continuous_scale=["#E76F51", "#E9C46A", "#2A9D8F"],
            range_color=[70, 100],
            text="etiqueta",
            custom_data=["linea_programa", "tasa_efectividad"],
            labels={"hogares": "Hogares", "linea_corta": "", "tasa_efectividad": "Efect. %"},
        )
        fig_prog.update_traces(
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{customdata[0]}</b><br>Hogares: %{x:,.0f}<br>Efectividad: %{customdata[1]:.1f}%<extra></extra>",
        )
        fig_prog.update_layout(
            height=380,
            margin=dict(l=10, r=20, t=20, b=10),
            xaxis=dict(range=[0, x_max * 1.45]),
            yaxis=dict(automargin=True),
            coloraxis_colorbar=dict(
                title=dict(text="Efect. %", side="top"),
                y=0.5,
                yanchor="middle",
                len=0.72,
                thickness=14,
                x=1.02,
                xanchor="left",
            ),
        )
        st.plotly_chart(fig_prog, width="stretch")
                                                                                                                                                                                                            
    st.divider()                                                                                                                                                                                           
                                                                                                                                                                                                            
    # NIVEL 3 — Macro-Estado + Top 15 Municipios + Tabla descargable                                                                                                                                       
    c_donut, c_geo = st.columns((1.0, 1.35))                                                                                                                                                               
                                                                                                                                                                                                            
    with c_donut:                                                                                                                                                                                          
        st.subheader("Distribución por Macro-Estado")                                                                                                                                                      
        est_df = df.groupby("macro_estado", as_index=False)["hogares"].sum().sort_values("hogares", ascending=False)                                                                                       
        fig_donut = px.pie(                                                                                                                                                                                
            est_df,                                                                                                                                                                                        
            names="macro_estado",                                                                                                                                                                          
            values="hogares",                                                                                                                                                                              
            hole=0.58,                                                                                                                                                                                     
            color="macro_estado",                                                                                                                                                                          
            color_discrete_map=MACRO_ESTADO_COLORS,                                                                                                                                                        
        )                                                                                                                                                                                                  
        fig_donut.update_traces(textposition="inside", textinfo="percent")                                                                                                                                 
        fig_donut.update_layout(                                                                                                                                                                           
            height=380,                                                                                                                                                                                    
            margin=dict(l=10, r=10, t=20, b=10),                                                                                                                                                           
            legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5),                                                                                                                 
            annotations=[dict(text=f"<b>{tot_hogares:,}</b><br>hogares", x=0.5, y=0.5, font_size=14, showarrow=False)],                                                                                    
        )                                                                                                                                                                                                  
        st.plotly_chart(fig_donut, width="stretch")                                                                                                                                                        
                                                                                                                                                                                                            
    with c_geo:                                                                                                                                                                                            
        st.subheader(f"Top 15 municipios — {depto_sel}")                                                                                                                                                   
        geo_df = (                                                                                                                                                                                         
            df.groupby(["codigo_divipola_municipio", "municipio_etiqueta"], as_index=False)                                                                                                                
            .agg(                                                                                                                                                                                          
                hogares=("hogares", "sum"),                                                                                                                                                                
                efectivos=("hogares", lambda s: s[df.loc[s.index, "es_asignacion_efectiva"]].sum()),                                                                                                       
                valor=("valor_asignado", "sum"),                                                                                                                                                           
            )                                                                                                                                                                                              
            .sort_values("hogares", ascending=False)                                                                                                                                                       
            .head(15)                                                                                                                                                                                      
            .sort_values("hogares", ascending=True)                                                                                                                                                        
        )                                                                                                                                                                                                  
        geo_df["tasa_efectividad"] = 100.0 * geo_df["efectivos"] / geo_df["hogares"]                                                                                                                       
                                                                                                                                                                                                            
        fig_geo = px.bar(                                                                                                                                                                                  
            geo_df,                                                                                                                                                                                        
            x="hogares",                                                                                                                                                                                   
            y="municipio_etiqueta",                                                                                                                                                                        
            orientation="h",                                                                                                                                                                               
            color="tasa_efectividad",                                                                                                                                                                      
            color_continuous_scale=["#E76F51", "#E9C46A", "#2A9D8F"],                                                                                                                                      
            range_color=[70, 100],                                                                                                                                                                         
            hover_data={"codigo_divipola_municipio": True, "tasa_efectividad": ":.1f", "valor": ":,.0f"},                                                                                                  
            labels={                                                                                                                                                                                       
                "hogares": "Hogares",                                                                                                                                                                      
                "municipio_etiqueta": "",                                                                                                                                                                  
                "tasa_efectividad": "Efect. %",                                                                                                                                                            
                "codigo_divipola_municipio": "DIVIPOLA",                                                                                                                                                   
            },                                                                                                                                                                                             
        )                                                                                                                                                                                                  
        fig_geo.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10))                                                                                                                             
        st.plotly_chart(fig_geo, width="stretch")                                                                                                                                                          
                                                                                                                                                                                                            
    st.subheader("Tabla de diagnóstico por programa")                                                                                                                                                      
    tabla_prog = (                                                                                                                                                                                         
        df.groupby(["linea_programa", "programa"], as_index=False)                                                                                                                                         
        .agg(                                                                                                                                                                                              
            hogares_totales=("hogares", "sum"),                                                                                                                                                            
            hogares_efectivos=("hogares", lambda s: s[df.loc[s.index, "es_asignacion_efectiva"]].sum()),                                                                                                   
            valor_cop=("valor_asignado", "sum"),                                                                                                                                                           
            municipios=("codigo_divipola_municipio", "nunique"),                                                                                                                                           
        )                                                                                                                                                                                                  
        .assign(                                                                                                                                                                                           
            hogares_no_efectivos=lambda d: d["hogares_totales"] - d["hogares_efectivos"],                                                                                                                  
            tasa_efectividad_pct=lambda d: (100.0 * d["hogares_efectivos"] / d["hogares_totales"]).round(2),                                                                                               
            promedio_hogar_cop=lambda d: (d["valor_cop"] / d["hogares_totales"]).round(0),                                                                                                                 
        )                                                                                                                                                                                                  
        .sort_values("hogares_totales", ascending=False)                                                                                                                                                   
    )                                                                                                                                                                                                      
                                                                                                                                                                                                            
    st.dataframe(                                                                                                                                                                                          
        tabla_prog,                                                                                                                                                                                        
        width="stretch",                                                                                                                                                                                   
        hide_index=True,                                                                                                                                                                                   
        column_config={
            "linea_programa": "Línea de Política",
            "programa": "Programa",
            "hogares_totales": st.column_config.NumberColumn("Hogares Totales", format="%d"),
            "hogares_efectivos": st.column_config.NumberColumn("Efectivos", format="%d"),
            "hogares_no_efectivos": st.column_config.NumberColumn("No Efectivos", format="%d"),
            "tasa_efectividad_pct": st.column_config.NumberColumn("Efectividad", format="%.2f%%"),
            "valor_cop": st.column_config.NumberColumn("Valor Asignado (COP)", format="$%,.0f"),
            "promedio_hogar_cop": st.column_config.NumberColumn("Promedio / Hogar", format="$%,.0f"),
            "municipios": st.column_config.NumberColumn("Municipios", format="%d"),
        },
    )

    st.download_button(
        label="⬇️ Descargar resumen filtrado (CSV)",                                                                                                                                                       
        data=tabla_prog.to_csv(index=False).encode("utf-8"),
        file_name="resumen_subsidios_vivienda_filtrado.csv",
        mime="text/csv",
    )

    with st.expander(f"🔎 Auditoría de calidad: ver los {len(df_zeros)} registros en cero excluidos de los KPIs"):                                                                                         
        st.dataframe(df_zeros, width="stretch", hide_index=True)


if __name__ == "__main__":
    main()