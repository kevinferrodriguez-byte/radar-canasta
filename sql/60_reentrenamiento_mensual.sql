-- Reentrenamiento mensual (consulta programada de BigQuery, día 2 de cada mes).
-- 1) Extiende la serie con los meses posteriores al histórico del DANE usando el
--    promedio de los boletines diarios (solo meses completos).
-- 2) Reentrena ARIMA_PLUS y 3) regenera los pronósticos de los próximos 3 meses.
DECLARE ultimo_historico DATE DEFAULT (SELECT MAX(fecha) FROM radar_plata.precios_mensuales);
DECLARE mes_actual DATE DEFAULT DATE_TRUNC(CURRENT_DATE('America/Bogota'), MONTH);

CREATE OR REPLACE TABLE radar_oro.serie_entrenamiento
CLUSTER BY producto, mercado AS
WITH historico AS (
  SELECT fecha, producto, grupo_iva, mercado, ANY_VALUE(ciudad) AS ciudad, AVG(precio_kg) AS precio_kg
  FROM radar_oro.v_serie_mensual
  GROUP BY fecha, producto, grupo_iva, mercado),
desde_diario AS (
  SELECT DATE_TRUNC(d.fecha, MONTH) AS fecha, d.producto, c.grupo_iva,
         COALESCE(e.mercado_historico, d.mercado) AS mercado,
         ANY_VALUE(d.ciudad) AS ciudad, AVG(d.precio_kg) AS precio_kg
  FROM radar_plata.precios_diarios d
  JOIN radar_plata.catalogo_productos c USING (producto)
  LEFT JOIN radar_plata.equivalencias_mercados e USING (mercado)
  WHERE d.precio_kg IS NOT NULL
    AND d.fecha > LAST_DAY(ultimo_historico)
    AND d.fecha < mes_actual
  GROUP BY 1, 2, 3, 4),
s AS (SELECT * FROM historico UNION ALL SELECT * FROM desde_diario)
SELECT * FROM s
WHERE TRUE
QUALIFY COUNT(*) OVER (PARTITION BY producto, mercado) >= 120
    AND MAX(fecha) OVER (PARTITION BY producto, mercado) >= DATE_SUB(mes_actual, INTERVAL 6 MONTH);

CREATE OR REPLACE MODEL radar_oro.arima_precios
OPTIONS (model_type = 'ARIMA_PLUS', time_series_timestamp_col = 'fecha', time_series_data_col = 'precio_kg',
         time_series_id_col = ['producto', 'mercado'], data_frequency = 'MONTHLY', horizon = 3, auto_arima = TRUE) AS
SELECT producto, mercado, fecha, precio_kg FROM radar_oro.serie_entrenamiento;

CREATE OR REPLACE TABLE radar_oro.pronosticos AS
SELECT f.producto, s.grupo_iva, f.mercado, s.ciudad,
       DATE(f.forecast_timestamp) AS mes,
       ROUND(f.forecast_value) AS precio_esperado,
       GREATEST(0, ROUND(f.prediction_interval_lower_bound)) AS minimo_esperado,
       ROUND(f.prediction_interval_upper_bound) AS maximo_esperado,
       CURRENT_TIMESTAMP() AS generado_en
FROM ML.FORECAST(MODEL radar_oro.arima_precios, STRUCT(3 AS horizon, 0.99 AS confidence_level)) f
JOIN (SELECT DISTINCT producto, grupo_iva, mercado, ciudad FROM radar_oro.serie_entrenamiento) s
  USING (producto, mercado);
