# Build a single-host image: Python bot/API + Bifrost in one Wispbyte container.
ARG BIFROST_VERSION=v2.9.1-ubi9
FROM maximhq/bifrost:${BIFROST_VERSION} AS bifrost

FROM alpine/git:2.47.2 AS website
ARG WEBSITE_REF=main
RUN git clone --depth 1 --branch "${WEBSITE_REF}" https://github.com/resheeruu/ashenai-website.git /site

FROM python:3.12-slim
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/ashen.db \
    SINGLE_HOST_MODE=1 \
    BIFROST_BIN=/usr/local/bin/bifrost \
    BIFROST_APP_DIR=/data/bifrost \
    BIFROST_PORT=8080 \
    ASHENAI_SITE_DIR=/app/site

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
COPY --from=bifrost /app/main /usr/local/bin/bifrost
RUN chmod 0555 /usr/local/bin/bifrost

# Bundle the current website, excluding Cloudflare Pages Functions and build metadata.
COPY --from=website /site /tmp/ashenai-website
RUN mkdir -p /app/site \
    && cp -a /tmp/ashenai-website/*.html /app/site/ \
    && cp -a /tmp/ashenai-website/*.css /tmp/ashenai-website/*.js /tmp/ashenai-website/*.svg /app/site/ \
    && cp -a /tmp/ashenai-website/brand /tmp/ashenai-website/images \
              /tmp/ashenai-website/dashboard /tmp/ashenai-website/guides \
              /tmp/ashenai-website/revision /app/site/ \
    && rm -rf /tmp/ashenai-website

# Prepare only Discord-ready emoji from the retained source archive.
COPY website/ashenai-assets.zip /tmp/ashenai-assets.zip
RUN python scripts/extract_discord_assets.py /tmp/ashenai-assets.zip \
    && rm -f /tmp/ashenai-assets.zip

# /data is persistent: it contains the bot SQLite database and Bifrost state/secrets.
VOLUME ["/data"]
EXPOSE 9002
CMD ["python", "main.py"]
