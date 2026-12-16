FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/ashen.db

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The database must live on a persistent volume. The image itself is immutable:
# deploy a newly built image to update code rather than pulling source at startup.
VOLUME ["/data"]

CMD ["python", "main.py"]
