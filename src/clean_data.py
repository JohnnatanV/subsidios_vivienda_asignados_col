"""ETL reproducible (Bronze --> Silver) para Subsidios de Vivienda en Colombia"""

from pathlib import Path
import polars as pl

PROJECT_ROOT = Path(__file__).parent.parent
RAW_PATH = PROJECT_ROOT / "data" / "raw" / "Subsidios_De_Vivienda_Asignados_20261104.csv"
SILVER_PATH = PROJECT_ROOT / "data" / "processed" / "subsidios_vivienda.parquet"
PARTIAL_YEAR = 2026

COLUMN_RENAME_MAP = {
    "Departamento": "departamento",
    "Código Divipola Departamento": "codigo_divipola_departamento",
    "Municipio": "municipio",
    "Código Divipola Municipio": "codigo_divipola_municipio",
    "Programa": "programa",
    "Año de Asignación": "anio_asignacion",
    "Estado de Postulación": "estado_postulacion",
    "Hogares": "hogares",
    "Valor Asignado": "valor_asignado",
}

# Agrupación de los 26 programas en 6 lineas de politica
LINEA_PROGRAMA_MAP = {
    "MI CASA YA": "Mi Casa Ya",
    "Programa Vivienda Gratuita Fase I": "Vivienda Gratuita y VIPA",
    "Programa Vivienda Gratuita Fase II": "Vivienda Gratuita y VIPA",
    "VIPA": "Vivienda Gratuita y VIPA",
    "Subsidios en Especie y complementarios": "Vivienda Gratuita y VIPA",
    "Bolsa Desplazados": "Población Vulnerable y Emergencias",
    "Bolsa Desastres Naturales": "Población Vulnerable y Emergencias",
    "Bolsa Atentados terroristas": "Población Vulnerable y Emergencias",
    "Fenómeno de la Niña": "Población Vulnerable y Emergencias",
    "Bolsa Recicladores": "Población Vulnerable y Emergencias",
    "TUTELAS": "Población Vulnerable y Emergencias",
    "Casa Digna Vida Digna": "Mejoramiento y Titulación",
    "Bolsa Única Mejoramiento": "Mejoramiento y Titulación",
    "Bolsa Saludable": "Mejoramiento y Titulación",
    "Habilitación de Titulos": "Mejoramiento y Titulación",
    "Semillero de Propietarios Arriendo": "Arriendo y Ahorro",
    "Semillero de Propietarios Ahorro": "Arriendo y Ahorro",
    "Ahorro Programado Contractual": "Arriendo y Ahorro",
    "Bolsa Esfuerzo Territorial": "Bolsas Territoriales y Otros",
    "Concurso de Esfuerzo Territorial Nacional": "Bolsas Territoriales y Otros",
    "Bolsa Ordinaria": "Bolsas Territoriales y Otros",
    "Bolsa unica Nacional": "Bolsas Territoriales y Otros",
    "Bolsa Concejales": "Bolsas Territoriales y Otros",
    "Macroproyecto": "Bolsas Territoriales y Otros",
    "ESTRATEGIA ADQUISICIÓN": "Bolsas Territoriales y Otros",
    "Sin clasificación": "Bolsas Territoriales y Otros",
}

# Agrupación de los 31 estados en 5 macro-estados de ciclo de vida
MACRO_ESTADO_MAP = {
    "Asignados": "Asignado / Efectivo",
    "Asignado con aplicación en Vivienda Gratuita": "Asignado / Efectivo",
    "Asignado posteriormente beneficiario de Vivienda Gratuita": "Asignado / Efectivo",
    "Asignado con Aplicación en Mi Casa Ya": "Asignado / Efectivo",
    "Realizó cambio de proyecto, hogar asignado": "Asignado / Efectivo",
    "Asignado (en demanda de nulidad y restablecimiento - Habilitados Mi Casa Ya)": "Asignado / Efectivo",
    "Apto con subsidio vencido": "Vencido / Pérdida de Vigencia",
    "Perdida de ejecutoriedad de asignación de SFV": "Vencido / Pérdida de Vigencia",
    "Restitución SFV por Vencimiento Vigencia": "Vencido / Pérdida de Vigencia",
    "Vencido en proceso de restitución de recursos a la DTN": "Vencido / Pérdida de Vigencia",
    "Renuncias al subsidio": "Renuncia",
    "Renuncia con restitucion de subsidio": "Renuncia",
    "Renuncia al Subsidio - Pendiente de Restitución": "Renuncia",
    "Renuncia a la postulación": "Renuncia",
    "Renuncia a la postulación - Anteriormente vencido": "Renuncia",
    "Renuncia en trámite sin restitución": "Renuncia",
    "Restitución SFV por Indemnización": "Revocado / Restituido / Sancionado",
    "Subsidio Revocado": "Revocado / Restituido / Sancionado",
    "Restitucion de subsidios no aplicados": "Revocado / Restituido / Sancionado",
    "Subsidio revocado mediante procedimiento Administrativo Sancionatorio": "Revocado / Restituido / Sancionado",
    "Restitución SFV Cobro Directo Fiduciaria": "Revocado / Restituido / Sancionado",
    "Subsidio Revocado con Restitución a la DTN": "Revocado / Restituido / Sancionado",
    "Subsidio Restituido": "Revocado / Restituido / Sancionado",
    "Asignado sancionado": "Revocado / Restituido / Sancionado",
    "Rechazado mediante Procedimiento Administrativo Sancionatorio": "Revocado / Restituido / Sancionado",
    "Pendiente de Sanción por Falsedad": "Revocado / Restituido / Sancionado",
    "Pendiente de Revocar": "Revocado / Restituido / Sancionado",
    "Estado anulado": "Anulado / Depuración",
    "Diagnóstico Inviable/Diagnóstico no Efectivo": "Anulado / Depuración",
    "En sistema no en resolucion depuración con resolución": "Anulado / Depuración",
    "postulación anulada por error de digitación de la caja": "Anulado / Depuración",
}

def rename_and_clean_text(df: pl.DataFrame) -> pl.DataFrame:
    """Pasa columnas a snake_case y limpia espacios sobrantes/dobles"""
    return df.rename(COLUMN_RENAME_MAP).with_columns(
        pl.all().str.strip_chars().str.replace_all(r"\s+", " ")
    )
    

def normalize_divipola(df: pl.DataFrame) -> pl.DataFrame:
    """Restaura ceros iniciales según estandar DANE (2 digitos depto, 5 mpio)"""
    return df.with_columns(
        pl.col("codigo_divipola_departamento").cast(pl.Utf8).str.zfill(2),
        pl.col("codigo_divipola_municipio").cast(pl.Utf8).str.zfill(5),
    )
    

def parse_numerics(df: pl.DataFrame) -> pl.DataFrame:
    """Elimina comas y '$' del formato y castea a tipos numéricos"""
    return df.with_columns(
        pl.col("anio_asignacion").str.replace_all(",","").cast(pl.Int16),
        pl.col("hogares").str.replace_all(",","").cast(pl.Int64),
        pl.col("valor_asignado").str.replace_all(r"[\$,\s]","").cast(pl.Float64)
    )
    

def add_business_classifications(df: pl.DataFrame) -> pl.DataFrame:                                                                                                                                        
    """Agrega taxonomías ejecutivas y banderas de auditoría sin borrar columnas originales."""                                                                                                             
    return df.with_columns(                                                                                                                                                                                
        linea_programa=pl.col("programa").replace_strict(LINEA_PROGRAMA_MAP, default=None),                                                                                                                
        macro_estado=pl.col("estado_postulacion").replace_strict(MACRO_ESTADO_MAP, default=None),                                                                                                          
    ).with_columns(                                                                                                                                                                                        
        es_asignacion_efectiva=(pl.col("macro_estado") == "Asignado / Efectivo"),                                                                                                                          
        es_registro_cero=(pl.col("hogares") == 0) & (pl.col("valor_asignado") == 0.0),                                                                                                                     
        es_anio_parcial=(pl.col("anio_asignacion") == PARTIAL_YEAR),                                                                                                                                       
    )                                                                                                                                                                                                      
                                                                                                                                                                                                            
                                                                                                                                                                                                            
def validate_silver(df: pl.DataFrame, expected_rows: int) -> pl.DataFrame:                                                                                                                                 
    """Data Quality Gates: detiene el pipeline si alguna regla de calidad falla."""                                                                                                                        
    # 1. No perdimos filas en silencio (recuerda: no deduplicamos en Silver)                                                                                                                               
    assert df.height == expected_rows, f"Esperadas {expected_rows} filas, obtenidas {df.height}"                                                                                                           
                                                                                                                                                                                                            
    # 2. Cero nulos en cualquier columna (también verifica que los mapas cubran 100%)                                                                                                                      
    nulls = {c: df[c].null_count() for c in df.columns if df[c].null_count() > 0}                                                                                                                          
    assert not nulls, f"Valores nulos inesperados: {nulls}"                                                                                                                                                
                                                                                                                                                                                                            
    # 3. Coherencia DIVIPOLA (longitudes exactas y los 2 primeros dígitos coinciden con el depto)                                                                                                          
    assert (df["codigo_divipola_departamento"].str.len_chars() == 2).all()                                                                                                                                 
    assert (df["codigo_divipola_municipio"].str.len_chars() == 5).all()                                                                                                                                    
    assert (df["codigo_divipola_municipio"].str.slice(0, 2) == df["codigo_divipola_departamento"]).all()                                                                                                   
                                                                                                                                                                                                            
    # 4. Rangos numéricos válidos y coherencia de ceros                                                                                                                                                    
    assert (df["hogares"] >= 0).all()                                                                                                                                                                      
    assert (df["valor_asignado"] >= 0).all()                                                                                                                                                               
    assert df["anio_asignacion"].min() >= 2003 and df["anio_asignacion"].max() <= 2026                                                                                                                     
                                                                                                                                                                                                            
    # Ninguna fila debería tener hogares=0 con valor>0 ni viceversa                                                                                                                                        
    inconsistentes = df.filter((pl.col("hogares") == 0) != (pl.col("valor_asignado") == 0)).height                                                                                                         
    assert inconsistentes == 0, f"Hay {inconsistentes} filas con solo hogares o solo valor en 0"                                                                                                           

    return df


def run_etl(raw_path: Path = RAW_PATH, silver_path: Path = SILVER_PATH) -> pl.DataFrame:
    df_raw = pl.read_csv(raw_path, infer_schema_length=0)

    df_silver = (
        df_raw.pipe(rename_and_clean_text)
        .pipe(normalize_divipola)
        .pipe(parse_numerics)
        .pipe(add_business_classifications)
        .pipe(validate_silver, expected_rows=df_raw.height)
    )

    silver_path.parent.mkdir(parents=True, exist_ok=True)
    df_silver.write_parquet(silver_path, compression="zstd")

    print("=== ETL Bronze -> Silver completado ===")
    print(f"Filas procesadas: {df_silver.height:,} (registros en cero marcados: {df_silver['es_registro_cero'].sum()})")
    print(f"Total hogares:    {df_silver['hogares'].sum():,}")
    print(f"Total valor COP:  ${df_silver['valor_asignado'].sum():,.0f}")
    print(f"Archivo Silver:   {silver_path.name} ({silver_path.stat().st_size / 1024:.1f} KB)")
    return df_silver


if __name__ == "__main__":
    run_etl()