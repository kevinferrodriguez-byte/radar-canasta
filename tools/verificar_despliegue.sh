#!/usr/bin/env bash
# Auditoría del despliegue de Radar Canasta. SOLO LECTURA: no crea, modifica ni borra recursos.
#
# Uso (en Cloud Shell, desde la raíz del repositorio):
#   bash tools/verificar_despliegue.sh                 # usa el proyecto activo de gcloud
#   bash tools/verificar_despliegue.sh mi-proyecto     # otro proyecto
#
# Termina con código 0 si todo está bien y 1 si alguna verificación falla.
set -uo pipefail

PROJECT_ID="${1:-${PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}}"
REGION="${REGION:-us-central1}"
FALLAS=0

ok()    { printf '  \033[32m✔\033[0m %s\n' "$1"; }
falla() { printf '  \033[31m✘\033[0m %s\n' "$1"; FALLAS=$((FALLAS + 1)); }
titulo(){ printf '\n\033[1m%s\033[0m\n' "$1"; }

if [[ -z "$PROJECT_ID" ]]; then
  echo "No hay proyecto activo. Ejecuta: gcloud config set project TU_PROYECTO"; exit 1
fi
echo "Proyecto: $PROJECT_ID · Región: $REGION"

titulo "1. Cloud Run: servicios con el 100 % del tráfico en una revisión lista"
for s in api procesamiento alertas; do
  datos=$(gcloud run services describe "$s" --region "$REGION" --project "$PROJECT_ID" --format=json 2>/dev/null)
  if [[ -z "$datos" ]]; then falla "$s: no existe"; continue; fi
  echo "$datos" | python3 -c '
import json, sys
d = json.load(sys.stdin)
listo = any(c.get("type") == "Ready" and c.get("status") == "True" for c in d["status"].get("conditions", []))
trafico = sum(t.get("percent", 0) for t in d["status"].get("traffic", []))
rev = d["status"].get("latestReadyRevisionName", "?")
print(f"{rev}|{listo}|{trafico}")' | {
    IFS='|' read -r rev listo trafico
    if [[ "$listo" == "True" && "$trafico" == "100" ]]; then ok "$s: $rev (lista, 100 % del tráfico)"
    else falla "$s: lista=$listo, tráfico=$trafico %"; fi
  }
done

titulo "2. Cloud Run Job de ingesta y programador"
ultima=$(gcloud run jobs executions list --job ingesta --region "$REGION" --project "$PROJECT_ID" \
  --limit 1 --format='value(name,status.completionTime,status.succeededCount)' 2>/dev/null)
if [[ -n "$ultima" ]]; then ok "ingesta: última ejecución → $ultima"; else falla "ingesta: sin ejecuciones o el job no existe"; fi
estado=$(gcloud scheduler jobs describe ingesta-diaria --location "$REGION" --project "$PROJECT_ID" \
  --format='value(state,schedule,timeZone)' 2>/dev/null)
if [[ "$estado" == ENABLED* ]]; then ok "ingesta-diaria: $estado"; else falla "ingesta-diaria: ${estado:-no existe}"; fi

titulo "3. Pub/Sub: suscripciones push con dead-letter"
for sub in precios-crudos-a-procesamiento pronosticos-a-alertas; do
  dl=$(gcloud pubsub subscriptions describe "$sub" --project "$PROJECT_ID" \
    --format='value(deadLetterPolicy.maxDeliveryAttempts)' 2>/dev/null)
  if [[ -n "$dl" ]]; then ok "$sub: dead-letter tras $dl intentos"; else falla "$sub: sin dead-letter o no existe"; fi
done

titulo "4. Secret Manager"
versiones=$(gcloud secrets versions list telegram-token --project "$PROJECT_ID" --filter='state=ENABLED' \
  --format='value(name)' 2>/dev/null | wc -l)
if [[ "$versiones" -ge 1 ]]; then ok "telegram-token: $versiones versión(es) activa(s) (el valor no se muestra)"
else falla "telegram-token: sin versiones activas"; fi

titulo "5. BigQuery: datos y reentrenamiento mensual"
resumen=$(bq query --project_id "$PROJECT_ID" --use_legacy_sql=false --format=csv --quiet \
  'SELECT (SELECT MAX(fecha) FROM radar_plata.precios_diarios) AS ultimo_boletin,
          (SELECT COUNT(*) FROM radar_plata.precios_mensuales) AS historico,
          (SELECT COUNT(*) FROM radar_oro.pronosticos) AS pronosticos,
          (SELECT COUNT(*) FROM radar_oro.v_alertas_persistentes) AS alertas_sostenidas' 2>/dev/null | tail -1)
if [[ -n "$resumen" && "$resumen" != *rror* ]]; then
  IFS=',' read -r ultimo hist pron alert <<< "$resumen"
  ok "último boletín: $ultimo · histórico: $hist filas · pronósticos: $pron · alertas sostenidas: $alert"
else falla "no se pudieron consultar las tablas de radar_plata y radar_oro"; fi
if bq ls --project_id "$PROJECT_ID" --transfer_config --transfer_location="$REGION" --format=prettyjson 2>/dev/null \
   | grep -q '"reentrenamiento-mensual"'; then ok "consulta programada reentrenamiento-mensual"
else falla "consulta programada reentrenamiento-mensual: no encontrada"; fi

titulo "6. API Gateway"
host=$(gcloud api-gateway gateways list --project "$PROJECT_ID" --format='value(defaultHostname)' 2>/dev/null | head -1)
if [[ -n "$host" ]]; then
  codigo=$(curl -s -o /dev/null -w '%{http_code}' "https://$host/salud")
  if [[ "$codigo" == "200" ]]; then ok "https://$host/salud → HTTP 200"; else falla "https://$host/salud → HTTP $codigo"; fi
  codigo=$(curl -s -o /dev/null -w '%{http_code}' "https://$host/v1/alertas")
  if [[ "$codigo" == "401" ]]; then ok "/v1/alertas sin token → HTTP 401 (la API exige JWT de Firebase)"
  else falla "/v1/alertas sin token → HTTP $codigo (se esperaba 401)"; fi
else falla "no hay gateway desplegado"; fi

titulo "7. Cloud Monitoring"
politicas=$( (gcloud monitoring policies list --project "$PROJECT_ID" --format='value(displayName)' 2>/dev/null \
  || gcloud alpha monitoring policies list --project "$PROJECT_ID" --format='value(displayName)' 2>/dev/null) | grep -c 'Radar Canasta')
if [[ "$politicas" -ge 3 ]]; then ok "$politicas políticas de alerta «Radar Canasta»"; else falla "políticas de alerta encontradas: $politicas (se esperan 3)"; fi

echo
if [[ "$FALLAS" -eq 0 ]]; then echo "Todo en orden."; exit 0
else echo "$FALLAS verificación(es) con problemas."; exit 1; fi
