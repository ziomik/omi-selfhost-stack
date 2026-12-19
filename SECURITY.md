# Security policy

Report vulnerabilities privately through GitHub's "Report a vulnerability" (Security tab), not in a public issue.

This repository configures how the other projects run together. Its guarantees (all checked by `scripts/e2e.sh`): containers are unprivileged, read-only, resource-limited and have no Docker socket; ports are published on `127.0.0.1` only; every API and the STT server require a token and refuse to start without one; no token is written to a log. Anything you expose beyond localhost needs a TLS reverse proxy that you set up and maintain.
