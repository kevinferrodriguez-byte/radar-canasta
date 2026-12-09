# 04 · Despliegue — Secreto del bot, imagen, servicios en Cloud Run y cadena de punta a punta

**Resultado:** el bot de Telegram en un grupo, su token en Secret Manager, la imagen en Artifact Registry y los componentes `ingesta`, `procesamiento` y `alertas` desplegados con Terraform, el programador activo y un boletín recorriendo toda la cadena hasta el grupo de Telegram.
**Duración:** 60–75 minutos. **Costo:** USD 0 (todo escala a cero; Cloud Build y Artifact Registry dentro de la capa gratuita).

**Resultados de aprendizaje:**
- Guardar un secreto sin que aparezca en pantalla, en el historial ni en el código.
- Construir una imagen con Cloud Build y desplegarla con Terraform.
- Seguir un evento de punta a punta con registros estructurados.

---

## Paso 0. Variables

```bash
source ~/radar-canasta/env.sh
```

## Paso 1. Crear el bot y el grupo de Telegram

1. En Telegram abre **@BotFather** → `/newbot` → nombre y usuario del bot (debe terminar en `bot`). Copia el **token** que te entrega. No lo compartas ni lo pegues en un chat.
2. Crea un grupo (por ejemplo «Radar Canasta») y agrega el bot como miembro.
3. En el grupo escribe `/start@<usuario_del_bot>` para que el bot vea el chat.

## Paso 2. Guardar el token en Secret Manager

El comando `read -s` pide el token sin mostrarlo. **Pégalo solo, en una línea aparte**, no dentro de un bloque con más comandos:

```bash
read -s TOKEN
```

Luego valida el formato y guárdalo:

```bash
[[ "$TOKEN" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] && echo "Formato correcto" || echo "Formato inválido: repite el read"
printf '%s' "$TOKEN" | gcloud secrets versions add telegram-token --data-file=-
```

## Paso 3. Obtener el ID del chat del grupo

```bash
curl -s "https://api.telegram.org/bot$TOKEN/getUpdates" \
  | python3 -c 'import json,sys; [print(u["message"]["chat"]["id"], u["message"]["chat"].get("title")) for u in json.load(sys.stdin)["result"] if "message" in u]'
unset TOKEN
```

**Debes ver** un número negativo (por ejemplo `-5xxxxxxxxx Radar Canasta`): es el `telegram_chat_id`. Si no sale nada, vuelve a escribir `/start@<usuario_del_bot>` en el grupo y repite.

## Paso 4. Construir la imagen con Cloud Build

`docker push` desde Cloud Shell falla con frecuencia; Cloud Build construye en la nube:

```bash
gcloud builds submit --tag $REGION-docker.pkg.dev/$PROJECT_ID/radar/app:v1 .
```

**Debes ver** `STATUS: SUCCESS` y la imagen en **Artifact Registry → radar → app**. `.gcloudignore` evita subir `.venv`, `infra/` y los datos.

## Paso 5. Desplegar los servicios con Terraform

Edita `infra/terraform.tfvars` (no se sube a Git) y agrega:

```hcl
imagen              = "us-central1-docker.pkg.dev/TU_PROYECTO/radar/app:v1"
telegram_habilitado = true
telegram_chat_id    = "-5xxxxxxxxx"
```

```bash
cd infra && terraform plan -out tfplan && terraform apply tfplan && cd ..
```

Ahora se crean el Job `ingesta`, los servicios `procesamiento` y `alertas`, las suscripciones push con dead-letter, el programador `ingesta-diaria` y los permisos de invocación.

```bash
gcloud run services list --region $REGION
gcloud scheduler jobs list --location $REGION
```

## Paso 6. Ejecutar la cadena completa

Para forzar una descarga real, borra de bronce el último boletín y ejecuta el Job (en un día hábil, después de las 3 p. m., cuando el DANE ya publicó):

```bash
FECHA=$(bq query --use_legacy_sql=false --format=csv --quiet 'SELECT MAX(fecha) FROM radar_plata.precios_diarios' | tail -1)
gcloud storage rm "gs://$PROJECT_ID-bronce/sipsa/diario/${FECHA:0:4}/$FECHA.xlsx"
gcloud run jobs execute ingesta --region $REGION --wait
```

Sigue el boletín por los registros:

```bash
sleep 90
gcloud logging read 'jsonPayload.componente:*' --freshness=10m --limit=20 \
  --format='table(timestamp, jsonPayload.componente, jsonPayload.estado, jsonPayload.fecha, jsonPayload.filas, jsonPayload.alertas)'
```

**Debes ver** la ingesta con `estado = descargado`, el procesamiento con la fecha y las filas cargadas, y alertas con el número de alertas y `enviado = true`; y el resumen en el grupo de Telegram. Si el resumen de esa fecha ya se había enviado, el servicio responde `ya_enviado` (deduplicación en Firestore).

Para reenviar solo el resumen de alertas:

```bash
gcloud pubsub topics publish pronosticos --message='{"origen":"prueba manual"}'
```

## Paso 7. Revisar las alertas en BigQuery

```bash
bq query --use_legacy_sql=false \
  'SELECT alerta, COUNT(*) AS combinaciones FROM radar_oro.v_alertas_persistentes GROUP BY alerta'
```

## Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| Telegram responde `Not Found` | El token guardado no es el correcto (al pegar un bloque, `read -s` capturó otra línea). Repite el Paso 2 con el `read -s` solo y desactiva la versión anterior: `gcloud secrets versions disable 1 --secret telegram-token`. |
| `getUpdates` no muestra el grupo | El bot no ha visto mensajes. Escribe `/start@<usuario_del_bot>` en el grupo. Si el grupo se convirtió en supergrupo, el ID cambia (empieza por `-100`). |
| El Job termina en segundos sin descargar | Ese día no hay boletín (fin de semana, festivo o aún no publicado) o ya estaba en bronce. Es el comportamiento esperado. |
| Mensajes en `dead-letter-revision` | Un servicio falló 5 veces. Lee el error con `gcloud logging read 'severity>=ERROR' --freshness=1h` y vuelve a publicar el mensaje cuando esté corregido. |
| `PERMISSION_DENIED` del agente de Pub/Sub | Las políticas IAM tardan ~2 minutos en propagarse. Espera y repite `terraform apply`. |

## Evidencias para el documento

1. El resumen de alertas en el grupo de Telegram.
2. Los registros de la cadena (Paso 6) con las horas de cada etapa.
3. **Pub/Sub → Suscripciones** con la política de dead-letter.
4. **Secret Manager → telegram-token** (sin mostrar el valor).

## Limpieza

Los servicios escalan a cero solos. Para pausar las alertas sin borrar nada: `gcloud scheduler jobs pause ingesta-diaria --location $REGION`.

## Conclusión

Desacoplar con eventos e idempotencia hace que el sistema se recupere solo: un reintento no duplica datos ni mensajes, y un fallo persistente queda guardado en dead-letter en lugar de perderse.
