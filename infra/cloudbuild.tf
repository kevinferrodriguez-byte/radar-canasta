# Permisos de la cuenta con la que corre Cloud Build (en proyectos nuevos es la
# cuenta predeterminada de Compute Engine) para el despliegue canario.
locals {
  cuenta_build = "serviceAccount:${var.cuenta_build != "" ? var.cuenta_build : "${data.google_project.this.number}-compute@developer.gserviceaccount.com"}"
}

resource "google_project_iam_member" "build" {
  for_each = toset([
    "roles/run.developer",            # desplegar revisiones y mover tráfico
    "roles/run.invoker",              # prueba de humo contra los servicios privados
    "roles/artifactregistry.writer",  # publicar la imagen
    "roles/logging.logWriter",        # registros del build
  ])
  project = var.project_id
  role    = each.value
  member  = local.cuenta_build
}

# Desplegar una revisión «como» la cuenta de servicio de cada componente.
resource "google_service_account_iam_member" "build_actua_como" {
  for_each           = toset(["ingesta", "procesamiento", "alertas", "api"])
  service_account_id = google_service_account.sa[each.key].name
  role               = "roles/iam.serviceAccountUser"
  member             = local.cuenta_build
}

# La prueba de humo usa un token de rc-scheduler (que ya puede invocar los servicios).
resource "google_service_account_iam_member" "build_firma_como_scheduler" {
  service_account_id = google_service_account.sa["scheduler"].name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = local.cuenta_build
}
