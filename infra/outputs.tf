output "bucket_bronce" {
  value = "gs://${google_storage_bucket.bronce.name}"
}

output "datasets" {
  value = [google_bigquery_dataset.plata.dataset_id, google_bigquery_dataset.oro.dataset_id]
}

output "repositorio_imagenes" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.radar.repository_id}"
}

output "cuentas_de_servicio" {
  value = { for k, sa in google_service_account.sa : k => sa.email }
}

output "servicios" {
  value = local.desplegar ? {
    procesamiento = google_cloud_run_v2_service.procesamiento[0].uri
    alertas       = google_cloud_run_v2_service.alertas[0].uri
  } : {}
}
