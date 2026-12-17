#!/bin/sh
set -eu

: "${APP_DIR:=/app/data}"
: "${APP_HOST:=0.0.0.0}"
: "${APP_PORT:=10000}"
: "${LOG_LEVEL:=info}"
: "${LOG_STYLE:=json}"

mkdir -p "$APP_DIR"

if [ -z "${BIFROST_CONFIG_B64:-}" ]; then
  echo "BIFROST_CONFIG_B64 is required" >&2
  exit 1
fi

printf '%s' "$BIFROST_CONFIG_B64" | base64 -d > "$APP_DIR/config.json"
chmod 0600 "$APP_DIR/config.json"

exec /app/main \
  -app-dir "$APP_DIR" \
  -port "$APP_PORT" \
  -host "$APP_HOST" \
  -log-level "$LOG_LEVEL" \
  -log-style "$LOG_STYLE"
