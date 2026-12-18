FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN groupadd -g 10001 faiqm-reporting && groupadd -r faimqs && useradd -r -g faimqs -G faiqm-reporting faimqs && \
    mkdir -p /run/faimqs && touch /run/faimqs/.keep && chown -R faimqs:faimqs /run/faimqs
COPY app ./app
COPY migrate_sqlite_to_postgres.py rename_sqi_demo.py seed_sqi_demo.py ./
COPY sql ./sql
USER faimqs
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
