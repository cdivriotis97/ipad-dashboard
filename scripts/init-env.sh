#!/bin/sh
# Create .env from .env.example with freshly generated secrets.
set -eu
cd "$(dirname "$0")/.."

if [ -e .env ]; then
  echo ".env already exists, nothing changed." >&2
  exit 1
fi

umask 077
sed -e "s|^PUSH_TOKEN=.*|PUSH_TOKEN=$(openssl rand -hex 32)|" \
    -e "s|^DASHBOARD_PASSWORD=.*|DASHBOARD_PASSWORD=$(openssl rand -hex 8)|" \
    -e "s|^SECRET_KEY=.*|SECRET_KEY=$(openssl rand -hex 32)|" \
    .env.example > .env
echo "Created .env (mode 600). Read the token and the password in it."
