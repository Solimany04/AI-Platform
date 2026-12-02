# The Django core as a container image. docker compose uses it for the
# Celery worker and beat (D-31), and for the full local stack.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first: this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Static files for the admin and the API docs page. The values are
# placeholders: collectstatic needs settings to load, not a database.
RUN DJANGO_SECRET_KEY=build-only DATABASE_URL=postgres://build@localhost/build \
    python manage.py collectstatic --noinput

# Do not run as root inside the container.
RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8000
# One process can use one CPU core. Uvicorn starts WEB_CONCURRENCY processes
# on the same port; the channel layer in Redis lets a job submitted to one
# process wake a PC worker connected to another. Channels has no lifespan
# events, so they are off.
ENV WEB_CONCURRENCY=1
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--lifespan", "off"]
