# Zonas plata (datos limpios) y oro (series y vistas listas para consumo). ADR-04.

resource "google_bigquery_dataset" "plata" {
  dataset_id                 = "radar_plata"
  friendly_name              = "Radar Canasta - zona plata"
  description                = "Precios diarios limpios del SIPSA y catálogo de productos."
  location                   = var.region
  delete_contents_on_destroy = true
  depends_on                 = [google_project_service.apis]
}

resource "google_bigquery_dataset" "oro" {
  dataset_id                 = "radar_oro"
  friendly_name              = "Radar Canasta - zona oro"
  description                = "Series semanales, pronósticos y vistas para el tablero."
  location                   = var.region
  delete_contents_on_destroy = true
  depends_on                 = [google_project_service.apis]
}

resource "google_bigquery_table" "precios_diarios" {
  dataset_id          = google_bigquery_dataset.plata.dataset_id
  table_id            = "precios_diarios"
  description         = "Un registro por fecha, producto y mercado. Precio en $/kg; nulo si el boletín dice n.d."
  deletion_protection = false

  time_partitioning {
    type  = "DAY"
    field = "fecha"
  }
  clustering = ["producto", "mercado"]

  schema = jsonencode([
    { name = "fecha", type = "DATE", mode = "REQUIRED" },
    { name = "grupo", type = "STRING", mode = "NULLABLE" },
    { name = "producto", type = "STRING", mode = "REQUIRED" },
    { name = "variedad_predominante", type = "BOOL", mode = "NULLABLE" },
    { name = "mercado", type = "STRING", mode = "REQUIRED" },
    { name = "ciudad", type = "STRING", mode = "NULLABLE" },
    { name = "precio_kg", type = "INT64", mode = "NULLABLE" },
    { name = "var_pct", type = "FLOAT64", mode = "NULLABLE", description = "Variación % frente al día de mercado anterior" },
    { name = "fuente", type = "STRING", mode = "NULLABLE", description = "soap o anexo_excel" },
    { name = "archivo", type = "STRING", mode = "NULLABLE", description = "Ruta gs:// del archivo crudo" },
    { name = "lote_id", type = "STRING", mode = "NULLABLE" },
    { name = "cargado_en", type = "TIMESTAMP", mode = "NULLABLE" },
  ])
}

resource "google_bigquery_table" "precios_mensuales" {
  dataset_id          = google_bigquery_dataset.plata.dataset_id
  table_id            = "precios_mensuales"
  description         = "Histórico SIPSA 2013–2026: precio promedio mensual por producto y mercado (fecha = día 1 del mes)."
  deletion_protection = false

  time_partitioning {
    type  = "MONTH"
    field = "fecha"
  }
  clustering = ["producto", "mercado"]

  schema = jsonencode([
    { name = "fecha", type = "DATE", mode = "REQUIRED" },
    { name = "grupo", type = "STRING", mode = "NULLABLE" },
    { name = "producto", type = "STRING", mode = "REQUIRED" },
    { name = "cod_cpc", type = "STRING", mode = "NULLABLE", description = "Clasificación Central de Productos (desde 2023)" },
    { name = "mercado", type = "STRING", mode = "REQUIRED" },
    { name = "ciudad", type = "STRING", mode = "NULLABLE" },
    { name = "departamento", type = "STRING", mode = "NULLABLE" },
    { name = "cod_municipio", type = "STRING", mode = "NULLABLE", description = "Código DIVIPOLA (desde 2023)" },
    { name = "precio_kg", type = "INT64", mode = "NULLABLE" },
    { name = "archivo", type = "STRING", mode = "NULLABLE" },
    { name = "lote_id", type = "STRING", mode = "NULLABLE" },
    { name = "cargado_en", type = "TIMESTAMP", mode = "NULLABLE" },
  ])
}

resource "google_bigquery_table" "catalogo_productos" {
  dataset_id          = google_bigquery_dataset.plata.dataset_id
  table_id            = "catalogo_productos"
  description         = "Productos del boletín diario y su grupo frente a la propuesta de IVA (propuesta, control u otro)."
  deletion_protection = false

  schema = jsonencode([
    { name = "producto", type = "STRING", mode = "REQUIRED" },
    { name = "grupo", type = "STRING", mode = "NULLABLE" },
    { name = "grupo_iva", type = "STRING", mode = "NULLABLE" },
    { name = "nota", type = "STRING", mode = "NULLABLE" },
  ])
}

# Serie semanal por producto y mercado: insumo del modelo de pronóstico.
resource "google_bigquery_table" "v_precios_semanales" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_precios_semanales"
  deletion_protection = false

  view {
    use_legacy_sql = false
    query          = <<-SQL
      SELECT
        DATE_TRUNC(fecha, WEEK(MONDAY)) AS semana,
        producto, grupo, mercado, ciudad,
        ROUND(AVG(precio_kg), 0) AS precio_promedio_kg,
        COUNT(precio_kg)         AS dias_con_dato
      FROM `${var.project_id}.${google_bigquery_dataset.plata.dataset_id}.${google_bigquery_table.precios_diarios.table_id}`
      WHERE precio_kg IS NOT NULL
      GROUP BY semana, producto, grupo, mercado, ciudad
    SQL
  }
}

# Tablero «Canasta IVA»: variación semanal promedio de los productos de la
# propuesta frente a los de control.
resource "google_bigquery_table" "v_canasta_iva" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_canasta_iva"
  deletion_protection = false

  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH variaciones AS (
        SELECT
          semana, producto, mercado,
          100 * SAFE_DIVIDE(
            precio_promedio_kg - LAG(precio_promedio_kg) OVER w,
            LAG(precio_promedio_kg) OVER w) AS var_semanal_pct
        FROM `${var.project_id}.${google_bigquery_dataset.oro.dataset_id}.${google_bigquery_table.v_precios_semanales.table_id}`
        WINDOW w AS (PARTITION BY producto, mercado ORDER BY semana)
      )
      SELECT
        v.semana, c.grupo_iva,
        ROUND(AVG(v.var_semanal_pct), 2) AS variacion_promedio_pct,
        COUNT(*)                        AS series
      FROM variaciones v
      JOIN `${var.project_id}.${google_bigquery_dataset.plata.dataset_id}.${google_bigquery_table.catalogo_productos.table_id}` c
        USING (producto)
      WHERE v.var_semanal_pct IS NOT NULL
      GROUP BY v.semana, c.grupo_iva
    SQL
  }
}

# Permisos por dataset (ADR-11).
resource "google_bigquery_dataset_iam_member" "procesamiento_edita" {
  for_each   = { plata = google_bigquery_dataset.plata.dataset_id, oro = google_bigquery_dataset.oro.dataset_id }
  dataset_id = each.value
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.sa["procesamiento"].email}"
}

resource "google_bigquery_dataset_iam_member" "api_lee" {
  for_each   = { plata = google_bigquery_dataset.plata.dataset_id, oro = google_bigquery_dataset.oro.dataset_id }
  dataset_id = each.value
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.sa["api"].email}"
}
