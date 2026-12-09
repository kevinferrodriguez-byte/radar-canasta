# Fase 3: vistas para el tablero de Looker Studio y reentrenamiento mensual.

locals {
  p = var.project_id
}

# Precio promedio nacional por producto y mes (2013 en adelante) y su variación anual.
resource "google_bigquery_table" "v_tablero_precios" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_tablero_precios"
  deletion_protection = false
  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH nacional AS (
        SELECT fecha, producto, grupo_iva, ROUND(AVG(precio_kg)) AS precio_promedio_kg,
               COUNT(DISTINCT mercado) AS mercados
        FROM `${local.p}.radar_oro.v_serie_mensual`
        GROUP BY fecha, producto, grupo_iva)
      SELECT n.*,
             ROUND(100 * SAFE_DIVIDE(n.precio_promedio_kg - a.precio_promedio_kg, a.precio_promedio_kg), 1) AS var_anual_pct
      FROM nacional n
      LEFT JOIN nacional a
        ON a.producto = n.producto AND a.fecha = DATE_SUB(n.fecha, INTERVAL 12 MONTH)
    SQL
  }
  depends_on = [google_bigquery_table.v_serie_mensual]
}

# Índice «Canasta IVA»: precio de cada grupo (propuesta / control / otro) con
# base 2013 = 100 y su variación anual promedio.
resource "google_bigquery_table" "v_tablero_canasta_iva" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_tablero_canasta_iva"
  deletion_protection = false
  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH base AS (
        SELECT producto, AVG(precio_promedio_kg) AS precio_2013
        FROM `${local.p}.radar_oro.${google_bigquery_table.v_tablero_precios.table_id}`
        WHERE EXTRACT(YEAR FROM fecha) = 2013
        GROUP BY producto)
      SELECT t.fecha, t.grupo_iva,
             ROUND(AVG(100 * t.precio_promedio_kg / b.precio_2013), 1) AS indice_base_2013,
             ROUND(AVG(t.var_anual_pct), 1)                           AS var_anual_promedio_pct,
             COUNT(DISTINCT t.producto)                               AS productos
      FROM `${local.p}.radar_oro.${google_bigquery_table.v_tablero_precios.table_id}` t
      JOIN base b USING (producto)
      GROUP BY t.fecha, t.grupo_iva
    SQL
  }
}

# Serie real de los últimos 24 meses + pronóstico nacional de los próximos 3.
resource "google_bigquery_table" "v_tablero_pronostico" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_tablero_pronostico"
  deletion_protection = false
  view {
    use_legacy_sql = false
    query          = <<-SQL
      SELECT fecha, producto, grupo_iva, 'real' AS tipo,
             ROUND(AVG(precio_kg)) AS precio_kg, CAST(NULL AS FLOAT64) AS minimo, CAST(NULL AS FLOAT64) AS maximo
      FROM `${local.p}.radar_oro.serie_entrenamiento`
      WHERE fecha >= DATE_SUB((SELECT MAX(fecha) FROM `${local.p}.radar_oro.serie_entrenamiento`), INTERVAL 24 MONTH)
      GROUP BY fecha, producto, grupo_iva
      UNION ALL
      SELECT mes, producto, grupo_iva, 'pronóstico',
             ROUND(AVG(precio_esperado)), ROUND(AVG(minimo_esperado)), ROUND(AVG(maximo_esperado))
      FROM `${local.p}.radar_oro.pronosticos`
      GROUP BY mes, producto, grupo_iva
    SQL
  }
}

# Precios del último boletín en pesos, por producto y mercado: precio de hoy,
# último precio anterior del mismo mercado, precio esperado del mes y estado.
# La usan la página web (vía API) y la página «Precios de hoy» del tablero.
resource "google_bigquery_table" "v_tablero_hoy" {
  dataset_id          = google_bigquery_dataset.oro.dataset_id
  table_id            = "v_tablero_hoy"
  deletion_protection = false
  view {
    use_legacy_sql = false
    query          = <<-SQL
      WITH base AS (
        SELECT fecha, producto, ANY_VALUE(grupo_iva) AS grupo_iva, mercado, ANY_VALUE(ciudad) AS ciudad,
               AVG(precio_kg) AS precio_kg, AVG(precio_esperado) AS precio_esperado,
               AVG(minimo_esperado) AS minimo_esperado, AVG(maximo_esperado) AS maximo_esperado,
               ANY_VALUE(estado) AS estado
        FROM `${local.p}.radar_oro.${google_bigquery_table.v_alertas.table_id}`
        GROUP BY fecha, producto, mercado),
      ultima AS (SELECT MAX(fecha) AS fecha FROM base),
      hoy AS (SELECT b.* FROM base b JOIN ultima USING (fecha)),
      anterior AS (
        SELECT producto, mercado, fecha AS fecha_anterior, precio_kg AS precio_anterior
        FROM base WHERE fecha < (SELECT fecha FROM ultima)
        QUALIFY ROW_NUMBER() OVER (PARTITION BY producto, mercado ORDER BY fecha DESC) = 1)
      SELECT h.fecha, h.producto, h.grupo_iva, h.mercado, h.ciudad,
             ROUND(h.precio_kg) AS precio_kg,
             a.fecha_anterior, ROUND(a.precio_anterior) AS precio_anterior,
             ROUND(h.precio_kg - a.precio_anterior) AS cambio_pesos,
             ROUND(100 * SAFE_DIVIDE(h.precio_kg - a.precio_anterior, a.precio_anterior), 1) AS cambio_pct,
             ROUND(h.precio_esperado) AS precio_esperado,
             ROUND(h.minimo_esperado) AS minimo_esperado, ROUND(h.maximo_esperado) AS maximo_esperado,
             ROUND(h.precio_kg - h.precio_esperado) AS diferencia_pesos,
             ROUND(100 * SAFE_DIVIDE(h.precio_kg - h.precio_esperado, h.precio_esperado), 1) AS diferencia_pct,
             h.estado,
             IFNULL(s.alerta, 'sin alerta sostenida') AS alerta_sostenida
      FROM hoy h
      LEFT JOIN anterior a USING (producto, mercado)
      LEFT JOIN `${local.p}.radar_oro.${google_bigquery_table.v_alertas_persistentes.table_id}` s
        USING (producto, mercado)
    SQL
  }
}

# ---------- Reentrenamiento mensual (consulta programada) ----------
resource "google_service_account_iam_member" "dts_firma_tokens" {
  service_account_id = google_service_account.sa["procesamiento"].name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = "serviceAccount:service-${data.google_project.this.number}@gcp-sa-bigquerydatatransfer.iam.gserviceaccount.com"
}

resource "google_bigquery_data_transfer_config" "reentrenamiento" {
  display_name         = "reentrenamiento-mensual"
  location             = var.region
  data_source_id       = "scheduled_query"
  schedule             = "2 of month 12:00" # 7:00 a. m. hora de Colombia
  service_account_name = google_service_account.sa["procesamiento"].email
  params = {
    query = file("${path.module}/../sql/60_reentrenamiento_mensual.sql")
  }
  depends_on = [google_service_account_iam_member.dts_firma_tokens, google_bigquery_dataset_iam_member.procesamiento_edita]
}
