# Container build for Hugging Face Spaces or any container host (Render uses render.yaml without Docker).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
# Hugging Face Spaces run the container as uid 1000; the app writes its SQLite file, the synced NSE
# calendar and derived IPO data under /app, so that user must own it.
RUN useradd -m -u 1000 app
WORKDIR /app
COPY --chown=app:app requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=app:app . .
RUN rm -f stockpulse.db .env
USER app
EXPOSE 8000
CMD ["sh", "-c", "python -m app.db.migrate && uvicorn main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
