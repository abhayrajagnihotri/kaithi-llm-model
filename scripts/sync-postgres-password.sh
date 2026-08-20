#!/usr/bin/env bash
# Manual fallback — deploy scripts call ensure-postgres-credentials.sh automatically.
# Usage:  ./scripts/sync-postgres-password.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec "$ROOT/scripts/ensure-postgres-credentials.sh"
