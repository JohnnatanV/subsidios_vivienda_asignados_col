# Subsidios de Vivienda Asignados en Colombia (2003–2026) — Proyecto BI End-to-End

[![Abrir Dashboard en Vivo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://subsidios-vivienda-colombia.streamlit.app/)]

Proyecto de **Business Intelligence y Analytics Engineering** sobre el histórico de subsidios familiares de vivienda asignados en Colombia (**87.173 registros · 1.008.105 hogares · $20,43 billones COP nominales · 1.069 municipios**).

Diseñado bajo un enfoque **simple, autocontenido y autoexplicativo**, priorizando la calidad de datos, el razonamiento de negocio y la elección proporcional de herramientas.

---

## 1. Arquitectura Medallion y Stack Tecnológico

```text
data/raw/Subsidios_De_Vivienda_Asignados_20261104.csv   [BRONZE: 8.44 MB intactos]
   │
   ├──▶ notebooks/01_eda_data_quality.ipynb             (Auditoría 100% texto antes de limpiar)
   └──▶ src/clean_data.py                               (Polars .pipe() + Data Quality Gates)
           │
           ▼
data/processed/subsidios_vivienda.parquet                  [SILVER: ~775 KB tipados y validados]
           │
           ▼  src/build_warehouse.py + sql/01_star_schema.sql + sql/02_kpi_views.sql
data/processed/subsidios_bi.duckdb                      [GOLD: Modelo Estrella + 5 Vistas KPI]
           │
           ▼
app.py (Streamlit + Plotly)                             [BI: Dashboard Interactivo]
```

### Justificación de herramientas

| Capa | Herramienta | Por qué es la opción adecuada aquí |
| :--- | :--- | :--- |
| **Entorno** | `uv` + Python 3.12 | Entorno aislado y reproducible (`uv.lock`), separando dependencias de ejecución y `--dev` (`jupyterlab`). |
| **Auditoría (EDA)** | JupyterLab + Polars | Permite inspeccionar todo como texto (`infer_schema_length=0`) y documentar evidencia antes de limpiar. |
| **ETL (Bronze → Silver)** | Polars + Parquet (`zstd`) | Transformaciones encadenadas (`.pipe()`), `assert` automáticos y compresión **11×** preservando tipos estrictos. |
| **Warehouse (Silver → Gold)** | **DuckDB + SQL estándar** | Para un dataset de ~8.4 MB, DuckDB ejecuta el mismo Modelo Estrella SQL (`PRIMARY KEY`, `FOREIGN KEY`, `DECIMAL(18,2)`, vistas KPI) que un servidor OLAP tradicional, sin requerir Docker ni PostgreSQL. |
| **BI Interactivo** | Streamlit + Plotly | Lee las vistas SQL Gold con filtros cruzados, reconstrucción automática en frío y exportación a CSV. |

---

## 2. Calidad de Datos y Decisiones de Ingeniería

Cada regla surge de la auditoría en [`notebooks/01_eda_data_quality.ipynb`](notebooks/01_eda_data_quality.ipynb):

1. **Grano de origen y decisión conservadora sobre filas repetidas (`30.393` filas):**
   - El CSV omite el ID de resolución y la fecha exacta; dentro de una misma combinación `(Municipio, Programa, Año, Estado)` existen múltiples lotes con distintos conteos de hogares (p. ej., 100 filas en *Jamundí 2017 – Mi Casa Ya – Asignados*, muchas con múltiplos exactos de 20 SMMLV de 2017).
   - Al no poder probar que las filas idénticas sean errores de carga, borrarlas a ciegas habría eliminado **67.467 hogares y $1,43 billones COP**.
   - **Solución:** Preservar las `87.173` filas en Silver y agregar explícitamente en Gold (`fact_subsidios`) al grano único `(codigo_divipola_municipio, programa_id, estado_id, anio_asignacion, es_registro_cero)` con reconciliación exacta al centavo (`23.135` hechos únicos).
2. **Estándar DIVIPOLA y 62 municipios homónimos:**
   - Se restauraron ceros iniciales (`zfill(2)` y `zfill(5)` como texto) en `16.988` filas y se usa `codigo_divipola_municipio` como llave primaria de `dim_municipio` + `municipio_etiqueta` (`MUNICIPIO (DEPARTAMENTO)`) para evitar cruces entre municipios homónimos (*Armenia*, *Rionegro*, *Candelaria*, etc.).
3. **Registros en cero con trazabilidad total:**
   - `47` filas de *Casa Digna Vida Digna* (2026) con `hogares = 0` y `valor = $0.00` se conservan en Silver marcadas con `es_registro_cero = TRUE`, se excluyen de los KPIs en Gold (evitando divisiones por cero) y se muestran en `vw_auditoria_registros_cero`.
4. **Taxonomías de negocio y notas metodológicas:**
   - Los `26` programas se agrupan en `6` líneas de política (`linea_programa`) y los `31` estados (limpiados de espacios dobles) en `5` macro-estados (`macro_estado` + `es_asignacion_efectiva`).
   - Los montos están en **COP nominales** (sin ajuste por inflación) y **2026 es año parcial** (corte nov 2026), filtrable en el dashboard.

---

## 3. Modelo Estrella (Capa Gold — SQL)

```mermaid
erDiagram
    dim_municipio ||--o{ fact_subsidios : "codigo_divipola_municipio"
    dim_programa  ||--o{ fact_subsidios : "programa_id"
    dim_estado    ||--o{ fact_subsidios : "estado_id"
    dim_anio      ||--o{ fact_subsidios : "anio_asignacion"

    dim_municipio {
        VARCHAR codigo_divipola_municipio PK
        VARCHAR municipio
        VARCHAR codigo_divipola_departamento
        VARCHAR departamento
        VARCHAR municipio_etiqueta
    }
    dim_programa {
        INTEGER programa_id PK
        VARCHAR programa
        VARCHAR linea_programa
    }
    dim_estado {
        INTEGER estado_id PK
        VARCHAR estado_postulacion
        VARCHAR macro_estado
        BOOLEAN es_asignacion_efectiva
    }
    dim_anio {
        SMALLINT anio_asignacion PK
        VARCHAR decada
        VARCHAR etapa_politica
        BOOLEAN es_anio_parcial
    }
    fact_subsidios {
        VARCHAR codigo_divipola_municipio PK, FK
        INTEGER programa_id PK, FK
        INTEGER estado_id PK, FK
        SMALLINT anio_asignacion PK, FK
        BOOLEAN es_registro_cero PK
        INTEGER num_registros_origen
        BIGINT hogares
        DECIMAL valor_asignado
    }
```

---

## 4. Hallazgos Clave (desde las Vistas SQL Gold)

| KPI Global (2003–2026) | Valor |
| :--- | ---: |
| **Hogares totales subsidiados** | **1.008.105** |
| **Hogares efectivos (consolidados)** | **920.158 (91,28%)** |
| **Valor total asignado (COP nominales)** | **$20,43 billones** |
| **Subsidio promedio por hogar (nominal)** | **$20.267.721** |
| **Cobertura geográfica** | **33 departamentos · 1.069 municipios** |

1. **Concentración territorial (Regla 2 / 50):** Apenas **21 municipios** (>10k hogares, el 2% del total) concentran el **50,81%** de los hogares subsidiados (`512.250`), mientras que `400` municipios pequeños (<100 hogares) suman solo el `1,47%`. Municipios conurbados como *Soledad*, *Candelaria* y *Jamundí* compiten en volumen con grandes capitales.
2. **Dos líneas concentran el 78% del presupuesto:** *Mi Casa Ya* lidera en hogares (`37,1%`) y recursos (`$9,22B` COP = `45,1%`, con `96,7%` de efectividad), seguida por *Vivienda Gratuita y VIPA* (`18,9%` de hogares y `$6,75B` COP = `33,0%`, reflejando el subsidio del 100% en 2013–2015).
3. **Brecha de efectividad focalizada (`87.947` hogares / `$0,95B` COP no efectivos):** La pérdida se concentra en vencimientos (`40.148`), revocatorias/restituciones (`28.642`) y renuncias (`19.143`), con contrastes fuertes como *Habilitación de Títulos* (`52,8%`) vs. *Mi Casa Ya* (`96,7%`), o *Barranquilla* (`75,6%`) vs. *Soledad* (`95,3%`).
4. **Ciclo reciente:** Máximos históricos en **2021 (`87.873`)** y **2022 (`86.397`)**, seguidos de contracción en **2023–2025**.

### Recomendaciones Accionables
- **Focalizar control de vencimientos:** priorizar seguimiento en programas y municipios con efectividad `< 85%`, donde el vencimiento de vigencia explica la mayor pérdida de subsidios.
- **Diferenciar estrategia metropolitana vs. municipios pequeños:** evaluar asistencia técnica o cupos diferenciados para los `400` municipios con `< 100` hogares históricos.

---

## 5. Cómo reproducir localmente

```bash
# 1. Instalar dependencias
uv sync

# 2. ETL Bronze -> Silver (genera Parquet validado)
uv run python src/clean_data.py

# 3. Construir y reconciliar Modelo Estrella + Vistas KPI (DuckDB)
uv run python src/build_warehouse.py

# 4. Abrir el dashboard interactivo (http://localhost:8501)
uv run streamlit run app.py
```
