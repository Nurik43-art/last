#!/usr/bin/env sh
# Production entrypoint (Render, Docker, Railway): migrate, optionally seed, serve.
set -eu

echo "Applying database migrations (alembic upgrade head)..."
alembic upgrade head

if [ "${SEED_DEMO_DATA:-false}" = "true" ]; then
  echo "Seeding demo accounts..."
  python -m scripts.seed
fi

exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips="*"
