#!/usr/bin/env bash
# Verify Kaithi VPS deployment — run after docker-compose up.
# Usage: ./scripts/verify-vps.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DC="docker-compose"
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
fi

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

pass() { echo -e "${GREEN}✓${NC} $1"; }
fail() { echo -e "${RED}✗${NC} $1"; ERRORS=$((ERRORS + 1)); }
warn() { echo -e "${YELLOW}!${NC} $1"; }

ERRORS=0

container_running() {
  local service=$1
  local id
  id="$($DC ps -q "$service" 2>/dev/null | head -1 || true)"
  if [ -z "$id" ]; then
    return 1
  fi
  [ "$(docker inspect -f '{{.State.Status}}' "$id" 2>/dev/null || echo exited)" = "running" ]
}

uses_external_db() {
  local url="${DATABASE_URL:-}"
  if [ -z "$url" ] && [ -f .env ]; then
    url="$(grep -E '^DATABASE_URL=' .env | head -1 | cut -d= -f2- | tr -d ' \"' || true)"
  fi
  case "$url" in
    *aivencloud.com*|*aiven.io*) return 0 ;;
    *) return 1 ;;
  esac
}

table_exists_via_frontend() {
  local table_name=$1
  $DC exec -T -e TABLE_NAME="$table_name" frontend node -e '
const { PrismaClient } = require("@prisma/client");
const prisma = new PrismaClient();
const table = process.env.TABLE_NAME;
prisma.$queryRawUnsafe(
  "SELECT 1 AS ok FROM information_schema.tables WHERE table_schema='"'"'public'"'"' AND table_name=$1",
  table,
)
  .then((rows) => process.exit(Array.isArray(rows) && rows.length > 0 ? 0 : 1))
  .catch(() => process.exit(1))
  .finally(() => prisma.$disconnect());
' >/dev/null 2>&1
}

echo "=== Kaithi VPS verification ==="
echo ""

# 1. Containers
echo "--- Containers ---"
if container_running api; then
  pass "API container running"
else
  fail "API container not running"
fi
if container_running frontend; then
  pass "Frontend container running"
else
  fail "Frontend container not running"
fi
if container_running worker; then
  pass "Worker container running"
else
  fail "Worker container not running"
fi

# 2. .env file
echo ""
echo "--- Environment ---"
if [ -f .env ]; then
  pass ".env file exists"
else
  fail ".env file missing — copy from .env.example"
fi

if grep -q '^AUTH_SECRET=' .env 2>/dev/null; then
  pass "AUTH_SECRET set"
else
  fail "AUTH_SECRET missing in .env"
fi

if grep -q '^NEXT_PUBLIC_APP_URL=' .env 2>/dev/null; then
  pass "NEXT_PUBLIC_APP_URL set"
else
  warn "NEXT_PUBLIC_APP_URL not in .env (signup cookies may fail)"
fi

# 3. Secrets inside API container (length only — never print values)
echo ""
echo "--- Secrets loaded in API (length check) ---"
SECRET_LEN="$($DC exec -T api sh -c 'printf %s "$DO_SPACES_SECRET" | wc -c' 2>/dev/null | tr -d ' ' || echo 0)"
KEY_LEN="$($DC exec -T api sh -c 'printf %s "$DO_SPACES_KEY" | wc -c' 2>/dev/null | tr -d ' ' || echo 0)"
S3_SECRET_LEN="$($DC exec -T api sh -c 'printf %s "$S3_SECRET_KEY" | wc -c' 2>/dev/null | tr -d ' ' || echo 0)"
S3_KEY_LEN="$($DC exec -T api sh -c 'printf %s "$S3_ACCESS_KEY" | wc -c' 2>/dev/null | tr -d ' ' || echo 0)"
AUTH_LEN="$($DC exec -T api sh -c 'printf %s "$AUTH_SECRET" | wc -c' 2>/dev/null | tr -d ' ' || echo 0)"

STORAGE_BACKEND_VAL="$($DC exec -T api printenv STORAGE_BACKEND 2>/dev/null | tr -d '\r' || true)"
STORAGE_BACKEND_VAL="${STORAGE_BACKEND_VAL:-unknown}"

if [ "$STORAGE_BACKEND_VAL" = "local" ]; then
  pass "STORAGE_BACKEND=local (filesystem — no S3 credentials required)"
elif [ "${S3_KEY_LEN:-0}" -gt 5 ] || [ "${KEY_LEN:-0}" -gt 5 ]; then
  pass "S3 access key loaded ($([ "${S3_KEY_LEN:-0}" -gt 5 ] && echo S3_ACCESS_KEY || echo DO_SPACES_KEY))"
else
  fail "S3 access key empty — set S3_ACCESS_KEY or DO_SPACES_KEY in .env (quoted) and restart"
fi

if [ "$STORAGE_BACKEND_VAL" = "local" ]; then
  : # skip secret check
elif [ "${S3_SECRET_LEN:-0}" -gt 10 ] || [ "${SECRET_LEN:-0}" -gt 10 ]; then
  pass "S3 secret key loaded"
else
  fail "S3 secret empty/truncated — wrap S3_SECRET_KEY or DO_SPACES_SECRET in double quotes in .env"
fi

if [ "${AUTH_LEN:-0}" -gt 10 ]; then
  pass "AUTH_SECRET loaded (${AUTH_LEN} chars)"
else
  fail "AUTH_SECRET missing in API container"
fi

STORAGE_BACKEND="$($DC exec -T api printenv STORAGE_BACKEND 2>/dev/null | tr -d '\r' || true)"
echo "  STORAGE_BACKEND=${STORAGE_BACKEND:-unknown}"

# 4. Frontend database connectivity (signup uses Prisma in this container)
echo ""
echo "--- Frontend database ---"
FE_DB="$($DC exec -T frontend printenv DATABASE_URL 2>/dev/null | tr -d '\r' || true)"
if [ -n "$FE_DB" ]; then
  if echo "$FE_DB" | grep -qE 'aivencloud\.com|aiven\.io'; then
    pass "Frontend DATABASE_URL uses Aiven PostgreSQL"
  elif echo "$FE_DB" | grep -qE '@postgres:5432/kaithi_ai'; then
    pass "Frontend DATABASE_URL uses Docker network host (postgres:5432)"
  elif echo "$FE_DB" | grep -qE '@localhost:5432|@127\.0\.0\.1:5432'; then
    fail "Frontend DATABASE_URL uses localhost — set Aiven DATABASE_URL in .env"
  else
    warn "Frontend DATABASE_URL host unexpected"
  fi
else
  fail "Frontend DATABASE_URL is empty"
fi

if grep -qE '^DATABASE_URL=' .env 2>/dev/null; then
  pass "DATABASE_URL set in .env"
else
  fail "DATABASE_URL missing in .env — set Aiven service URI"
fi

if $DC exec -T frontend node -e "
  fetch('http://127.0.0.1:3000/api/health/db')
    .then((r) => r.json().then((b) => ({ ok: r.ok, b })))
    .then(({ ok, b }) => {
      if (ok && b.ok) process.exit(0);
      console.error(b.error || JSON.stringify(b));
      process.exit(1);
    })
    .catch((err) => { console.error(err.message); process.exit(1); });
" >/dev/null 2>&1; then
  pass "Frontend Prisma can connect to PostgreSQL"
else
  fail "Frontend Prisma connection failed — rebuild frontend: $DC build frontend && $DC up -d frontend"
fi

# 5. Database tables
echo ""
echo "--- Database ---"
if uses_external_db; then
  if table_exists_via_frontend "users"; then
    pass "users table exists on Aiven (signup ready)"
  else
    fail "users table missing on Aiven — run Prisma migrate / db-init"
  fi

  if table_exists_via_frontend "datasets"; then
    pass "datasets table exists on Aiven (upload ready)"
  else
    warn "datasets table missing on Aiven — run: $DC exec api alembic -c /app/alembic.ini upgrade head"
  fi
elif container_running postgres 2>/dev/null; then
  if $DC exec -T postgres psql -U postgres -d kaithi_ai -tAc "SELECT 1 FROM information_schema.tables WHERE table_name='users'" 2>/dev/null | grep -q 1; then
    pass "users table exists (signup ready)"
  else
    fail "users table missing — check: docker-compose logs frontend"
  fi

  if $DC exec -T postgres psql -U postgres -d kaithi_ai -tAc "SELECT 1 FROM information_schema.tables WHERE table_name='datasets'" 2>/dev/null | grep -q 1; then
    pass "datasets table exists (upload ready)"
  else
    warn "datasets table missing — run: $DC exec api alembic -c /app/alembic.ini upgrade head"
  fi
else
  if $DC exec -T frontend node -e "
    fetch('http://127.0.0.1:3000/api/health/db')
      .then((r) => r.json().then((b) => ({ ok: r.ok, b })))
      .then(({ ok, b }) => process.exit(ok && b.ok ? 0 : 1))
      .catch(() => process.exit(1));
  " >/dev/null 2>&1; then
    pass "users table reachable via Aiven (frontend DB health OK)"
  else
    fail "users table missing or DB unreachable — run db-init / migrations"
  fi
  warn "Using external PostgreSQL — run Alembic on API if datasets table is missing"
fi

# 6. HTTP endpoints
echo ""
echo "--- HTTP ---"
if curl -sf http://127.0.0.1:3000/ >/dev/null 2>&1; then
  pass "Frontend responds on :3000"
else
  fail "Frontend not responding on :3000"
fi

HEALTH_JSON="$(curl -sf http://127.0.0.1:8000/health 2>/dev/null || true)"
if [ -n "$HEALTH_JSON" ]; then
  pass "API responds on :8000/health"
  if echo "$HEALTH_JSON" | grep -q '"storage".*"ok"'; then
    pass "Storage health OK"
  elif echo "$HEALTH_JSON" | grep -q '"storage".*"unavailable"'; then
    fail "Storage unhealthy — check S3_ACCESS_KEY/S3_SECRET_KEY (or DO_SPACES_*) in .env"
  else
    warn "Storage status unknown — inspect /health JSON"
  fi
else
  fail "API not responding on :8000 — check: $DC logs api --tail=80"
  if container_running frontend && ! container_running api; then
    warn "Login/signup can still work (Next.js on :3000) while FastAPI on :8000 is down"
    warn "Dataset upload, OCR, training, and HTTPS /health need the API container"
  fi
fi

# 7. Public URLs and Caddy
echo ""
echo "--- Caddy (production HTTPS) ---"
if command -v systemctl >/dev/null 2>&1 && systemctl is-active caddy >/dev/null 2>&1; then
  pass "Caddy service active"
else
  warn "Caddy not running — install: sudo ./scripts/install-caddy.sh"
fi

if [ -f /etc/caddy/Caddyfile ]; then
  pass "/etc/caddy/Caddyfile present"
else
  warn "/etc/caddy/Caddyfile missing — copy from backend/deployment/Caddyfile"
fi

echo ""
echo "--- URLs ---"
APP_URL="$(grep -E '^NEXT_PUBLIC_APP_URL=' .env 2>/dev/null | head -1 | cut -d= -f2- | tr -d ' \"' || true)"
PUBLIC_URL="${APP_URL:-https://kaithi-ai.eduyogi.co}"
echo "  App:     ${PUBLIC_URL}/"
echo "  Signup:  ${PUBLIC_URL}/signup"
echo "  API:     ${PUBLIC_URL}/health"
echo "  Docs:    ${PUBLIC_URL}/docs"

if [ -n "$PUBLIC_URL" ] && [[ "$PUBLIC_URL" == https://* ]]; then
  if curl -sfk --max-time 5 "${PUBLIC_URL}/health" >/dev/null 2>&1; then
    pass "HTTPS /health reachable via domain (FastAPI via Caddy)"
  else
    warn "HTTPS /health not reachable — needs API on :8000 + Caddy (login uses /api/* on :3000 instead)"
  fi
fi

echo ""
if [ "$ERRORS" -eq 0 ]; then
  echo -e "${GREEN}All checks passed.${NC}"
  exit 0
fi

echo -e "${RED}${ERRORS} check(s) failed.${NC} Fix issues above, then run:"
echo "  docker-compose down && docker-compose up -d --build"
exit 1
