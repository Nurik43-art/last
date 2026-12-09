#!/usr/bin/env sh
# Build step for static hosting (Render static site, Netlify, Vercel):
# writes config.js so the frontend knows where the deployed API lives.
set -eu
API_BASE_URL="${API_BASE_URL:-}"
API_BASE_URL="${API_BASE_URL%/}"
printf 'window.APP_CONFIG = { API_BASE_URL: "%s" };\n' "$API_BASE_URL" > config.js
echo "config.js -> API_BASE_URL=${API_BASE_URL:-<same origin>}"
