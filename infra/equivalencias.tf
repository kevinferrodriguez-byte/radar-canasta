# Nombres del boletín diario que en el histórico aparecen por variedad
# (p. ej. "Tomate" -> "Tomate chonto"). Los demás productos se llaman igual.
resource "google_bigquery_table" "equivalencias_productos" {
  dataset_id          = google_bigquery_dataset.plata.dataset_id
  table_id            = "equivalencias_productos"
  deletion_protection = false
  schema = jsonencode([
    { name = "producto", type = "STRING", mode = "REQUIRED", description = "Nombre en el boletín diario" },
    { name = "producto_historico", type = "STRING", mode = "REQUIRED", description = "Nombre en las series históricas" },
    { name = "nota", type = "STRING", mode = "NULLABLE" },
  ])
}

# Serie mensual 2013–hoy de los 36 productos del boletín: insumo del modelo.
resource "google_bigquery_table" "v_serie_mensual" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_serie_mensual"
  deletion_protection = false
  view {
    use_legacy_sql = false
    query          = <<-SQL
      SELECT
        m.fecha, c.producto, c.grupo_iva, m.producto AS variedad_historica,
        m.mercado, m.ciudad, m.departamento, m.precio_kg
      FROM `${var.project_id}.${google_bigquery_dataset.plata.dataset_id}.${google_bigquery_table.catalogo_productos.table_id}` c
      LEFT JOIN `${var.project_id}.${google_bigquery_dataset.plata.dataset_id}.${google_bigquery_table.equivalencias_productos.table_id}` e
        USING (producto)
      JOIN `${var.project_id}.${google_bigquery_dataset.plata.dataset_id}.${google_bigquery_table.precios_mensuales.table_id}` m
        ON m.producto = COALESCE(e.producto_historico, c.producto)
      WHERE m.precio_kg IS NOT NULL
    SQL
  }
}
