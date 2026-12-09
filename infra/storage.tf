# Zona bronce: archivos crudos del DANE tal como llegan (ADR-03).
resource "google_storage_bucket" "bronce" {
  name                        = "${var.project_id}-bronce"
  location                    = upper(var.region)
  storage_class               = "STANDARD"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true # permite `terraform destroy` al cierre del curso

  versioning {
    enabled = true
  }

  # Ciclo de vida: Standard -> Nearline (30 días) -> Coldline (90 días).
  lifecycle_rule {
    condition {
      age                   = 30
      matches_storage_class = ["STANDARD"]
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }

  lifecycle_rule {
    condition {
      age                   = 90
      matches_storage_class = ["NEARLINE"]
    }
    action {
      type          = "SetStorageClass"
      storage_class = "COLDLINE"
    }
  }

  # Las versiones reemplazadas se borran a los 30 días.
  lifecycle_rule {
    condition {
      days_since_noncurrent_time = 30
      with_state                 = "ARCHIVED"
    }
    action {
      type = "Delete"
    }
  }

  depends_on = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "ingesta_escribe" {
  bucket = google_storage_bucket.bronce.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.sa["ingesta"].email}"
}

resource "google_storage_bucket_iam_member" "procesamiento_lee" {
  bucket = google_storage_bucket.bronce.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.sa["procesamiento"].email}"
}
