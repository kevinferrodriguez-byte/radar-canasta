# ADR-11: una cuenta de servicio por componente, con roles predefinidos mínimos
# y sin llaves descargadas. Los permisos sobre recursos concretos (bucket,
# tópicos, datasets) se asignan junto a cada recurso.

locals {
  cuentas = {
    ingesta       = "Radar Canasta - ingesta del SIPSA"
    procesamiento = "Radar Canasta - procesamiento y pronostico"
    alertas       = "Radar Canasta - alertas por Telegram"
    api           = "Radar Canasta - API de consulta"
    scheduler     = "Radar Canasta - disparo diario"
    gateway       = "Radar Canasta - API Gateway hacia Cloud Run"
  }
}

resource "google_service_account" "sa" {
  for_each     = local.cuentas
  account_id   = "rc-${each.key}"
  display_name = each.value
  depends_on   = [google_project_service.apis]
}

# Ejecutar consultas de BigQuery (se cobran al proyecto).
resource "google_project_iam_member" "bq_job_user" {
  for_each = toset(["procesamiento", "api"])
  project  = var.project_id
  role     = "roles/bigquery.jobUser"
  member   = "serviceAccount:${google_service_account.sa[each.key].email}"
}

# Leer y escribir documentos en Firestore.
resource "google_project_iam_member" "firestore_user" {
  for_each = toset(["procesamiento", "alertas", "api"])
  project  = var.project_id
  role     = "roles/datastore.user"
  member   = "serviceAccount:${google_service_account.sa[each.key].email}"
}
