# Mercados del boletín diario con nombre corto (p. ej. "Medellín, CMA").
resource "google_bigquery_table" "equivalencias_mercados" {
  dataset_id          = google_bigquery_dataset.plata.dataset_id
  table_id            = "equivalencias_mercados"
  deletion_protection = false
  schema = jsonencode([
    { name = "mercado", type = "STRING", mode = "REQUIRED", description = "Nombre en el boletín diario" },
    { name = "mercado_historico", type = "STRING", mode = "REQUIRED", description = "Nombre en las series históricas" },
  ])
}

# Alertas: precio del día frente al rango esperado del mes (pronóstico calibrado).
resource "google_bigquery_table" "v_alertas" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_alertas"
  deletion_protection = false
  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH d AS (
        SELECT d.fecha, d.producto, d.mercado, d.ciudad, d.precio_kg,
               COALESCE(e.mercado_historico, d.mercado) AS mercado_historico
        FROM `${var.project_id}.radar_plata.precios_diarios` d
        LEFT JOIN `${var.project_id}.radar_plata.${google_bigquery_table.equivalencias_mercados.table_id}` e
          USING (mercado)
        WHERE d.precio_kg IS NOT NULL)
      SELECT d.fecha, d.producto, c.grupo_iva, d.mercado, d.ciudad, d.precio_kg,
             p.precio_esperado, p.minimo_esperado, p.maximo_esperado,
             ROUND(100 * SAFE_DIVIDE(d.precio_kg - p.precio_esperado, p.precio_esperado), 1) AS desviacion_pct,
             CASE
               WHEN p.precio_esperado IS NULL     THEN 'sin pronóstico'
               WHEN d.precio_kg > p.maximo_esperado THEN 'alza atípica'
               WHEN d.precio_kg < p.minimo_esperado THEN 'baja atípica'
               ELSE 'normal'
             END AS estado
      FROM d
      JOIN `${var.project_id}.radar_plata.catalogo_productos` c USING (producto)
      LEFT JOIN `${var.project_id}.radar_oro.pronosticos` p
        ON p.producto = d.producto AND p.mercado = d.mercado_historico
       AND p.mes = DATE_TRUNC(d.fecha, MONTH)
    SQL
  }
}
