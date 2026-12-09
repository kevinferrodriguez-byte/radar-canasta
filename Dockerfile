# Una sola imagen para los tres componentes; cada uno cambia el comando.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY servicios/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY radar_canasta radar_canasta
COPY servicios servicios
USER 1000
CMD exec gunicorn --bind :${PORT:-8080} --workers 1 --threads 4 --timeout 300 servicios.procesamiento:app
