# Renderly API + Celery worker image (regular Python 3.12).
# Blender is NOT installed here — it runs as an isolated subprocess/image
# in later stages (see docs/adr/0002-blender-isolation.md).
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . ./

EXPOSE 8000
# Command is provided by docker-compose.yml (uvicorn for api, celery for worker).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
