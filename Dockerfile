FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/ashen.db \
    SINGLE_HOST_MODE=1

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# SINGLE_HOST_MODE requires the bundled public website at startup.
RUN test -f website/index.html \
    && test -f website/dashboard/index.html \
    && test -f website/commands.html

# Extract only Discord-ready emoji from the retained source pack.
COPY website/ashenai-assets.zip /tmp/ashenai-assets.zip
RUN python scripts/extract_discord_assets.py /tmp/ashenai-assets.zip \
    && rm -f /tmp/ashenai-assets.zip

# /data stores persistent SQLite state. Wispbyte stages the website bundle under .ashenai/site
# because its /data mount may be read-only.
VOLUME ["/data"]

EXPOSE 9002
CMD ["python", "main.py"]
