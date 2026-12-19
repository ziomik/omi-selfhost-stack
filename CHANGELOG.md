# Changelog

## 0.1.0 – unreleased
- One `docker-compose.yml` and one `.env` for omi-selfhost-bridge (API + STT), omi-alterego (API + nightly job) and an optional Ollama.
- `scripts/generate-env.sh` creates `.env` with random tokens (mode 600).
- Hardened containers: non-root, read-only, no capabilities, `no-new-privileges`, CPU/memory limits, log rotation, localhost-only ports, per-service environment.
- `scripts/e2e.sh`: end-to-end test (simulator → bridge → omi-alterego) with a fake LLM and a fake Deepgram, run in an isolated compose project and cleaned up afterwards.
