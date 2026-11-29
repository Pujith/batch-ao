FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt ./
# Organizer-provided mirror: sandbox IPs time out against pypi.org.
ARG ROAD_QI_PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
RUN python -m pip install --no-cache-dir \
    --index-url "${ROAD_QI_PIP_INDEX_URL}" --timeout 60 --retries 3 \
    -r requirements.txt
COPY schemas ./schemas
COPY config ./config
COPY core ./core
COPY adapters ./adapters
COPY sim ./sim
USER 10001:10001
CMD ["python", "-m", "adapters.condense.app"]
