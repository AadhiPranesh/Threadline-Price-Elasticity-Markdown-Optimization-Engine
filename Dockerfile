# One image for both the API (default) and the dashboard.
FROM python:3.13-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY api/requirements.txt requirements-api.txt
COPY dashboard/requirements.txt requirements-dashboard.txt
RUN pip install --no-cache-dir -r requirements-api.txt -r requirements-dashboard.txt

COPY api api
COPY dashboard dashboard
COPY web web

RUN useradd --create-home app
USER app

EXPOSE 8000 8501
# Hosting services set PORT; locally the API uses 8000.
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
