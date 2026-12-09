# Radar Canasta

Alertas tempranas de precios de alimentos con datos del SIPSA (DANE) en Google Cloud.
Proyecto final de Computación en la Nube · Maestría en IA y Ciencia de Datos · UAO.

## Estructura

| Carpeta | Contenido |
| --- | --- |
| `radar_canasta/` | Código Python compartido: parser del anexo diario del SIPSA y carga a BigQuery |
| `scripts/` | Preparación del proyecto y carga manual de boletines |
| `infra/` | Terraform: APIs, cuentas de servicio, Cloud Storage, BigQuery, Pub/Sub, Artifact Registry, Firestore y presupuesto |
| `data/` | Catálogo de los 36 productos y su grupo frente a la propuesta de IVA |
| `tests/` | Pruebas con un boletín real (30 de octubre de 2026) |
| `docs/` | Guías paso a paso para Cloud Shell, una por fase |

## Avance

- [x] **Fase 1 — Base:** proyecto, IAM, zona bronce, BigQuery (plata y oro), Pub/Sub, Artifact Registry, Firestore, parser y carga de un boletín. Ver `docs/FASE1_CLOUD_SHELL.md`.
- [ ] **Fase 2 — Flujo diario:** ingesta automática, procesamiento, modelo ARIMA_PLUS, API Gateway y alertas.
- [ ] **Fase 3 — Consumo y operación:** página web, tablero «Canasta IVA» y monitoreo.
- [ ] **Fase 4 — Validación:** pruebas de carga, verificación de metas y costos.

## Pruebas locales

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
```
