# omi-selfhost-stack

One `docker compose` for a **self-hosted [Omi](https://www.omi.me) wearable back end**, made of three projects that talk to each other over HTTP:

| Project | What it does |
|---|---|
| [omi-selfhost-bridge](https://github.com/ziomik/omi-selfhost-bridge) | Receives Omi's webhooks, runs a custom speech-to-text server (Deepgram), stores everything in SQLite, offers a read API |
| [omi-alterego](https://github.com/ziomik/omi-alterego) | *Optional* intelligence layer: reads the bridge and adds tags, daily summaries, memory search, a knowledge graph, goals, an action-item queue, suggestions and cited answers, using the LLM **you** choose (a local one is recommended) |
| this repo | The compose file, one `.env`, an end-to-end test and a guide |

```
 Omi app ──webhooks──▶ bridge-api ◀──read API── alterego-api / alterego-nightly ──▶ LLM (Ollama / OpenAI-compatible / Anthropic)
 Omi app ──audio (WebSocket)──▶ bridge-stt ──segments──▶ bridge-api
```

> **Status: early.** The stack has been run for real with Docker Compose and proven end to end with the Omi *simulator*, a fake Deepgram and a fake LLM (`scripts/e2e.sh`; its CI workflow runs on GitHub and is green). The architecture comes from the author's personal setup, which was used daily with a real Omi pendant (firmware 3.0.19, Custom STT and webhooks) until the device failed (battery). This is a clean rewrite for public use: it has **not** been repeated on real hardware (the author's pendant is out of service), nor with a real Deepgram or real LLM provider. Issues and field reports are very welcome.

## From zero to working in about 15 minutes

Requirements: Docker with the Compose plugin (v2+), Python 3 (only for generating tokens), a machine you control. No GPU needed unless you run a local model.

```bash
git clone https://github.com/ziomik/omi-selfhost-stack && cd omi-selfhost-stack
./scripts/generate-env.sh           # creates .env (mode 600) with three random tokens
$EDITOR .env                        # optional: LLM, Deepgram key, timezone (see below)
docker compose up -d --build        # builds the images from GitHub and starts everything
```

Check it:

```bash
set -a; . ./.env; set +a
curl http://127.0.0.1:8000/healthz                                   # bridge: status, version, api_version
curl http://127.0.0.1:8800/healthz                                   # omi-alterego
docker compose exec bridge-api omi-bridge-sim webhooks --token "$API_TOKEN"   # send sample Omi payloads
curl -H "Authorization: Bearer $API_TOKEN" http://127.0.0.1:8000/api/conversations
```

Everything is published on **127.0.0.1 only**. To let the Omi app reach it, put a TLS reverse proxy in front (the [bridge repo](https://github.com/ziomik/omi-selfhost-bridge) has an nginx example) and fill in the Omi app's developer settings as described there. **Publish only what Omi needs**: the webhook paths `/omi/*` and the STT WebSocket. Do **not** publish the bridge's read API (`/api/*`) or omi-alterego's API: the read API uses the same `API_TOKEN` as the webhooks, so anyone who can reach it with the token can read every transcript.

### Choosing an LLM for omi-alterego

With the default (`LLM_PROVIDER=none`) the bridge works fully and omi-alterego only syncs; nothing is sent anywhere.

* **Local model (recommended: transcripts never leave your machine).** Start the bundled Ollama, pull a model, and point omi-alterego at it:
  ```bash
  docker compose --profile ollama up -d
  docker compose exec ollama ollama pull <a model of your choice>
  # in .env:
  LLM_PROVIDER=ollama
  LLM_MODEL=<that model>
  LLM_BASE_URL=http://ollama:11434/v1
  LOCAL_LLM_HOSTS=localhost,ollama      # "ollama" resolves to your own container here
  docker compose up -d
  ```
  Ollama needs CPU/RAM (`OLLAMA_CPUS`, `OLLAMA_MEM`); pick a model that fits your machine.
* **A remote provider** (Anthropic, OpenAI-compatible): set `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY` **and** `ALLOW_REMOTE_LLM=true`. omi-alterego refuses to start otherwise, because your transcript text would then be sent to that provider.

The nightly job (`alterego-nightly`) runs every `NIGHTLY_INTERVAL_SECONDS` (default hourly; it is idempotent and costs nothing when there is nothing new). The daily LLM call budget is `MAX_LLM_CALLS_PER_DAY`.

### Using it

```bash
docker compose exec alterego-api omi-alterego tasks                 # proposed action items
docker compose exec alterego-api omi-alterego ask "What did I decide about the draft?"
curl -H "Authorization: Bearer $ALTEREGO_API_TOKEN" http://127.0.0.1:8800/v1/summaries
```

See the [omi-alterego README](https://github.com/ziomik/omi-alterego) for every command and API route.

## The twin (optional, off by default)

> **Your twin speaks as you, from your own data.** Nothing about any person is built in. Set `TWIN_ENABLED=true` (and `TWIN_OWNER_NAME`) in `.env`, give it an LLM, and it learns only from the words **you** label as yours. It needs omi-selfhost-bridge 0.3.0 or newer, which this stack builds by default.

```bash
docker compose exec alterego-api omi-alterego twin sync                    # fetch per-speaker segments
docker compose exec alterego-api omi-alterego twin speakers <conversation-id>
docker compose exec alterego-api omi-alterego twin label <conversation-id> SPEAKER_00 owner   # "this speaker is me"
docker compose exec alterego-api omi-alterego twin profile build           # what it learns from YOUR sentences
docker compose exec alterego-api omi-alterego twin profile show            # see, edit or delete everything
docker compose exec alterego-api omi-alterego twin ask "What did I say about the release?"
```

It answers in the first person, from your own sentences, with sources; every answer is marked as automated and it says it is an AI when asked; it never builds a profile of anyone else and has no way to message anyone. There is no voice recognition: you tell it who you are by label. Read the [omi-alterego twin documentation](https://github.com/ziomik/omi-alterego#the-twin-optional-off-by-default) before enabling it: it explains exactly what it is and is not, and the consent that comes with recording other people.

## What the compose file does for you

* One `.env`, but each service receives **only the settings it needs** (no shared `env_file`): omi-alterego never sees your Deepgram key.
* Containers run as non-root, **read-only**, with all capabilities dropped, `no-new-privileges`, CPU and memory limits, and log rotation. No privileged mode, no Docker socket.
* The STT server and the HTTP APIs **refuse to start without their tokens**; omi-alterego refuses a remote LLM without `ALLOW_REMOTE_LLM=true`.
* Data lives in named volumes (`bridge-data`, `alterego-data`, `ollama-models`). Back them up; they contain full transcripts and are **not encrypted**.

## Compatibility

| omi-selfhost-stack | omi-selfhost-bridge | omi-alterego | bridge `api_version` |
|---|---|---|---|
| 0.1.x | 0.2.x | 0.1.x | 1 |
| 0.2.x | 0.3.x | 0.2.x | 1 |

omi-alterego checks the bridge's `api_version` before every sync and stops with a clear message on a mismatch. The builds are **pinned to release tags by default**: this stack version builds omi-selfhost-bridge `v0.3.0` and omi-alterego `v0.2.0` (`BRIDGE_REF` / `ALTEREGO_REF` in `.env.example`, with the same values as built-in defaults), so a fresh install is reproducible and is the combination `scripts/e2e.sh` tested. Set both to `main` to follow the development branches instead (newer, less tested, may break), or point `BRIDGE_CONTEXT` / `ALTEREGO_CONTEXT` at local checkouts or other git URLs. When you update this repository, check its CHANGELOG for new tags.

## Updating

```bash
git pull && docker compose up -d --build
```

The databases migrate in place. After restoring the *bridge* database from a backup, run `docker compose exec alterego-api omi-alterego resync` once.

## The end-to-end test

`scripts/e2e.sh` builds everything, starts it in its own compose project (`omistacktest`, ports 18000/18767/18800 by default, fake tokens, a fake LLM and a fake Deepgram), drives the simulator through the bridge into omi-alterego and asserts: conversations stored, tags/summary/memory/graph/tasks/ask produced and idempotent, auth enforced everywhere, docs routes off, containers unprivileged/limited/localhost-only, and no token in any log. It cleans up after itself with `docker compose down -v --rmi local`. It needs no real keys and no internet once the images are built.

```bash
BRIDGE_CONTEXT=../omi-selfhost-bridge ALTEREGO_CONTEXT=../omi-alterego scripts/e2e.sh   # local checkouts
scripts/e2e.sh                                                                          # from GitHub
```

## Privacy

You are storing other people's speech. Recording-consent laws differ by country; you are responsible for complying with them. Deepgram receives audio when you use *Custom* transcription; a remote LLM receives transcript text. Read their terms. See the individual repositories for details.

Licensed under the [MIT License](LICENSE).
