-- 1. Limpieza idempotente (respetando dependencias de llaves foráneas)
DROP VIEW IF EXISTS vw_auditorioa_registros_cero;
DROP VIEW IF EXISTS vw_resumen_territorial;
DROP VIEW IF EXISTS vw_resumen_programas_efectividad;
DROP VIEW IF EXISTS vw_evolucion_anual;
DROP VIEW IF EXISTS vw_subsidios_analiticos;

DROP TABLE IF EXISTS fact_subsidios;
DROP TABLE IF EXISTS dim_municipio;
DROP TABLE IF EXISTS dim_programa;
DROP TABLE IF EXISTS dim_estado;
DROP TABLE IF EXISTS dim_anio;

-- Dimension Geográfica: dim_municipio
-- PK = codigo_divipola_muinicipio (5 digitos DANE, evita colisión de homonimos)

CREATE TABLE dim_municipio (
    codigo_divipola_municipio VARCHAR PRIMARY KEY,
    municipio VARCHAR NOT NULL,
    codigo_divipola_departamento VARCHAR,
    departamento VARCHAR NOT NULL,
    municipio_etiqueta VARCHAR NOT NULL
);

INSERT INTO dim_municipio
SELECT DISTINCT
    codigo_divipola_municipio,
    municipio,
    codigo_divipola_departamento,
    departamento,
    municipio || ' - ' || departamento AS municipio_etiqueta
FROM stg_subsidios
ORDER BY codigo_divipola_municipio;

-- Dimension programa: dim_programa (26 programas -> 6 lineas de politica)

CREATE TABLE dim_programa(
	programa_id INTEGER PRIMARY KEY,
	programa VARCHAR NOT NULL UNIQUE,
	linea_programa VARCHAR NOT NULL 
);

INSERT INTO dim_programa 
WITH programas_unicos AS (
	SELECT DISTINCT programa, linea_programa
	FROM stg_subsidios
)
SELECT 
	ROW_NUMBER() OVER (ORDER BY programa)::INTEGER AS programa_id,
	programa,
	linea_programa
FROM programas_unicos;
                                                                                                               
-- Dimensión Estado: dim_estado (31 estados -> 5 macro-estados + efectividad)                    
 
CREATE TABLE dim_estado (                                                                        
    estado_id              INTEGER PRIMARY KEY,                                                  
    estado_postulacion     VARCHAR NOT NULL UNIQUE,                                              
    macro_estado           VARCHAR NOT NULL,                                                     
    es_asignacion_efectiva BOOLEAN NOT NULL                                                      
);                                                                                               
                                                                                                 
INSERT INTO dim_estado                                                                           
WITH estados_unicos AS (                                                                         
    SELECT DISTINCT estado_postulacion, macro_estado, es_asignacion_efectiva                     
    FROM stg_subsidios                                                                           
)                                                                                                
SELECT                                                                                           
    ROW_NUMBER() OVER (ORDER BY estado_postulacion)::INTEGER AS estado_id,                       
    estado_postulacion,                                                                          
    macro_estado,                                                                                
    es_asignacion_efectiva                                                                       
FROM estados_unicos;

-- Dimensión Temporal: dim_anio (grano anual 2003–2026 + etapas históricas)                      

CREATE TABLE dim_anio (                                                                          
    anio_asignacion SMALLINT PRIMARY KEY,                                                        
    decada          VARCHAR NOT NULL,                                                            
    etapa_politica  VARCHAR NOT NULL,                                                            
    es_anio_parcial BOOLEAN NOT NULL                                                             
);                                                                                               
                                                                                                 
INSERT INTO dim_anio                                                                             
WITH anios_unicos AS (                                                                           
    SELECT DISTINCT anio_asignacion, es_anio_parcial                                             
    FROM stg_subsidios                                                                           
)                                                                                                
SELECT                                                                                           
    anio_asignacion,                                                                             
    CAST((anio_asignacion / 10) * 10 AS VARCHAR) || 's' AS decada,                               
    CASE                                                                                         
        WHEN anio_asignacion <= 2012 THEN '2003-2012: Bolsas Tradicionales'                      
        WHEN anio_asignacion <= 2015 THEN '2013-2015: Vivienda Gratuita'                         
        WHEN anio_asignacion <= 2022 THEN '2016-2022: Expansión Mi Casa Ya'                      
        ELSE '2023-2026: Transición y Ajuste'                                                    
    END AS etapa_politica,                                                                       
    es_anio_parcial                                                                              
FROM anios_unicos                                                                                
ORDER BY anio_asignacion;

-- Tabla de Hechos: fact_subsidios -- Consolida el grano único sin pérdida de hogares ni recursos.                                  

CREATE TABLE fact_subsidios (                                                                    
    codigo_divipola_municipio VARCHAR NOT NULL REFERENCES                                        
    dim_municipio(codigo_divipola_municipio),                                                    
    programa_id               INTEGER NOT NULL REFERENCES dim_programa(programa_id),             
    estado_id                 INTEGER NOT NULL REFERENCES dim_estado(estado_id),                 
    anio_asignacion           SMALLINT NOT NULL REFERENCES dim_anio(anio_asignacion),            
    es_registro_cero          BOOLEAN NOT NULL,                                                  
    num_registros_origen      INTEGER NOT NULL,                                                  
    hogares                   BIGINT NOT NULL,                                                   
    valor_asignado            DECIMAL(18, 2) NOT NULL,                                           
    PRIMARY KEY (                                                                                
        codigo_divipola_municipio,                                                               
        programa_id,                                                                             
        estado_id,                                                                               
        anio_asignacion,                                                                         
        es_registro_cero                                                                         
    )                                                                                            
);                                                                                               
                                                                                                 
INSERT INTO fact_subsidios                                                                       
SELECT                                                                                           
    s.codigo_divipola_municipio,                                                                 
    dp.programa_id,                                                                              
    de.estado_id,                                                                                
    s.anio_asignacion,                                                                           
    s.es_registro_cero,                                                                          
    COUNT(*)::INTEGER                             AS num_registros_origen,                       
    SUM(s.hogares)::BIGINT                        AS hogares,                                    
    SUM(CAST(s.valor_asignado AS DECIMAL(18, 2))) AS valor_asignado                              
FROM stg_subsidios AS s                                                                          
INNER JOIN dim_programa AS dp ON s.programa = dp.programa                                        
INNER JOIN dim_estado   AS de ON s.estado_postulacion = de.estado_postulacion                    
GROUP BY                                                                                         
    s.codigo_divipola_municipio,                                                                 
    dp.programa_id,                                                                              
    de.estado_id,                                                                                
    s.anio_asignacion,                                                                           
    s.es_registro_cero;
