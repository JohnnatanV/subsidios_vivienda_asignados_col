"""Construye y reconcilia la capa Gold (Modelo Estrella + Vistas KPI) en DuckDB."""                                                                                                                        
                                                                                                                                                                                                            
from pathlib import Path                                                                                                                                                                                   
import duckdb                                                                                                                                                                                              
                                                                                                                                                                                                            
from clean_data import SILVER_PATH, run_etl                                                                                                                                                                
                                                                                                                                                                                                            
PROJECT_ROOT = Path(__file__).resolve().parent.parent                                                                                                                                                      
SQL_DIR = PROJECT_ROOT / "sql"                                                                                                                                                                             
WAREHOUSE_PATH = PROJECT_ROOT / "data" / "processed" / "subsidios_bi.duckdb"                                                                                                                               
                                                                                                                                                                                                            
                                                                                                                                                                                                            
def build_warehouse(                                                                                                                                                                                       
    silver_path: Path = SILVER_PATH,                                                                                                                                                                       
    warehouse_path: Path = WAREHOUSE_PATH,                                                                                                                                                                 
) -> Path:                                                                                                                                                                                                 
    # Si aún no existe el Parquet Silver, lo genera automáticamente                                                                                                                                        
    if not silver_path.exists():                                                                                                                                                                           
        run_etl(silver_path=silver_path)                                                                                                                                                                   
                                                                                                                                                                                                            
    star_sql = (SQL_DIR / "01_star_schema.sql").read_text(encoding="utf-8")                                                                                                                                
    views_sql = (SQL_DIR / "02_kpi_views.sql").read_text(encoding="utf-8")                                                                                                                                 
                                                                                                                                                                                                            
    # Crea (si no existe) o abre la base de datos embebida DuckDB                                                                                                                                          
    con = duckdb.connect(str(warehouse_path))                                                                                                                                                              
    try:                                                                                                                                                                                                   
        parquet_uri = silver_path.resolve().as_posix().replace("'", "''")                                                                                                                                  
        con.execute(                                                                                                                                                                                       
            f"CREATE OR REPLACE VIEW stg_subsidios AS SELECT * FROM read_parquet('{parquet_uri}');"                                                                                                        
        )                                                                                                                                                                                                  
                                                                                                                                                                                                            
        # Ejecutar Modelo Estrella y Vistas KPI                                                                                                                                                            
        con.execute(star_sql)                                                                                                                                                                              
        con.execute(views_sql)                                                                                                                                                                             
                                                                                                                                                                                                            
        # Gates de reconciliación Silver <-> Gold (compatible con DuckDB 1.x y 2.x)                                                                                                                        
        stg_rows, stg_hogares, stg_valor = con.sql(                                                                                                                                                        
            "SELECT COUNT(*), SUM(hogares), SUM(CAST(valor_asignado AS DECIMAL(18, 2))) FROM stg_subsidios"                                                                                                
        ).fetchall()[0]                                                                                                                                                                                    
        fact_rows, fact_origin, fact_hogares, fact_valor = con.sql(                                                                                                                                        
            "SELECT COUNT(*), SUM(num_registros_origen), SUM(hogares), SUM(valor_asignado) FROM fact_subsidios"                                                                                            
        ).fetchall()[0]                                                                                                                                                                                    
        zero_rows = con.sql(                                                                                                                                                                               
            "SELECT SUM(num_registros_origen) FROM vw_auditoria_registros_cero"                                                                                                                            
        ).fetchall()[0][0]                                                                                                                                                                                 
                                                                                                                                                                                                            
        assert fact_origin == stg_rows, f"Descuadre filas: {fact_origin} vs {stg_rows}"                                                                                                                    
        assert fact_hogares == stg_hogares, f"Descuadre hogares: {fact_hogares} vs {stg_hogares}"                                                                                                          
        assert fact_valor == stg_valor, f"Descuadre valor COP: {fact_valor} vs {stg_valor}"                                                                                                                
                                                                                                                                                                                                            
        dims = con.sql(                                                                                                                                                                                    
            """                                                                                                                                                                                            
            SELECT 'dim_municipio' AS tabla, COUNT(*) AS filas FROM dim_municipio                                                                                                                          
            UNION ALL SELECT 'dim_programa', COUNT(*) FROM dim_programa                                                                                                                                    
            UNION ALL SELECT 'dim_estado', COUNT(*) FROM dim_estado                                                                                                                                        
            UNION ALL SELECT 'dim_anio', COUNT(*) FROM dim_anio                                                                                                                                            
            UNION ALL SELECT 'fact_subsidios', COUNT(*) FROM fact_subsidios                                                                                                                                
            """                                                                                                                                                                                            
        ).df()                                                                                                                                                                                             
                                                                                                                                                                                                            
        kpi = con.sql(
            """
            SELECT
                SUM(hogares) AS hogares_totales,
                SUM(CASE WHEN es_asignacion_efectiva THEN hogares ELSE 0 END) AS hogares_efectivos,
                ROUND(100.0 * SUM(CASE WHEN es_asignacion_efectiva THEN hogares ELSE 0 END) / SUM(hogares), 2) AS tasa_efect_pct,
                SUM(valor_asignado) / 1e12 AS valor_billones,
                ROUND(SUM(valor_asignado) / SUM(hogares), 0) AS prom_hogar
            FROM vw_subsidios_analitico
            """
        ).fetchall()[0]

        print("=== Warehouse Gold (DuckDB) construido y reconciliado ===")
        print(f"Base DuckDB:       {warehouse_path.relative_to(PROJECT_ROOT)}")
        print(f"Reconciliación:    OK ({stg_rows:,} registros origen -> {fact_rows:,} hechos únicos)")
        print(f"Registros en cero: {zero_rows} (en vw_auditoria_registros_cero)")
        print("\nTablas del Modelo Estrella:")
        print(dims.to_string(index=False))
        print("\nKPIs Globales (desde vw_subsidios_analitico):")
        print(f"  - Hogares totales:       {kpi[0]:,}")
        print(f"  - Hogares efectivos:     {kpi[1]:,} ({kpi[2]:.2f}%)")
        print(f"  - Valor asignado (COP):  ${kpi[3]:.2f} billones")
        print(f"  - Promedio por hogar:    ${kpi[4]:,.0f} COP")
    finally:
        con.close()

    return warehouse_path


if __name__ == "__main__":
    build_warehouse()