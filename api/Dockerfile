# BFF image (UNTESTED: Docker was not available when this was written).
# Build with the REPOSITORY ROOT as context:  docker build -f api/Dockerfile -t batch-ao-bff .
# The root .dockerignore is an allow-list for the Condense worker image, so api/Dockerfile.dockerignore
# (used automatically by BuildKit for this Dockerfile) replaces it for this build.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./requirements-root.txt
COPY api/requirements.txt ./requirements-api.txt
RUN pip install --no-cache-dir -r requirements-root.txt -r requirements-api.txt
COPY schemas ./schemas
COPY config ./config
COPY core ./core
COPY adapters ./adapters
COPY api ./api
# Demo-only truth file for the truth-versus-detected view (the BFF is not the pipeline; Condense never reads it).
COPY sim/scenarios ./sim/scenarios
USER 10001:10001
# Kafka settings, topics and BFF_CORS_ORIGINS come from the host's environment, never from the image.
ENV BFF_SOURCE=kafka PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
