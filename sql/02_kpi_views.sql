-- Fase 4.2: Vistas Analíticas y de KPIs (Capa Gold para BI)                                     
-- Todas las vistas de KPI excluyen `es_registro_cero = TRUE`; dichos registros                  
-- quedan trazables en `vw_auditoria_registros_cero`.                                            


-- 1. Vista Estrella Desnormalizada (base para el dashboard y las demás vistas)                  
CREATE OR REPLACE VIEW vw_subsidios_analitico AS                                                 
SELECT
	f.anio_asignacion,
	da.decada,
	da.etapa_politica,
	da.es_anio_parcial,
	dm.codigo_divipola_departamento,
	dm.departamento,
	dm.codigo_divipola_municipio,
	dm.municipio,
	dm.municipio_etiqueta,
	dp.programa_id,
	dp.programa,
	dp.linea_programa,
	de.estado_id,
	de.estado_postulacion,
	de.macro_estado,
	de.es_asignacion_efectiva,
	f.num_registros_origen,
	f.hogares,
	f.valor_asignado,
	ROUND(f.valor_asignado / NULLIF(f.hogares, 0), 2) AS valor_promedio_hogar
FROM
	fact_subsidios AS f
INNER JOIN dim_municipio AS dm ON
	f.codigo_divipola_municipio = dm.codigo_divipola_municipio
INNER JOIN dim_programa AS dp ON
	f.programa_id = dp.programa_id
INNER JOIN dim_estado AS de ON
	f.estado_id = de.estado_id
INNER JOIN dim_anio AS da ON
	f.anio_asignacion = da.anio_asignacion
WHERE
	NOT f.es_registro_cero;
-- 2. Evolución Temporal Anual                                                                   
CREATE OR REPLACE VIEW vw_evolucion_anual AS                                                     
SELECT
	anio_asignacion,
	decada,
	etapa_politica,
	es_anio_parcial,
	COUNT(DISTINCT codigo_divipola_municipio) AS                
    municipios_activos,
	SUM(hogares) AS                
    hogares_totales,
	SUM(CASE WHEN es_asignacion_efectiva THEN hogares ELSE 0 END) AS                
    hogares_efectivos,
	SUM(CASE WHEN NOT es_asignacion_efectiva THEN hogares ELSE 0 END) AS                
    hogares_no_efectivos,
	ROUND(                                                                                       
        100.0 * SUM(CASE WHEN es_asignacion_efectiva THEN hogares ELSE 0 END)                    
        / NULLIF(SUM(hogares), 0),                                                               
        2                                                                                        
    ) AS                
    tasa_efectividad_pct,
	SUM(valor_asignado) AS                
    valor_total_cop,
	ROUND(SUM(valor_asignado) / NULLIF(SUM(hogares), 0), 0) AS                
    valor_promedio_hogar_cop
FROM
	vw_subsidios_analitico
GROUP BY
	anio_asignacion,
	decada,
	etapa_politica,
	es_anio_parcial
ORDER BY
	anio_asignacion;
-- 3. Desempeño y Efectividad por Programa                                                       
CREATE OR REPLACE VIEW vw_resumen_programas_efectividad AS                                       
SELECT
	linea_programa,
	programa,
	MIN(anio_asignacion) AS
    primer_anio,
	MAX(anio_asignacion) AS
    ultimo_anio,
	COUNT(DISTINCT codigo_divipola_municipio) AS
    municipios_cubiertos,
	SUM(hogares) AS
    hogares_totales,
	SUM(CASE WHEN es_asignacion_efectiva THEN hogares ELSE 0 END) AS
    hogares_efectivos,
	SUM(CASE WHEN macro_estado = 'Vencido / Pérdida de Vigencia' THEN hogares ELSE 0 END) AS
    hogares_vencidos,
	SUM(CASE WHEN macro_estado = 'Renuncia' THEN hogares ELSE 0 END) AS
    hogares_renuncia,
	SUM(CASE WHEN macro_estado = 'Revocado / Restituido / Sancionado' THEN hogares ELSE 0 END) AS
    hogares_revocados,
	ROUND(                                                                                       
        100.0 * SUM(CASE WHEN es_asignacion_efectiva THEN hogares ELSE 0 END)                    
        / NULLIF(SUM(hogares), 0),                                                               
        2                                                                                        
    ) AS
    tasa_efectividad_pct,
	SUM(valor_asignado) AS
    valor_total_cop,
	ROUND(SUM(valor_asignado) / NULLIF(SUM(hogares), 0), 0) AS
    valor_promedio_hogar_cop
FROM
	vw_subsidios_analitico
GROUP BY
	linea_programa,
	programa
ORDER BY
	hogares_totales DESC;
-- 4. Distribución Territorial por Municipio (DIVIPOLA)                                          
CREATE OR REPLACE VIEW vw_resumen_territorial AS                                                 
WITH totales_nacionales AS (
SELECT
	SUM(hogares) AS nat_hogares,
	SUM(valor_asignado) AS nat_valor
FROM
	vw_subsidios_analitico                                                                  
),                                                                                               
por_municipio AS (
SELECT
	codigo_divipola_departamento,
	departamento,
	codigo_divipola_municipio,
	municipio,
	municipio_etiqueta,
	COUNT(DISTINCT programa) AS programas_activos,
	SUM(hogares) AS hogares_totales,
	SUM(CASE WHEN es_asignacion_efectiva THEN hogares ELSE 0 END) AS hogares_efectivos,
	ROUND(                                                                                   
            100.0 * SUM(CASE WHEN es_asignacion_efectiva THEN hogares ELSE 0 END)                
            / NULLIF(SUM(hogares), 0),                                                           
            2                                                                                    
        ) AS                     
        tasa_efectividad_pct,
	SUM(valor_asignado) AS valor_total_cop,
	ROUND(SUM(valor_asignado) / NULLIF(SUM(hogares), 0), 0) AS                     
        valor_promedio_hogar_cop
FROM
	vw_subsidios_analitico
GROUP BY
	codigo_divipola_departamento,
	departamento,
	codigo_divipola_municipio,
	municipio,
	municipio_etiqueta                                                                       
)                                                                                                
SELECT
	m.*,
	ROUND(100.0 * m.hogares_totales / NULLIF(t.nat_hogares, 0), 3) AS                     
    participacion_hogares_pct,
	ROUND(100.0 * m.valor_total_cop / NULLIF(t.nat_valor, 0), 3) AS                     
    participacion_valor_pct,
	CASE
		WHEN m.hogares_totales >= 10000 THEN '1. Gran Centro (>10k hogares)'
		WHEN m.hogares_totales >= 1000 THEN '2. Ciudad Intermedia (1k-10k)'
		WHEN m.hogares_totales >= 100 THEN '3. Municipio Medio (100-999)'
		ELSE '4. Municipio Pequeño (<100)'
	END AS                     
    categoria_territorial
FROM
	por_municipio AS m
CROSS JOIN totales_nacionales AS t
ORDER BY
	m.hogares_totales DESC;
-- 5. Vista de Auditoría (transparencia sobre los 47 registros en cero)                          
CREATE OR REPLACE VIEW vw_auditoria_registros_cero AS                                            
SELECT
	f.anio_asignacion,
	dm.departamento,
	dm.municipio_etiqueta,
	dp.programa,
	de.estado_postulacion,
	f.num_registros_origen,
	f.hogares,
	f.valor_asignado
FROM
	fact_subsidios AS f
INNER JOIN dim_municipio AS dm ON
	f.codigo_divipola_municipio = dm.codigo_divipola_municipio
INNER JOIN dim_programa AS dp ON
	f.programa_id = dp.programa_id
INNER JOIN dim_estado AS de ON
	f.estado_id = de.estado_id
WHERE
	f.es_registro_cero
ORDER BY
	f.anio_asignacion DESC,
	dm.departamento,
	dm.municipio;