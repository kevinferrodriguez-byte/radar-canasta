# Fase 2: componentes en Cloud Run, conectados por Pub/Sub (ADR-01, ADR-02).
#   Scheduler ─▶ Job ingesta ─▶ [precios-crudos] ─▶ procesamiento ─▶ [pronosticos] ─▶ alertas ─▶ Telegram
# Todo se crea solo cuando var.imagen tiene valor.

locals {
  desplegar     = var.imagen != ""
  invocador     = google_service_account.sa["scheduler"].email
  agente_pubsub = "serviceAccount:service-${data.google_project.this.number}@gcp-sa-pubsub.iam.gserviceaccount.com"
}

# ---------- Secreto del bot (el valor se agrega a mano, nunca queda en el código) ----------
resource "google_secret_manager_secret" "telegram" {
  secret_id = "telegram-token"
  replication {
    auto {}
  }
  depends_on = [google_project_service.apis]
}

resource "google_secret_manager_secret_iam_member" "alertas_lee_token" {
  secret_id = google_secret_manager_secret.telegram.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.sa["alertas"].email}"
}

# ---------- Permisos adicionales de la Fase 2 ----------
resource "google_storage_bucket_iam_member" "ingesta_lee" {
  bucket = google_storage_bucket.bronce.name
  role   = "roles/storage.objectViewer" # para saber si un boletín ya está guardado
  member = "serviceAccount:${google_service_account.sa["ingesta"].email}"
}

resource "google_project_iam_member" "alertas_bq_job" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.sa["alertas"].email}"
}

resource "google_bigquery_dataset_iam_member" "alertas_lee" {
  for_each   = toset([google_bigquery_dataset.plata.dataset_id, google_bigquery_dataset.oro.dataset_id])
  dataset_id = each.key
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.sa["alertas"].email}"
}

# ---------- Job de ingesta ----------
resource "google_cloud_run_v2_job" "ingesta" {
  count               = local.desplegar ? 1 : 0
  name                = "ingesta"
  location            = var.region
  deletion_protection = false

  template {
    template {
      service_account = google_service_account.sa["ingesta"].email
      max_retries     = 1
      timeout         = "300s"
      containers {
        image   = var.imagen
        command = ["python", "-m", "servicios.ingesta"]
        env {
          name  = "PROYECTO"
          value = var.project_id
        }
        resources {
          limits = { cpu = "1", memory = "512Mi" }
        }
      }
    }
  }
  lifecycle {
    ignore_changes = [template[0].template[0].containers[0].image, client, client_version]
  }
}

# ---------- Servicio de procesamiento ----------
resource "google_cloud_run_v2_service" "procesamiento" {
  count               = local.desplegar ? 1 : 0
  name                = "procesamiento"
  location            = var.region
  deletion_protection = false

  template {
    service_account = google_service_account.sa["procesamiento"].email
    timeout         = "300s"
    scaling {
      min_instance_count = 0
      max_instance_count = 2
    }
    containers {
      image = var.imagen
      env {
        name  = "PROYECTO"
        value = var.project_id
      }
      resources {
        limits            = { cpu = "1", memory = "1Gi" }
        cpu_idle          = true
        startup_cpu_boost = true
      }
    }
  }
  lifecycle {
    # Cloud Build (canario) cambia la imagen y el tráfico; Terraform no lo revierte.
    ignore_changes = [template[0].containers[0].image, traffic, client, client_version]
  }
}

# ---------- Servicio de alertas ----------
resource "google_cloud_run_v2_service" "alertas" {
  count               = local.desplegar ? 1 : 0
  name                = "alertas"
  location            = var.region
  deletion_protection = false

  template {
    service_account = google_service_account.sa["alertas"].email
    timeout         = "120s"
    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }
    containers {
      image   = var.imagen
      command = ["gunicorn"]
      args    = ["--bind", ":8080", "--workers", "1", "--threads", "2", "--timeout", "120", "servicios.alertas:app"]
      env {
        name  = "PROYECTO"
        value = var.project_id
      }
      env {
        name  = "TELEGRAM_CHAT_ID"
        value = var.telegram_chat_id
      }
      dynamic "env" {
        for_each = var.telegram_habilitado ? [1] : []
        content {
          name = "TELEGRAM_TOKEN"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.telegram.secret_id
              version = "latest"
            }
          }
        }
      }
      resources {
        limits            = { cpu = "1", memory = "512Mi" }
        cpu_idle          = true
        startup_cpu_boost = true
      }
    }
  }
  lifecycle {
    # Cloud Build (canario) cambia la imagen y el tráfico; Terraform no lo revierte.
    ignore_changes = [template[0].containers[0].image, traffic, client, client_version]
  }
  depends_on = [google_secret_manager_secret_iam_member.alertas_lee_token]
}

# ---------- Quién puede invocar (nadie más: los servicios no son públicos) ----------
resource "google_cloud_run_v2_service_iam_member" "invocador" {
  for_each = local.desplegar ? {
    procesamiento = google_cloud_run_v2_service.procesamiento[0].name
    alertas       = google_cloud_run_v2_service.alertas[0].name
  } : {}
  location = var.region
  name     = each.value
  role     = "roles/run.invoker"
  member   = "serviceAccount:${local.invocador}"
}

resource "google_cloud_run_v2_job_iam_member" "invocador" {
  count    = local.desplegar ? 1 : 0
  location = var.region
  name     = google_cloud_run_v2_job.ingesta[0].name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${local.invocador}"
}

# ---------- Suscripciones push con reintentos y dead-letter ----------
locals {
  suscripciones = local.desplegar ? {
    "precios-crudos-a-procesamiento" = { topico = google_pubsub_topic.precios_crudos.id, url = google_cloud_run_v2_service.procesamiento[0].uri, ack = 300 }
    "pronosticos-a-alertas"          = { topico = google_pubsub_topic.pronosticos.id, url = google_cloud_run_v2_service.alertas[0].uri, ack = 120 }
  } : {}
}

resource "google_pubsub_subscription" "push" {
  for_each             = local.suscripciones
  name                 = each.key
  topic                = each.value.topico
  ack_deadline_seconds = each.value.ack

  push_config {
    push_endpoint = each.value.url
    oidc_token {
      service_account_email = local.invocador
    }
  }
  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }
  dead_letter_policy {
    dead_letter_topic     = google_pubsub_topic.dead_letter.id
    max_delivery_attempts = 5
  }
  expiration_policy {
    ttl = ""
  }
}

# El agente de Pub/Sub necesita publicar en dead-letter y confirmar los mensajes fallidos.
resource "google_pubsub_topic_iam_member" "agente_dead_letter" {
  topic  = google_pubsub_topic.dead_letter.name
  role   = "roles/pubsub.publisher"
  member = local.agente_pubsub
}

resource "google_pubsub_subscription_iam_member" "agente_suscriptor" {
  for_each     = local.suscripciones
  subscription = google_pubsub_subscription.push[each.key].name
  role         = "roles/pubsub.subscriber"
  member       = local.agente_pubsub
}

resource "google_service_account_iam_member" "agente_firma_tokens" {
  service_account_id = google_service_account.sa["scheduler"].name
  role               = "roles/iam.serviceAccountTokenCreator"
  member             = local.agente_pubsub
}

# ---------- Disparo diario: 3:30 p. m. y 6:30 p. m. hora de Colombia, lunes a viernes ----------
resource "google_cloud_scheduler_job" "ingesta_diaria" {
  count            = local.desplegar ? 1 : 0
  name             = "ingesta-diaria"
  region           = var.region
  schedule         = "30 15,18 * * 1-5"
  time_zone        = "America/Bogota"
  attempt_deadline = "320s"

  retry_config {
    retry_count = 1
  }
  http_target {
    http_method = "POST"
    uri         = "https://run.googleapis.com/v2/projects/${var.project_id}/locations/${var.region}/jobs/${google_cloud_run_v2_job.ingesta[0].name}:run"
    oauth_token {
      service_account_email = local.invocador
      scope                 = "https://www.googleapis.com/auth/cloud-platform"
    }
  }
  depends_on = [google_cloud_run_v2_job_iam_member.invocador]
}
