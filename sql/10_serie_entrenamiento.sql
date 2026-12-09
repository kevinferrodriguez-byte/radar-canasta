-- Series mensuales con historia suficiente: ≥ 120 meses y datos recientes.
CREATE OR REPLACE TABLE radar_oro.serie_entrenamiento
CLUSTER BY producto, mercado AS
WITH s AS (
  SELECT fecha, producto, grupo_iva, mercado, ANY_VALUE(ciudad) AS ciudad, AVG(precio_kg) AS precio_kg
  FROM radar_oro.v_serie_mensual
  GROUP BY fecha, producto, grupo_iva, mercado)
SELECT * FROM s
WHERE TRUE
QUALIFY COUNT(*) OVER (PARTITION BY producto, mercado) >= 120
    AND MAX(fecha) OVER (PARTITION BY producto, mercado) >= DATE '2026-07-01';
