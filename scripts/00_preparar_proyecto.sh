#!/usr/bin/env bash
# Prepara el proyecto para Terraform: activa las APIs mínimas, crea el bucket
# del estado de Terraform y genera infra/backend.hcl e infra/terraform.tfvars.
# Uso: bash scripts/00_preparar_proyecto.sh <PROJECT_ID>
set -euo pipefail

PROJECT_ID="${1:?Uso: bash scripts/00_preparar_proyecto.sh <PROJECT_ID>}"
REGION="us-central1"
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"

echo "==> Proyecto: ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}" >/dev/null

gcloud services enable serviceusage.googleapis.com cloudbilling.googleapis.com

if [[ "$(gcloud billing projects describe "${PROJECT_ID}" --format='value(billingEnabled)')" != "True" ]]; then
  echo "ERROR: el proyecto no tiene facturación activa. Vincúlenlo a una cuenta de facturación (o a los créditos del curso) y vuelvan a ejecutar." >&2
  exit 1
fi

echo "==> Activando APIs mínimas (puede tardar un minuto)"
gcloud services enable cloudresourcemanager.googleapis.com storage.googleapis.com iam.googleapis.com

BUCKET="${PROJECT_ID}-tfstate"
if ! gcloud storage buckets describe "gs://${BUCKET}" >/dev/null 2>&1; then
  echo "==> Creando bucket del estado de Terraform: gs://${BUCKET}"
  gcloud storage buckets create "gs://${BUCKET}" --location="${REGION}" \
    --uniform-bucket-level-access --public-access-prevention
fi
gcloud storage buckets update "gs://${BUCKET}" --versioning >/dev/null

cat > "${RAIZ}/infra/backend.hcl" <<EOF
bucket = "${BUCKET}"
prefix = "radar-canasta"
EOF

if [[ ! -f "${RAIZ}/infra/terraform.tfvars" ]]; then
  sed "s/MI_PROYECTO/${PROJECT_ID}/" "${RAIZ}/infra/terraform.tfvars.example" > "${RAIZ}/infra/terraform.tfvars"
fi

echo "==> Listo. Siguiente paso:"
echo "    cd infra && terraform init -backend-config=backend.hcl && terraform plan"
