FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/ashen.db

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Extract only Discord application emoji from the retained source pack.
COPY website/ashenai-assets.zip /tmp/ashenai-assets.zip
RUN python scripts/extract_discord_assets.py /tmp/ashenai-assets.zip \
    && rm -f /tmp/ashenai-assets.zip

# The database must live on a persistent volume. The image itself is immutable:
# deploy a newly built image to update code rather than pulling source at startup.
VOLUME ["/data"]

CMD ["python", "main.py"]
