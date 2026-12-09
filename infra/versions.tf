terraform {
  required_version = ">= 1.5"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
    google-beta = { # API Gateway solo existe en el proveedor beta
      source  = "hashicorp/google-beta"
      version = "~> 6.0"
    }
  }

  # El bucket del estado se pasa en `terraform init -backend-config=backend.hcl`
  # (lo genera scripts/00_preparar_proyecto.sh). GCS bloquea el estado solo.
  backend "gcs" {}
}

provider "google" {
  project = var.project_id
  region  = var.region

  # Necesario para APIs como billingbudgets cuando se usan credenciales de usuario (Cloud Shell).
  user_project_override = true
  billing_project       = var.project_id
}

provider "google-beta" {
  project               = var.project_id
  region                = var.region
  user_project_override = true
  billing_project       = var.project_id
}

data "google_project" "this" {}
