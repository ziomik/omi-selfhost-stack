# Contributing

This repository only holds the glue: the compose file, the `.env` template, the end-to-end test and the guide. Bugs in the bridge or in omi-alterego belong in their own repositories.

## Before you open a PR

```bash
docker compose config -q            # needs a .env (./scripts/generate-env.sh)
scripts/e2e.sh                      # builds, runs everything, asserts, cleans up
```

The end-to-end test uses only fake tokens, a fake LLM and a fake Deepgram: never put real keys or real transcripts in it. It runs in its own compose project (`omistacktest`) on non-default ports and removes only what it created.

## Guidelines

* **Least privilege**: every service stays non-root, read-only, capability-free and resource-limited; ports stay bound to `127.0.0.1`; services get only the environment variables they need (no shared `env_file`).
* New behaviour needs an assertion in `tests/e2e.py`.
* Keep the compatibility table in the README current when a repository changes its API contract.
* No secrets, personal names, private domains or real data anywhere.

## Security

Please report vulnerabilities privately (GitHub "Report a vulnerability").
