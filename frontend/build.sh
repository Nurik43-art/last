#!/usr/bin/env sh
# Build step for static hosting (Render static site, Netlify, Vercel):
# writes config.js so the frontend knows where the deployed API lives.
set -eu
API_BASE_URL="${API_BASE_URL:-}"
API_BASE_URL="${API_BASE_URL%/}"
if [ -n "${RENDER_EXTERNAL_URL:-}" ] && [ "$API_BASE_URL" = "${RENDER_EXTERNAL_URL%/}" ]; then
  echo "ERROR: API_BASE_URL is this website's own address ($API_BASE_URL)." >&2
  echo "Set it to the URL of the campus-share-api service instead." >&2
  exit 1
fi
printf 'window.APP_CONFIG = { API_BASE_URL: "%s" };\n' "$API_BASE_URL" > config.js
echo "config.js -> API_BASE_URL=${API_BASE_URL:-<same origin>}"
