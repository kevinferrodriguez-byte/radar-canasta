# Mensajería entre componentes (ADR-02). Las suscripciones push hacia Cloud Run
# se crean en la Fase 2, cuando existan los servicios.

resource "google_pubsub_topic" "precios_crudos" {
  name       = "precios-crudos"
  depends_on = [google_project_service.apis]
}

resource "google_pubsub_topic" "pronosticos" {
  name       = "pronosticos"
  depends_on = [google_project_service.apis]
}

resource "google_pubsub_topic" "dead_letter" {
  name       = "dead-letter"
  depends_on = [google_project_service.apis]
}

# Guarda 7 días los mensajes que fallaron, para revisarlos y reprocesarlos.
resource "google_pubsub_subscription" "dead_letter_revision" {
  name                       = "dead-letter-revision"
  topic                      = google_pubsub_topic.dead_letter.id
  ack_deadline_seconds       = 60
  message_retention_duration = "604800s"

  expiration_policy {
    ttl = "" # nunca expira
  }
}

resource "google_pubsub_topic_iam_member" "ingesta_publica" {
  topic  = google_pubsub_topic.precios_crudos.name
  role   = "roles/pubsub.publisher"
  member = "serviceAccount:${google_service_account.sa["ingesta"].email}"
}

resource "google_pubsub_topic_iam_member" "procesamiento_publica" {
  topic  = google_pubsub_topic.pronosticos.name
  role   = "roles/pubsub.publisher"
  member = "serviceAccount:${google_service_account.sa["procesamiento"].email}"
}
