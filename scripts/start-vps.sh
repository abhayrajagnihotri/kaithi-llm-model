#!/usr/bin/env bash
# Start ALL Kaithi services in parallel with one Docker command.
# Usage:  ./scripts/start-vps.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

# Detect public IP for .env hints (best effort)
PUBLIC_IP="$(curl -sf --max-time 2 ifconfig.me 2>/dev/null || curl -sf --max-time 2 icanhazip.com 2>/dev/null || true)"

# Stop host-level Next.js if it was used before (avoid port 3000 conflict)
systemctl stop kaithi-web.service 2>/dev/null || true

echo "→ Building and starting postgres, redis, api, worker, beat, frontend..."
$DC up -d --build postgres redis api worker beat frontend

echo "→ Running Python database migrations (datasets table)..."
$DC exec -T api alembic -c /app/alembic.ini upgrade head 2>/dev/null || \
  echo "  (Alembic skipped — API may still be starting; retry: $DC exec api alembic -c /app/alembic.ini upgrade head)"

echo "→ Waiting for frontend (runs Prisma migrations for users table on startup)..."
for i in $(seq 1 60); do
  if curl -sf http://127.0.0.1:3000/ >/dev/null 2>&1; then
    echo "  Frontend ready"
    break
  fi
  sleep 3
done

echo "→ Waiting for API..."
for i in $(seq 1 40); do
  if curl -sf http://127.0.0.1:8000/health >/dev/null 2>&1; then
    echo "  API ready"
    break
  fi
  sleep 3
done

echo ""
$DC ps
echo ""

APP_URL="${NEXT_PUBLIC_APP_URL:-}"
if [ -z "$APP_URL" ] && [ -f .env ]; then
  APP_URL="$(grep -E '^NEXT_PUBLIC_APP_URL=' .env | head -1 | cut -d= -f2- | tr -d '"'"'"' || true)"
fi
if [ -z "$APP_URL" ] && [ -n "$PUBLIC_IP" ]; then
  APP_URL="http://${PUBLIC_IP}:3000"
fi

echo "════════════════════════════════════════════════════════"
echo "  USE THE FRONTEND URL FOR SIGNUP/LOGIN (port 3000):"
echo "  ${APP_URL:-http://YOUR_VPS_IP:3000}"
echo ""
echo "  API health (port 8000 — must be open in firewall):"
echo "  ${APP_URL%:3000}:8000/health"
echo ""
echo "  If port 8000 is unreachable from your browser, open it:"
echo "    ufw allow 3000/tcp && ufw allow 8000/tcp"
echo "  Also check DigitalOcean → Networking → Firewall"
echo "════════════════════════════════════════════════════════"
echo ""
echo "Logs:    $DC logs -f frontend"
echo "         $DC logs -f api"
echo "Stop:    ./scripts/stop-vps.sh"
echo ""
echo "→ Running verification..."
if [ -x "$ROOT/scripts/verify-vps.sh" ]; then
  bash "$ROOT/scripts/verify-vps.sh" || true
fi
