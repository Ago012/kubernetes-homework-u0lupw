FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    APP_MODE=server \
    APP_VERSION=1.0

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

EXPOSE 5000

CMD ["sh", "-c", "if [ \"$APP_MODE\" = \"load-generator\" ]; then exec python app.py; else exec gunicorn --workers 2 --threads 4 --bind 0.0.0.0:5000 --timeout 30 --access-logfile - app:app; fi"]
