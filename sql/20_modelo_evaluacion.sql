-- Modelo de evaluación: entrena hasta oct-2025 y deja nov-2025 a oct-2026 para medir el error.
CREATE OR REPLACE MODEL radar_oro.arima_evaluacion
OPTIONS (
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'fecha',
  time_series_data_col = 'precio_kg',
  time_series_id_col = ['producto', 'mercado'],
  data_frequency = 'MONTHLY',
  horizon = 12,
  auto_arima = TRUE
) AS
SELECT producto, mercado, fecha, precio_kg
FROM radar_oro.serie_entrenamiento
WHERE fecha <= DATE '2025-10-01';
