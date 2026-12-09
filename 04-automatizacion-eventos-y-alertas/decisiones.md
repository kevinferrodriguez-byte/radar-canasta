# 04 · Decisiones — Automatización por eventos y alertas

> **Objetivo del módulo:** que el sistema trabaje solo: descargar el boletín cuando el DANE lo publica, cargarlo, compararlo con el pronóstico y avisar en Telegram, sin perder lotes ni repetir mensajes, y sin servidores encendidos esperando.

## 1. La cadena diaria

```mermaid
sequenceDiagram
  participant SCH as Cloud Scheduler
  participant J as Job ingesta
  participant GCS as Cloud Storage (bronce)
  participant T1 as Pub/Sub precios-crudos
  participant P as procesamiento
  participant BQ as BigQuery
  participant T2 as Pub/Sub pronosticos
  participant A as alertas
  participant TG as Telegram
  participant FS as Firestore
  SCH->>J: lun–vie 3:30 y 6:30 p. m. (OAuth rc-scheduler)
  J->>GCS: anex-SIPSADiario-DDmesAAAA.xlsx (si es nuevo)
  J->>T1: {"fecha", "ruta"}
  T1->>P: push con token OIDC
  P->>BQ: MERGE precios_diarios
  P->>T2: {"fecha", "filas"}
  T2->>A: push con token OIDC
  A->>BQ: v_alertas_persistentes
  A->>FS: ¿ya se envió esta fecha?
  A->>TG: resumen HTML
  A->>FS: alertas/{fecha} y resumen/ultimo
```

**Medido en la nube (7 de diciembre de 2026):** descarga 11:02:27 → 504 filas cargadas 11:02:39 (12 s) → resumen publicado 11:03:47: **80 segundos de punta a punta** (meta: < 5 min).

## 2. Componentes y responsabilidades

| Componente | Tipo | Disparo | Hace | Cuenta de servicio |
| --- | --- | --- | --- | --- |
| `ingesta` | **Cloud Run Job** | Cloud Scheduler `30 15,18 * * 1-5` (America/Bogota) | Revisa los últimos 4 días hábiles; descarga solo lo que no esté en bronce; publica en `precios-crudos` | `rc-ingesta` |
| `procesamiento` | Servicio de Cloud Run | Push de `precios-crudos` | Lee, valida, MERGE; publica en `pronosticos` | `rc-procesamiento` |
| `alertas` | Servicio de Cloud Run | Push de `pronosticos` | Alertas sostenidas → Telegram y Firestore | `rc-alertas` |

**¿Por qué un Job para la ingesta?** Un Job corre, termina y no cobra mientras espera. Si el DANE no ha publicado (o es festivo), termina sin hacer nada; la segunda ejecución de las 6:30 p. m. recoge los boletines que se publicaron tarde.

**Una sola imagen (ADR-15).** Los cuatro componentes usan la misma imagen; Terraform cambia el comando: `python -m servicios.ingesta` para el Job y `gunicorn ... servicios.procesamiento:app` o `servicios.alertas:app` para los servicios.

## 3. Pub/Sub: entrega al menos una vez, sin perder lotes

| Configuración | Valor | Por qué |
| --- | --- | --- |
| Suscripciones | `precios-crudos-a-procesamiento` (ack 300 s) y `pronosticos-a-alertas` (ack 120 s) | Push directo al servicio, con token **OIDC** de `rc-scheduler`: los servicios no son públicos |
| Reintentos | Backoff exponencial de 10 s a 600 s | Absorbe fallas transitorias de BigQuery o de Telegram |
| Dead-letter | Tópico `dead-letter` tras **5 intentos**, con la suscripción `dead-letter-revision` | Ningún lote se pierde; queda para revisión y dispara una alerta de monitoreo |

Como un mensaje puede llegar más de una vez, **cada consumidor es idempotente**: la ingesta omite fechas ya guardadas, el procesamiento hace MERGE y alertas revisa en Firestore (`alertas/{fecha}`) si ya envió el resumen de ese boletín.

## 4. De «precio fuera de rango» a «alerta sostenida» (ADR-14)

`radar_oro.v_alertas` compara cada precio del boletín con el rango esperado del mes (Decisiones 03): **normal**, **alza atípica**, **baja atípica** o **sin pronóstico**. Con datos de noviembre y diciembre: 63 % normal, 11 % por encima, 8 % por debajo y 18 % sin pronóstico. Es decir, el **23 %** de los precios con pronóstico quedaba fuera: el rango se calibró con promedios mensuales y los precios diarios varían más. Enviar cada uno sería ruido.

`radar_oro.v_alertas_persistentes` exige **persistencia**:

- fuera del rango en **≥ 3 de los últimos 5 boletines** del producto en ese mercado;
- en la **dirección dominante** (si un producto sube en unos boletines y baja en otros, solo cuenta la que predomina);
- y el mensaje agrupa por producto, con **≥ 2 mercados** (`MIN_MERCADOS`).

Resultado: **99 de 505** combinaciones producto–mercado en alerta (44 en alza, 55 en baja), resumidas en un mensaje de 10 a 15 productos. Ejemplo del 7 de diciembre: guayaba +30 % en 9 mercados, ahuyama +62 % en 8, habichuela −44 % en 18.

## 5. Telegram y Secret Manager

- **Bot API sobre HTTPS** (ADR-13): gratis y llega como notificación al celular del grupo «Radar Canasta».
- El mensaje es HTML: productos en alza y en baja, desviación, número de mercados, ciudades y la marca «propuesta IVA».
- El **token del bot** vive solo en Secret Manager (`telegram-token`); Cloud Run lo inyecta como variable de entorno al arrancar. Nunca está en el código, en Terraform ni en Git.

## 6. Observabilidad del flujo

Cada componente escribe **un registro JSON por evento** con `componente`, `estado`, `fecha` y `filas` o `alertas`. Así se sigue un boletín de punta a punta con un solo filtro:

```bash
gcloud logging read 'jsonPayload.componente:*' --freshness=1h
```

## 7. Costos

Cloud Scheduler incluye 3 trabajos gratis por cuenta; Pub/Sub, 10 GiB al mes; Cloud Run, 2 millones de solicitudes y 180.000 vCPU-s. Diez ejecuciones del Job a la semana de menos de un minuto quedan muy por debajo de esos límites.

![Resumen de alertas en el grupo de Telegram](../docs/img/telegram.png)

## Referencias

- Google Cloud. *Cloud Run jobs.* https://cloud.google.com/run/docs/create-jobs
- Google Cloud. *Pub/Sub push subscriptions y dead-letter topics.* https://cloud.google.com/pubsub/docs/handling-failures
- Google Cloud. *Cloud Scheduler.* https://cloud.google.com/scheduler/docs
- Telegram. *Bot API.* https://core.telegram.org/bots/api
