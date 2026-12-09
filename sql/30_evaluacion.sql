-- Error (MAPE %) por horizonte: ARIMA_PLUS frente a dos líneas base.
--   ingenuo     = repetir el último precio conocido (oct-2025)
--   estacional  = repetir el precio del mismo mes del año anterior
CREATE OR REPLACE TABLE radar_oro.evaluacion_modelo AS
WITH f AS (
  SELECT producto, mercado, DATE(forecast_timestamp) AS fecha, forecast_value,
         prediction_interval_lower_bound AS bajo, prediction_interval_upper_bound AS alto
  FROM ML.FORECAST(MODEL radar_oro.arima_evaluacion, STRUCT(12 AS horizon, 0.9 AS confidence_level))),
real AS (
  SELECT producto, grupo_iva, mercado, fecha, precio_kg
  FROM radar_oro.serie_entrenamiento WHERE fecha > DATE '2025-10-01'),
ultimo AS (
  SELECT producto, mercado, ARRAY_AGG(precio_kg ORDER BY fecha DESC LIMIT 1)[OFFSET(0)] AS ultimo
  FROM radar_oro.serie_entrenamiento WHERE fecha <= DATE '2025-10-01'
  GROUP BY producto, mercado),
anio_antes AS (
  SELECT producto, mercado, DATE_ADD(fecha, INTERVAL 12 MONTH) AS fecha, precio_kg AS hace_un_anio
  FROM radar_oro.serie_entrenamiento)
SELECT r.producto, r.grupo_iva, r.mercado, r.fecha,
       DATE_DIFF(r.fecha, DATE '2025-10-01', MONTH) AS horizonte_meses,
       r.precio_kg AS real, f.forecast_value AS arima, f.bajo, f.alto,
       u.ultimo AS ingenuo, a.hace_un_anio AS estacional
FROM real r
JOIN f USING (producto, mercado, fecha)
JOIN ultimo u USING (producto, mercado)
LEFT JOIN anio_antes a USING (producto, mercado, fecha);

SELECT horizonte_meses, COUNT(*) AS n,
       ROUND(100 * AVG(ABS(arima - real) / real), 1)      AS mape_arima,
       ROUND(100 * AVG(ABS(ingenuo - real) / real), 1)    AS mape_ingenuo,
       ROUND(100 * AVG(ABS(estacional - real) / real), 1) AS mape_estacional,
       ROUND(100 * AVG(IF(real BETWEEN bajo AND alto, 1, 0)), 1) AS cobertura_intervalo_90
FROM radar_oro.evaluacion_modelo
GROUP BY horizonte_meses ORDER BY horizonte_meses;
