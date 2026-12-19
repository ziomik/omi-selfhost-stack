#!/bin/sh
# End-to-end test: simulator -> bridge (webhooks + STT) -> omi-alterego -> summary/ask.
# Uses fake tokens, a fake LLM and a fake Deepgram: no real keys, no real data, no internet
# at run time (images are built first). Everything runs in its own compose project and is
# removed afterwards with `down -v --rmi local` (nothing else on the host is touched).
#
#   scripts/e2e.sh                 # build from GitHub (the default contexts)
#   BRIDGE_CONTEXT=../omi-selfhost-bridge ALTEREGO_CONTEXT=../omi-alterego scripts/e2e.sh
set -eu
cd "$(dirname "$0")/.."

PROJECT=${E2E_PROJECT:-omistacktest}
B=${E2E_BRIDGE_PORT:-18000}
S=${E2E_STT_PORT:-18767}
A=${E2E_ALTEREGO_PORT:-18800}

# refuse to run if one of the ports is already taken (never fight another service)
for p in "$B" "$S" "$A"; do
  if ss -ltn 2>/dev/null | awk '{print $4}' | grep -q "[:.]$p\$"; then
    echo "port $p is already in use; set E2E_*_PORT to free ports" >&2
    exit 2
  fi
done

ENVF=$(mktemp)
chmod 600 "$ENVF"
rand() { python3 -c 'import secrets; print(secrets.token_urlsafe(24))'; }
API_TOKEN=$(rand); STT_TOKEN=$(rand); ALTEREGO_API_TOKEN=$(rand)
cat > "$ENVF" <<ENV
API_TOKEN=$API_TOKEN
STT_TOKEN=$STT_TOKEN
ALTEREGO_API_TOKEN=$ALTEREGO_API_TOKEN
BRIDGE_PORT=$B
STT_PORT=$S
ALTEREGO_PORT=$A
BRIDGE_CPUS=0.4
STT_CPUS=0.4
ALTEREGO_CPUS=0.4
BRIDGE_MEM=256m
STT_MEM=256m
ALTEREGO_MEM=384m
ENV
[ -n "${BRIDGE_CONTEXT:-}" ] && echo "BRIDGE_CONTEXT=$BRIDGE_CONTEXT" >> "$ENVF"
[ -n "${ALTEREGO_CONTEXT:-}" ] && echo "ALTEREGO_CONTEXT=$ALTEREGO_CONTEXT" >> "$ENVF"

DC="docker compose -p $PROJECT --env-file $ENVF -f docker-compose.yml -f compose.e2e.yml"

cleanup() {
  code=$?
  $DC down -v --rmi local --remove-orphans >/dev/null 2>&1 || true
  # the test images carry explicit (test-only) names, which --rmi local leaves alone
  docker rmi omistacktest/bridge:e2e omistacktest/alterego:e2e omistacktest/fake-llm:e2e \
    >/dev/null 2>&1 || true
  rm -f "$ENVF"
  exit $code
}
trap cleanup EXIT INT TERM

$DC up -d --build
E2E_PROJECT=$PROJECT E2E_ENV_FILE=$ENVF E2E_BRIDGE_PORT=$B E2E_ALTEREGO_PORT=$A \
  API_TOKEN=$API_TOKEN STT_TOKEN=$STT_TOKEN ALTEREGO_API_TOKEN=$ALTEREGO_API_TOKEN \
  python3 tests/e2e.py
