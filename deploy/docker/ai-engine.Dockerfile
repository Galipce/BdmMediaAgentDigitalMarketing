# Spec 0021 / ADR 0013: services/ai-engine. Built in CI; the Anthropic key comes only from the
# server's env file and is never baked into the image.
FROM python:3.12-slim
LABEL org.bdm.app=bdm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY services/ai-engine/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --no-create-home app
COPY services/ai-engine/ .
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
USER app
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
