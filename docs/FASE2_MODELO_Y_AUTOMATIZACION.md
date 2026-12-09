# Fase 2 — Modelo de pronóstico y automatización

**Estado al 8 dic 2026:** completa y funcionando de punta a punta. El boletín diario del DANE se descarga solo, se carga en BigQuery, se compara contra el pronóstico y las alertas llegan al grupo de Telegram «Radar Canasta» (@radar_canasta_uao_bot).

---

## 1. Datos

| Tabla / vista | Contenido |
| --- | --- |
| `radar_plata.precios_mensuales` | Histórico SIPSA 2013–oct 2026: 767.541 precios promedio mensuales, ~350 productos, ~80 mercados (10 archivos del DANE). |
| `radar_plata.precios_diarios` | Boletines diarios desde nov 2026 (36 productos × 11–16 mercados por día). |
| `radar_plata.equivalencias_productos` | 13 nombres del boletín que en el histórico van por variedad (p. ej. Tomate → Tomate chonto, Papa negra → Papa parda pastusa). |
| `radar_plata.equivalencias_mercados` | 8 mercados con nombre corto en el boletín (p. ej. «Medellín, CMA» → «Medellín, Central Mayorista de Antioquia»). |
| `radar_oro.v_serie_mensual` | Los 36 productos del boletín con su historia completa (166 meses). |
| `radar_oro.serie_entrenamiento` | 873 series producto × mercado con ≥ 120 meses y datos recientes (139.740 filas). |

**Hallazgos de calidad de datos:**
- Los archivos 2013–2019 llaman «Fuente» a la columna que desde 2020 es «Mercado».
- El café instantáneo supera $260.000/kg: el tope de validación del histórico es $1.000.000/kg.
- El boletín del 11 nov 2026 trae la fecha mal escrita («11 denoviembre de 2026»); el lector la tolera.
- Desplome real de precios oct 2025 → ene 2026: zanahoria de ~$3.000 a ~$1.100–1.500/kg en todo el país; cebolla cabezona blanca de ~$2.000–2.400 a ~$1.000–1.500.

## 2. Modelo (BigQuery ML, ARIMA_PLUS)

Una serie por producto y mercado, frecuencia mensual, `auto_arima`. Entrenamiento: 23 s.

**Evaluación honesta:** entrenado hasta oct 2025, pronóstico de nov 2025 a oct 2026, comparado con dos líneas base.

| Horizonte | ARIMA_PLUS | Repetir último precio | Mismo mes año anterior |
| --- | --- | --- | --- |
| 1 mes | **15,0 %** | 19,9 % | 20,8 % |
| 2 meses | **17,9 %** | 29,3 % | 19,9 % |
| 3 meses | **20,3 %** | 29,9 % | 22,6 % |

- MAPE medio; ARIMA gana en los 12 horizontes.
- Error típico (mediana, h ≤ 3): **11,7 %** frente a 15,2 % del método ingenuo; ARIMA acierta más en el 59 % de los casos.
- Por producto gana en 22 de 36 (empata en Banano). Las mayores ganancias están en los más volátiles: Limón Tahití 31 % vs 110 %, Mango Tommy 21 % vs 96 %, Papa criolla 25 % vs 54 %.

**Calibración del rango esperado:** el intervalo «al 90 %» solo cubría el 72 % de los precios reales. Con `confidence_level = 0.99` la cobertura real es **89,5 %**: ese es el nivel que usan las alertas.

**Modelo final:** `radar_oro.arima_precios`, entrenado con toda la historia; pronóstico de nov 2026 a ene 2027 en `radar_oro.pronosticos`.

## 3. Alertas

- `radar_oro.v_alertas`: precio de cada boletín frente al rango esperado del mes → normal / alza atípica / baja atípica / sin pronóstico. De los precios con pronóstico, el 23 % sale atípico, porque los precios diarios varían más que el promedio mensual con que se calibró el rango.
- `radar_oro.v_alertas_persistentes`: alerta **sostenida** = fuera de rango en ≥ 3 de los últimos 5 boletines del producto en ese mercado. Hay 99 de 505 combinaciones (44 en alza, 55 en baja).
- El mensaje de Telegram agrupa por producto (mínimo 2 mercados) y marca los productos de la propuesta del IVA. Primer mensaje enviado el 8 dic 2026: guayaba +30 % en 9 mercados, ahuyama +62 % en 8 mercados, habichuela −44 % en 18 mercados, entre otros.

## 4. Automatización en Google Cloud

```
Cloud Scheduler «ingesta-diaria» (lun–vie 3:30 y 6:30 p. m., America/Bogota)
  → Cloud Run Job «ingesta»: descarga anex-SIPSADiario-DDmesAAAA.xlsx → gs://<proyecto>-bronce
  → Pub/Sub «precios-crudos» → Cloud Run «procesamiento»: valida y hace MERGE en precios_diarios
  → Pub/Sub «pronosticos»   → Cloud Run «alertas»: consulta alertas → Telegram + Firestore
  (cada suscripción: reintentos de 10 s a 10 min y dead-letter tras 5 intentos)
```

- **Patrón de URL del DANE:** `https://www.dane.gov.co/files/operaciones/SIPSA/anex-SIPSADiario-{DD}{mes}{AAAA}.xlsx` (día con dos dígitos; solo días hábiles, sin festivos).
- **Idempotencia:** la ingesta revisa los últimos 4 días y omite los que ya están en bronce; el MERGE no duplica; Firestore evita reenviar el resumen del mismo día.
- **Seguridad:** una cuenta de servicio por componente; servicios no públicos (solo `rc-scheduler` invoca); token del bot en Secret Manager (`telegram-token`).
- **Imagen:** una sola imagen `us-central1-docker.pkg.dev/<proyecto>/radar/app:v1`, construida con Cloud Build.

## 5. Comandos útiles

```bash
# Ejecutar la ingesta a mano y ver la cadena completa
gcloud run jobs execute ingesta --region us-central1 --wait
gcloud logging read 'jsonPayload.componente:*' --freshness=10m --limit=10 \
  --format='table(timestamp, jsonPayload.componente, jsonPayload.estado, jsonPayload.fecha, jsonPayload.filas, jsonPayload.alertas)'

# Reenviar el resumen de alertas
gcloud pubsub topics publish pronosticos --message='{"origen":"prueba manual"}'

# Nueva versión de la imagen
gcloud builds submit --tag us-central1-docker.pkg.dev/$PROJECT_ID/radar/app:v2 .
```

## 6. Problemas encontrados en Cloud Shell y su solución

- **Terraform «desaparece» al abrir otra sesión:** Cloud Shell trae un `terraform` falso que solo imprime instrucciones y termina sin error. Solución: una función en `~/.bashrc` → `terraform() { "$HOME/bin/terraform" "$@"; }`.
- **`connection refused` / `cannot assign requested address`:** fallas de red de la máquina de Cloud Shell. Se reintenta; si persiste, ⋮ → Reiniciar.
- **`docker push` fallaba siempre:** se construye con Cloud Build (`gcloud builds submit`), con `.gcloudignore` para no subir `.venv` ni datos.
- **Token de Telegram inválido («Not Found»):** al pegar un bloque de varias líneas, `read -s` guardó otro texto. Se pega el `read` en una línea aparte y se valida el formato antes de guardarlo.

## 7. Pendiente

- Mejora ya escrita para la próxima imagen: si un producto sube en unos mercados y baja en otros (p. ej. chócolo), reportar solo la dirección dominante.
- Reentrenamiento mensual del modelo cuando el DANE publique un nuevo mes del histórico.
- API de consulta (API Gateway + Firebase Auth), despliegue canario con Cloud Build, tablero Looker Studio «Canasta IVA», monitoreo, prueba de carga y costos.
