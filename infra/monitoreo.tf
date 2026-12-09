# Fase 3: monitoreo. Avisa por correo si algo falla en la cadena automática.

resource "google_monitoring_notification_channel" "correo" {
  for_each     = toset(compact(split(",", replace(var.correo_alertas, " ", ""))))
  display_name = "Radar Canasta - ${each.value}"
  type         = "email"
  labels = {
    email_address = each.value
  }
  depends_on = [google_project_service.apis]
}

locals {
  canales = [for c in google_monitoring_notification_channel.correo : c.id]
}

# 1. Mensajes que fallaron 5 veces y quedaron en dead-letter.
resource "google_monitoring_alert_policy" "dead_letter" {
  display_name          = "Radar Canasta - mensajes en dead-letter"
  combiner              = "OR"
  notification_channels = local.canales
  conditions {
    display_name = "Hay mensajes sin procesar en dead-letter-revision"
    condition_threshold {
      filter          = "resource.type = \"pubsub_subscription\" AND resource.labels.subscription_id = \"dead-letter-revision\" AND metric.type = \"pubsub.googleapis.com/subscription/num_undelivered_messages\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "300s"
      aggregations {
        alignment_period   = "300s"
        per_series_aligner = "ALIGN_MAX"
      }
    }
  }
  documentation {
    content = "Un boletín o un aviso falló 5 veces. Revisar con: gcloud pubsub subscriptions pull dead-letter-revision --limit=5"
  }
}

# 2. Errores 5xx en los servicios de Cloud Run.
resource "google_monitoring_alert_policy" "errores_5xx" {
  display_name          = "Radar Canasta - errores 5xx en Cloud Run"
  combiner              = "OR"
  notification_channels = local.canales
  conditions {
    display_name = "Más de 3 respuestas 5xx en 5 minutos"
    condition_threshold {
      filter          = "resource.type = \"cloud_run_revision\" AND metric.type = \"run.googleapis.com/request_count\" AND metric.labels.response_code_class = \"5xx\""
      comparison      = "COMPARISON_GT"
      threshold_value = 3
      duration        = "0s"
      aggregations {
        alignment_period     = "300s"
        per_series_aligner   = "ALIGN_SUM"
        cross_series_reducer = "REDUCE_SUM"
        group_by_fields      = ["resource.labels.service_name"]
      }
    }
  }
}

# 3. La ejecución del job de ingesta terminó con error.
resource "google_monitoring_alert_policy" "ingesta_fallida" {
  display_name          = "Radar Canasta - ingesta diaria fallida"
  combiner              = "OR"
  notification_channels = local.canales
  conditions {
    display_name = "Ejecución del job ingesta con resultado failed"
    condition_threshold {
      filter          = "resource.type = \"cloud_run_job\" AND resource.labels.job_name = \"ingesta\" AND metric.type = \"run.googleapis.com/job/completed_execution_count\" AND metric.labels.result = \"failed\""
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "0s"
      aggregations {
        alignment_period   = "3600s"
        per_series_aligner = "ALIGN_SUM"
      }
    }
  }
}

# Tablero de operación.
resource "google_monitoring_dashboard" "operacion" {
  dashboard_json = jsonencode({
    displayName = "Radar Canasta - operación"
    mosaicLayout = {
      columns = 12
      tiles = [
        { width = 6, height = 4, widget = { title = "Solicitudes por servicio (Cloud Run)", xyChart = { dataSets = [{
          plotType = "STACKED_BAR"
          timeSeriesQuery = { timeSeriesFilter = {
            filter      = "resource.type = \"cloud_run_revision\" AND metric.type = \"run.googleapis.com/request_count\""
            aggregation = { alignmentPeriod = "300s", perSeriesAligner = "ALIGN_SUM", crossSeriesReducer = "REDUCE_SUM", groupByFields = ["resource.labels.service_name"] } } } }] } } },
        { xPos = 6, width = 6, height = 4, widget = { title = "Latencia p95 por servicio (ms)", xyChart = { dataSets = [{
          plotType = "LINE"
          timeSeriesQuery = { timeSeriesFilter = {
            filter      = "resource.type = \"cloud_run_revision\" AND metric.type = \"run.googleapis.com/request_latencies\""
            aggregation = { alignmentPeriod = "300s", perSeriesAligner = "ALIGN_PERCENTILE_95", crossSeriesReducer = "REDUCE_MAX", groupByFields = ["resource.labels.service_name"] } } } }] } } },
        { yPos = 4, width = 6, height = 4, widget = { title = "Instancias activas por servicio", xyChart = { dataSets = [{
          plotType = "LINE"
          timeSeriesQuery = { timeSeriesFilter = {
            filter      = "resource.type = \"cloud_run_revision\" AND metric.type = \"run.googleapis.com/container/instance_count\""
            aggregation = { alignmentPeriod = "60s", perSeriesAligner = "ALIGN_MAX", crossSeriesReducer = "REDUCE_SUM", groupByFields = ["resource.labels.service_name"] } } } }] } } },
        { xPos = 6, yPos = 4, width = 6, height = 4, widget = { title = "Mensajes en dead-letter", xyChart = { dataSets = [{
          plotType = "LINE"
          timeSeriesQuery = { timeSeriesFilter = {
            filter      = "resource.type = \"pubsub_subscription\" AND resource.labels.subscription_id = \"dead-letter-revision\" AND metric.type = \"pubsub.googleapis.com/subscription/num_undelivered_messages\""
            aggregation = { alignmentPeriod = "300s", perSeriesAligner = "ALIGN_MAX" } } } }] } } },
      ]
    }
  })
  depends_on = [google_project_service.apis]
}
