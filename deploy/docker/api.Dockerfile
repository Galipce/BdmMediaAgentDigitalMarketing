# Spec 0021 / ADR 0013: services/api. Built in CI; migrations run with this image
# (`alembic upgrade head`) before a release starts. Secrets come only from the server's env file.
FROM python:3.12-slim
LABEL org.bdm.app=bdm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY services/api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --no-create-home app
COPY services/api/ .
# the release's own compose file and server script (bdm.sh reads them from this image)
COPY deploy/compose.yml deploy/bdm.sh /deploy/
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
