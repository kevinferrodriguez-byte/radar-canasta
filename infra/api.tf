# Fase 2: API de consulta. API Gateway valida el JWT de Firebase Auth y llama a
# Cloud Run con su propia cuenta de servicio (el servicio no es público).

resource "google_cloud_run_v2_service" "api" {
  count               = local.desplegar ? 1 : 0
  name                = "api"
  location            = var.region
  deletion_protection = false

  template {
    service_account = google_service_account.sa["api"].email
    timeout         = "60s"
    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }
    max_instance_request_concurrency = 40
    containers {
      image   = var.imagen
      command = ["gunicorn"]
      args    = ["--bind", ":8080", "--workers", "1", "--threads", "8", "--timeout", "60", "servicios.api:app"]
      env {
        name  = "PROYECTO"
        value = var.project_id
      }
      env {
        name  = "FIREBASE_API_KEY"
        value = var.firebase_api_key
      }
      resources {
        limits            = { cpu = "1", memory = "512Mi" }
        cpu_idle          = true
        startup_cpu_boost = true
      }
    }
  }
  lifecycle {
    ignore_changes = [template[0].containers[0].image, traffic, client, client_version]
  }
}

resource "google_cloud_run_v2_service_iam_member" "gateway_invoca_api" {
  count    = local.desplegar ? 1 : 0
  location = var.region
  name     = google_cloud_run_v2_service.api[0].name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.sa["gateway"].email}"
}

resource "google_api_gateway_api" "api" {
  count    = local.desplegar ? 1 : 0
  provider = google-beta
  api_id     = "radar-canasta"
  depends_on = [google_project_service.apis]
}

resource "google_api_gateway_api_config" "api" {
  count                = local.desplegar ? 1 : 0
  provider             = google-beta
  api                  = google_api_gateway_api.api[0].api_id
  api_config_id_prefix = "radar-canasta-"

  openapi_documents {
    document {
      path = "openapi.yaml"
      contents = base64encode(templatefile("${path.module}/openapi.yaml.tftpl", {
        backend  = google_cloud_run_v2_service.api[0].uri
        proyecto = var.project_id
      }))
    }
  }
  gateway_config {
    backend_config {
      google_service_account = google_service_account.sa["gateway"].email
    }
  }
  lifecycle {
    create_before_destroy = true
  }
}

resource "google_api_gateway_gateway" "api" {
  count      = local.desplegar ? 1 : 0
  provider   = google-beta
  region     = var.region
  gateway_id = "radar-canasta"
  api_config = google_api_gateway_api_config.api[0].id
}

# El servicio administrado que crea API Gateway debe quedar habilitado en el proyecto.
resource "google_project_service" "api_gateway_servicio" {
  count              = local.desplegar ? 1 : 0
  service            = google_api_gateway_api.api[0].managed_service
  disable_on_destroy = false
  depends_on         = [google_api_gateway_api_config.api]
}

output "url_api" {
  value = local.desplegar ? "https://${google_api_gateway_gateway.api[0].default_hostname}" : null
}
