#!/usr/bin/env bash
echo "Project closed. Use is not authorized. See README.md and LICENSE." >&2
exit 1
# Create .env from .env.example with fresh random tokens. Never overwrites an existing .env.
set -eu
cd "$(dirname "$0")/.."
if [ -e .env ]; then
  echo ".env already exists; leaving it alone." >&2
  exit 1
fi
rand() { python3 -c 'import secrets; print(secrets.token_hex(32))'; }
umask 077
sed -e "s|^API_TOKEN=.*|API_TOKEN=$(rand)|" \
    -e "s|^STT_TOKEN=.*|STT_TOKEN=$(rand)|" \
    -e "s|^ALTEREGO_API_TOKEN=.*|ALTEREGO_API_TOKEN=$(rand)|" \
    .env.example > .env
echo "Wrote .env (mode 600). Edit it to set your LLM and Deepgram options."
