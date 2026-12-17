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

# Keep the dashboard protected with its admin credentials, but let inference
# authenticate through the required Bifrost virtual key (x-bf-vk). This is
# needed because AshenAI also sends a provider key in Authorization.
if grep -q '"disable_auth_on_inference"' "$APP_DIR/config.json"; then
  sed -i 's/"disable_auth_on_inference"[[:space:]]*:[[:space:]]*false/"disable_auth_on_inference": true/g' "$APP_DIR/config.json"
else
  sed -i 's/"is_enabled"[[:space:]]*:[[:space:]]*true/"is_enabled": true, "disable_auth_on_inference": true/' "$APP_DIR/config.json"
fi

chmod 0600 "$APP_DIR/config.json"

exec /app/main \
  -app-dir "$APP_DIR" \
  -port "$APP_PORT" \
  -host "$APP_HOST" \
  -log-level "$LOG_LEVEL" \
  -log-style "$LOG_STYLE"
