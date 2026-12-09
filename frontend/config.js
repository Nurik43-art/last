// Address of the FastAPI backend.
// Leave empty to auto-detect: http://127.0.0.1:8000 during local development,
// or the same origin when the API serves this site at /app/.
// On Render/Netlify/Vercel, build.sh overwrites this file from the API_BASE_URL env variable.
window.APP_CONFIG = { API_BASE_URL: "" };
