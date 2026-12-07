# Container build (optional; Render uses render.yaml without Docker).
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN rm -f stockpulse.db .env
EXPOSE 8000
CMD ["sh", "-c", "python -m app.db.migrate && uvicorn main:app --host 0.0.0.0 --port ${PORT} --proxy-headers"]
