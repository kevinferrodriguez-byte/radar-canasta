# 01 · Despliegue — Proyecto, Terraform con estado remoto y presupuesto

**Resultado:** el repositorio en Cloud Shell, las pruebas en verde, Terraform instalado y la infraestructura base creada (APIs, cuentas de servicio, bucket bronce, datasets, tópicos, Artifact Registry y Firestore), con presupuesto y alertas de gasto.
**Duración:** 45–60 minutos. **Costo:** USD 0 (nada queda encendido).

**Resultados de aprendizaje:**
- Preparar un proyecto de Google Cloud para Terraform con estado remoto y versionado.
- Crear infraestructura declarativa y repetible (`init` → `validate` → `plan` → `apply`).
- Configurar un presupuesto con alertas desde el primer centavo.

---

## Paso 0. Verificación previa

Abre la [consola de Google Cloud](https://console.cloud.google.com), selecciona el proyecto y abre **Cloud Shell** (`>_`). El proyecto debe tener **facturación activa** y tú el rol de **Propietario**.

```bash
gcloud config get-value project          # debe mostrar el ID del proyecto
gcloud billing projects describe $(gcloud config get-value project) --format='value(billingEnabled)'   # True
```

## Paso 1. Traer el código y crear `env.sh`

```bash
git clone https://github.com/kevinferrodriguez-byte/radar-canasta.git ~/radar-canasta
cd ~/radar-canasta

cat > env.sh <<'EOF'
export PROJECT_ID=$(gcloud config get-value project 2>/dev/null)
export REGION=us-central1
export PATH="$HOME/bin:$PATH"
cd ~/radar-canasta
EOF
source env.sh && echo "Proyecto: $PROJECT_ID"
```

> [!TIP]
> Si Cloud Shell se desconecta (40 minutos sin uso), vuelve con `source ~/radar-canasta/env.sh`. El archivo no tiene secretos y está en `.gitignore`.

## Paso 2. Probar el código antes de desplegar

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -q -r requirements.txt flask==3.1.0 requests==2.32.3
python -m pytest -q
```

**Debes ver:** `32 passed`. Las pruebas leen un boletín real del DANE (30 de octubre de 2026) y comprueban 36 productos, 16 mercados, 576 registros y 150 precios «n.d.» convertidos en nulos, además de los servicios y la API con BigQuery reemplazado por dobles.

## Paso 3. Preparar el proyecto para Terraform

```bash
bash scripts/00_preparar_proyecto.sh $PROJECT_ID
```

El script verifica la facturación, activa las APIs mínimas, crea el bucket del estado `gs://<proyecto>-tfstate` (versionado y sin acceso público) y genera `infra/backend.hcl` e `infra/terraform.tfvars` a partir de `terraform.tfvars.example`.

## Paso 4. Instalar Terraform (una sola vez)

Cloud Shell ya no trae Terraform: el comando `terraform` solo imprime instrucciones y **termina sin error**, lo que confunde. Se instala en `~/bin`, que sobrevive entre sesiones:

```bash
TF_VERSION=1.9.8
mkdir -p ~/bin
curl -fsSLo /tmp/terraform.zip https://releases.hashicorp.com/terraform/${TF_VERSION}/terraform_${TF_VERSION}_linux_amd64.zip
unzip -o /tmp/terraform.zip terraform -d ~/bin && rm /tmp/terraform.zip
grep -q 'terraform()' ~/.bashrc || echo 'terraform() { "$HOME/bin/terraform" "$@"; }' >> ~/.bashrc
source ~/.bashrc && terraform version      # Terraform v1.9.8
```

## Paso 5. Crear la infraestructura base

```bash
cd infra
terraform init -backend-config=backend.hcl
terraform validate                       # Success! The configuration is valid.
terraform plan -out tfplan               # revisa: "Plan: N to add, 0 to change, 0 to destroy"
terraform apply tfplan
cd ..
```

En esta etapa la variable `imagen` está vacía, así que **todavía no se crean** los servicios de Cloud Run, el programador ni API Gateway (llegan en los Labs 04 y 05).

| Recurso | Para qué sirve |
| --- | --- |
| APIs del proyecto | Cloud Run, Pub/Sub, BigQuery, Firestore, API Gateway, Secret Manager, Cloud Build, etc. |
| 6 cuentas de servicio `rc-*` | Una por componente con roles mínimos (ADR-11) |
| Bucket `<proyecto>-bronce` | Zona bronce con versionado y ciclo de vida a Nearline (30 días) y Coldline (90 días) |
| Datasets `radar_plata` y `radar_oro` | Tablas particionadas y vistas |
| Tópicos `precios-crudos`, `pronosticos`, `dead-letter` | Mensajería entre componentes |
| Repositorio `radar` en Artifact Registry | Imágenes con limpieza automática (conserva las 3 más recientes) |
| Firestore `(default)` | Caché de la API y resúmenes de alertas |

## Paso 6. Presupuesto con alertas

Con créditos educativos normalmente no administras la cuenta de facturación, así que el presupuesto se crea en la consola:

1. **Facturación → Presupuestos y alertas → Crear presupuesto.**
2. Alcance: solo este proyecto. Monto: **USD 10** al mes.
3. Umbrales: **1 %, 50 %, 90 % y 100 %** del gasto real. Guardar.

> Si sí administras la cuenta, en `infra/terraform.tfvars` pon `crear_presupuesto = true` y `billing_account_id = "XXXXXX-XXXXXX-XXXXXX"`, y repite el `plan` y el `apply`.

## Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| `API ... has not been used in project ... or it is disabled` | Las APIs recién activadas tardan en propagarse. Espera 2 minutos y repite `plan` y `apply`. |
| `Firestore database already exists` | Ya existía. Impórtala: `terraform import google_firestore_database.default "projects/$PROJECT_ID/databases/(default)"` |
| `terraform: command not found` o no hace nada | Falta el Paso 4 o abriste una sesión nueva sin `source ~/.bashrc`. |
| `connection refused` / `cannot assign requested address` | Falla de red de Cloud Shell. Reintenta; si persiste, ⋮ → **Reiniciar**. |

## Evidencias para el documento

1. Final del `terraform apply` con el resumen de recursos y las salidas.
2. **IAM → Cuentas de servicio** con las cuentas `rc-*`.
3. **Cloud Storage → bucket bronce → Ciclo de vida.**
4. El presupuesto creado con sus umbrales.

## Limpieza

Nada de esta etapa genera costo mientras no se use. Para borrar todo al final del proyecto, ver el Despliegue 06 (sección «Limpieza»).

## Conclusión

Con el estado remoto y versionado, cualquier integrante del grupo puede volver a aplicar la infraestructura desde su propio Cloud Shell y obtener exactamente el mismo resultado: ese es el valor de la infraestructura como código frente a la consola.
