# Repositorio de imágenes con limpieza automática (ADR-10).
resource "google_artifact_registry_repository" "radar" {
  location               = var.region
  repository_id          = "radar"
  description            = "Imágenes de los componentes de Radar Canasta"
  format                 = "DOCKER"
  cleanup_policy_dry_run = false

  cleanup_policies {
    id     = "conservar-recientes"
    action = "KEEP"
    most_recent_versions {
      keep_count = 3
    }
  }

  cleanup_policies {
    id     = "borrar-antiguas"
    action = "DELETE"
    condition {
      older_than = "1209600s" # 14 días
    }
  }

  depends_on = [google_project_service.apis]
}

# Firestore: capa de servicio y caché (ADR-05). Solo la base "(default)"
# tiene capa gratuita.
resource "google_firestore_database" "default" {
  name            = "(default)"
  location_id     = var.region
  type            = "FIRESTORE_NATIVE"
  deletion_policy = "DELETE"
  depends_on      = [google_project_service.apis]
}

# Presupuesto con alertas desde el primer centavo (ADR-12). Opcional porque
# exige permisos sobre la cuenta de facturación.
resource "google_billing_budget" "presupuesto" {
  count           = var.crear_presupuesto ? 1 : 0
  billing_account = var.billing_account_id
  display_name    = "Radar Canasta"

  budget_filter {
    projects = ["projects/${data.google_project.this.number}"]
  }

  amount {
    specified_amount {
      currency_code = var.moneda
      units         = tostring(var.presupuesto)
    }
  }

  dynamic "threshold_rules" {
    for_each = [0.01, 0.5, 0.9, 1.0]
    content {
      threshold_percent = threshold_rules.value
    }
  }

  depends_on = [google_project_service.apis]
}
