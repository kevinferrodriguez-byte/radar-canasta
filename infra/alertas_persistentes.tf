# Alerta persistente: el precio quedó fuera del rango esperado en al menos 3
# de los últimos 5 boletines de ese producto y mercado. Filtra el ruido diario.
resource "google_bigquery_table" "v_alertas_persistentes" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_alertas_persistentes"
  deletion_protection = false
  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH ultimos AS (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY producto, mercado ORDER BY fecha DESC) AS n
        FROM `${var.project_id}.radar_oro.${google_bigquery_table.v_alertas.table_id}`
        WHERE estado != 'sin pronóstico'),
      resumen AS (
        SELECT producto, grupo_iva, mercado, ciudad,
               MAX(fecha)                                        AS ultima_fecha,
               ARRAY_AGG(precio_kg ORDER BY fecha DESC LIMIT 1)[OFFSET(0)]       AS ultimo_precio,
               ARRAY_AGG(precio_esperado ORDER BY fecha DESC LIMIT 1)[OFFSET(0)] AS precio_esperado,
               ROUND(AVG(desviacion_pct), 1)                     AS desviacion_promedio_pct,
               COUNTIF(estado = 'alza atípica')                  AS boletines_en_alza,
               COUNTIF(estado = 'baja atípica')                  AS boletines_en_baja,
               COUNT(*)                                          AS boletines
        FROM ultimos WHERE n <= 5
        GROUP BY producto, grupo_iva, mercado, ciudad)
      SELECT *, IF(boletines_en_alza >= 3, 'alza sostenida', 'baja sostenida') AS alerta
      FROM resumen
      WHERE (boletines_en_alza >= 3 OR boletines_en_baja >= 3)
        AND ultima_fecha >= DATE_SUB((SELECT MAX(fecha) FROM `${var.project_id}.radar_plata.precios_diarios`), INTERVAL 7 DAY)
    SQL
  }
}
