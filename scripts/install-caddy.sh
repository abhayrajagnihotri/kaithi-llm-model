#!/usr/bin/env bash
# Install Caddy on Ubuntu and deploy Kaithi Caddyfile to /etc/caddy/Caddyfile.
# Usage: sudo ./scripts/install-caddy.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CADDYFILE_SRC="$ROOT/backend/deployment/Caddyfile"
CADDYFILE_DST="/etc/caddy/Caddyfile"

if [ "$(id -u)" -ne 0 ]; then
  echo "Run as root: sudo $0"
  exit 1
fi

if [ ! -f "$CADDYFILE_SRC" ]; then
  echo "Missing Caddyfile at $CADDYFILE_SRC"
  exit 1
fi

echo "→ Installing Caddy (official stable repository)..."
apt-get update
apt-get install -y debian-keyring debian-archive-keyring apt-transport-https curl

if [ ! -f /usr/share/keyrings/caddy-stable-archive-keyring.gpg ]; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
fi

if [ ! -f /etc/apt/sources.list.d/caddy-stable.list ]; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    | tee /etc/apt/sources.list.d/caddy-stable.list
fi

apt-get update
apt-get install -y caddy

echo "→ Deploying Caddyfile..."
install -m 644 "$CADDYFILE_SRC" "$CADDYFILE_DST"

echo "→ Validating configuration..."
caddy validate --config "$CADDYFILE_DST"

echo "→ Enabling and starting Caddy..."
systemctl enable caddy
systemctl restart caddy

echo ""
echo "Caddy installed. Status:"
systemctl status caddy --no-pager || true
echo ""
echo "Ensure DNS A record: kaithi-ai.eduyogi.co → 147.182.130.128"
echo "Ensure firewall allows 80/tcp and 443/tcp."
echo "Reload after edits: sudo cp $CADDYFILE_SRC $CADDYFILE_DST && sudo systemctl reload caddy"
