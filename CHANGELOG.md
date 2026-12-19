# Changelog

## 0.2.0 – 2026-12-19 (builds pinned to tags)
- Image builds are pinned by default to `v0.3.0` (bridge) and `v0.2.0` (omi-alterego) via `BRIDGE_REF` / `ALTEREGO_REF`; `main` remains available.
- Optional twin (`TWIN_ENABLED`, `TWIN_OWNER_NAME`, `TWIN_PREFIX`, `TWIN_TRUST_IS_USER`), off by default; needs bridge 0.3.0 and omi-alterego 0.2.0.
- End-to-end test covers the twin: segments flow from the simulator through the bridge, nothing is the owner's until labelled, the profile is built only from the owner's words (the other speaker's words are not in it), answers are cited, marked and disclose that they are automated, and the profile can be deleted.

## 0.1.0 – 2026-12-19
- One `docker-compose.yml` and one `.env` for omi-selfhost-bridge (API + STT), omi-alterego (API + nightly job) and an optional Ollama.
- `scripts/generate-env.sh` creates `.env` with random tokens (mode 600).
- Hardened containers: non-root, read-only, no capabilities, `no-new-privileges`, CPU/memory limits, log rotation, localhost-only ports, per-service environment.
- `scripts/e2e.sh`: end-to-end test (simulator → bridge → omi-alterego) with a fake LLM and a fake Deepgram, run in an isolated compose project and cleaned up afterwards.
