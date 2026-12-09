-- Pronóstico de los próximos 3 meses con rango calibrado (nivel 0,99 ≈ 90 % de cobertura real).
CREATE OR REPLACE TABLE radar_oro.pronosticos AS
SELECT f.producto, s.grupo_iva, f.mercado, s.ciudad,
       DATE(f.forecast_timestamp)                         AS mes,
       ROUND(f.forecast_value)                            AS precio_esperado,
       GREATEST(0, ROUND(f.prediction_interval_lower_bound)) AS minimo_esperado,
       ROUND(f.prediction_interval_upper_bound)           AS maximo_esperado,
       CURRENT_TIMESTAMP()                                AS generado_en
FROM ML.FORECAST(MODEL radar_oro.arima_precios, STRUCT(3 AS horizon, 0.99 AS confidence_level)) f
JOIN (SELECT DISTINCT producto, grupo_iva, mercado, ciudad FROM radar_oro.serie_entrenamiento) s
  USING (producto, mercado);
