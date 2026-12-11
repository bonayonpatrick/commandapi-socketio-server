FROM python:3.14-slim

# One worker is required: Socket.IO sessions are kept in-process, so multiple workers break connections.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=10000 WEB_CONCURRENCY=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home appuser
COPY --chown=appuser:appuser . .
# The app writes uploads here, so appuser must own it.
RUN mkdir -p /app/uploads && chown appuser:appuser /app/uploads
USER appuser

CMD ["sh", "-c", "exec gunicorn --worker-class gthread --threads 100 --bind 0.0.0.0:$PORT server:app"]
