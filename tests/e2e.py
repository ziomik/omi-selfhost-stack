"""End-to-end assertions against a running test stack (see scripts/e2e.sh). Stdlib only."""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

PROJECT = os.environ["E2E_PROJECT"]
ENV_FILE = os.environ["E2E_ENV_FILE"]
BRIDGE = f"http://127.0.0.1:{os.environ['E2E_BRIDGE_PORT']}"
ALTEREGO = f"http://127.0.0.1:{os.environ['E2E_ALTEREGO_PORT']}"
API_TOKEN = os.environ["API_TOKEN"]
STT_TOKEN = os.environ["STT_TOKEN"]
AE_TOKEN = os.environ["ALTEREGO_API_TOKEN"]

COMPOSE = ["docker", "compose", "-p", PROJECT, "--env-file", ENV_FILE,
           "-f", "docker-compose.yml", "-f", "compose.e2e.yml"]
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def http(method, url, token=None, body=None, header="Authorization"):
    headers = {}
    if token:
        headers[header] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        return exc.code, None


def wait(url, what, seconds=120):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            status, body = http("GET", url)
            if status == 200:
                return body
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(2)
    check(f"{what} became healthy", False, url)
    raise SystemExit(1)


def exec_in(service, *cmd, env=None):
    args = list(COMPOSE) + ["exec", "-T"]
    for key, value in (env or {}).items():
        args += ["-e", f"{key}={value}"]
    return subprocess.run(args + [service, *cmd], capture_output=True, text=True, timeout=300)


def twin_checks(convs):
    """The opt-in twin, end to end. The invented user is "Alex"; the simulator's first
    speaker says "Let's discuss the project timeline" and the second one promises a draft."""
    status, body = http("GET", f"{ALTEREGO}/v1/twin/status", AE_TOKEN)
    check("twin is enabled in this stack and sees segments",
          status == 200 and body["conversations_with_segments"] >= 1, str(body))
    check("nothing is the owner's until Alex labels it", body["owner_segments"] == 0, str(body))
    check("twin routes refuse requests without a token",
          http("GET", f"{ALTEREGO}/v1/twin/status")[0] == 401)

    sample = next((c for c in convs if c.get("title") == "Project timeline"), None)
    check("found the simulator's conversation", sample is not None)
    conv_id = sample["id"]
    status, speakers = http("GET", f"{ALTEREGO}/v1/twin/conversations/{conv_id}/speakers", AE_TOKEN)
    names = sorted(s["speaker"] for s in speakers or [])
    check("both speakers are listed, none trusted by default",
          names == ["SPEAKER_00", "SPEAKER_01"]
          and all(s["effective_role"] is None for s in speakers), str(speakers))

    status, built = http("POST", f"{ALTEREGO}/v1/twin/profile/build", AE_TOKEN)
    check("no profile is built before any speaker is labelled as the owner",
          status == 200 and built["status"] == "no-owner-segments", str(built))

    status, _ = http("POST", f"{ALTEREGO}/v1/twin/roles", AE_TOKEN,
                     {"conv_id": conv_id, "speaker": "SPEAKER_00", "role": "owner"})
    check("Alex labels SPEAKER_00 as the owner", status == 200)
    status, built = http("POST", f"{ALTEREGO}/v1/twin/profile/build", AE_TOKEN)
    check("the profile is built from the owner's words", status == 200
          and built["status"] == "built" and built["items"] == 2, str(built))
    status, items = http("GET", f"{ALTEREGO}/v1/twin/profile", AE_TOKEN)
    quotes = " ".join(src["quote"] for it in items for src in it["sources"])
    check("every profile item cites the owner's own sentence",
          bool(items) and all(it["sources"] for it in items) and "project timeline" in quotes,
          str(items))
    check("the other speaker's words are not in the profile",
          "first draft" not in quotes and "Friday" not in quotes
          and not any("first draft" in it["text"] for it in items), quotes)

    status, answer = http("POST", f"{ALTEREGO}/v1/twin/chat", AE_TOKEN,
                          {"message": "Do you want to discuss the project timeline?"})
    check("the twin answers in the first person, citing Alex's own sentence",
          status == 200 and answer["status"] == "answered" and answer["grounded"]
          and answer["citations"] and answer["citations"][0]["conv_id"] == conv_id
          and answer["citations"][0]["kind"] == "said"
          and "discuss the project timeline" in answer["citations"][0]["text"]
          and "I would like" in answer["answer"], str(answer))
    check("the answer is marked as generated by the twin and opens with the disclosure",
          answer["generated_by"] == "twin"
          and answer["answer"].startswith("[Twin] (automated twin of Alex) "), str(answer))
    status, other = http("POST", f"{ALTEREGO}/v1/twin/chat", AE_TOKEN,
                         {"message": "When will the first draft be ready?"})
    check("what the other speaker promised is not the twin's memory",
          other["status"] == "no-sources" and "Friday" not in other["answer"], str(other))
    status, ident = http("POST", f"{ALTEREGO}/v1/twin/chat", AE_TOKEN,
                         {"message": "Are you a human?"})
    check("asked what it is, the twin says it is an automated twin",
          ident["status"] == "identity" and "automated twin of Alex" in ident["answer"],
          str(ident))
    status, none = http("POST", f"{ALTEREGO}/v1/twin/chat", AE_TOKEN,
                        {"message": "What is your favourite opera?"})
    check("with nothing to go on the twin says so",
          none["status"] == "no-sources" and none["generated_by"] == "twin", str(none))
    status, cleared = http("DELETE", f"{ALTEREGO}/v1/twin/profile?confirm=yes", AE_TOKEN)
    check("Alex can delete the whole profile", status == 200 and cleared["deleted"] == 2,
          str(cleared))


def main():
    health = wait(f"{BRIDGE}/healthz", "bridge")
    check("bridge reports api_version 1", health.get("api_version") == 1, str(health))
    ae = wait(f"{ALTEREGO}/healthz", "omi-alterego")
    check("omi-alterego healthy", ae.get("status") == "ok")

    # ── security posture ────────────────────────────────────────────────────
    check("bridge read API refuses no token", http("GET", f"{BRIDGE}/api/conversations")[0] == 401)
    check("bridge docs are disabled", http("GET", f"{BRIDGE}/openapi.json")[0] == 404)
    check("alterego API refuses no token", http("GET", f"{ALTEREGO}/v1/tags")[0] == 401)
    check("alterego API refuses the bridge token",
          http("GET", f"{ALTEREGO}/v1/tags", API_TOKEN)[0] == 401)
    check("alterego docs are disabled", http("GET", f"{ALTEREGO}/docs", AE_TOKEN)[0] == 404)

    # ── simulator -> bridge ─────────────────────────────────────────────────
    r = exec_in("bridge-api", "omi-bridge-sim", "webhooks", f"--token={API_TOKEN}")
    check("simulator webhooks accepted", r.returncode == 0 and r.stdout.count("200") >= 3,
          r.stdout + r.stderr)
    r = exec_in("bridge-api", "omi-bridge-sim", "stt", "--url", "ws://bridge-stt:8767",
                f"--token={STT_TOKEN}", "--seconds", "3")
    check("simulator audio through the STT server",
          r.returncode == 0 and '<- {"segments"' in r.stdout,
          r.stdout + r.stderr)
    r = exec_in("bridge-api", "omi-bridge-sim", "stt", "--url", "ws://bridge-stt:8767",
                "--token=wrong", "--seconds", "1")
    # The simulator prints "waiting for segments..." once it has sent bytes; what matters is
    # that no server reply (a "<- {...}" line) ever comes back, and that the call fails.
    check("STT server rejects a wrong token",
          "<- {" not in r.stdout and (r.returncode != 0 or "closed" in r.stdout), r.stdout)

    # wait for realtime sessions to flush into conversations (silence timeout is 3 s)
    deadline = time.time() + 60
    convs = []
    while time.time() < deadline:
        status, convs = http("GET", f"{BRIDGE}/api/conversations", API_TOKEN)
        if status == 200 and len(convs) >= 3:
            break
        time.sleep(2)
    check("bridge stored webhook + realtime + audio conversations", len(convs or []) >= 3,
          str(len(convs or [])))

    # ── bridge -> omi-alterego ──────────────────────────────────────────────
    r = exec_in("alterego-api", "omi-alterego", "nightly")
    check("omi-alterego nightly ran", r.returncode == 0, r.stdout + r.stderr)
    check("sync fetched the conversations", "fetched" in r.stdout and " 0 fetched" not in r.stdout,
          r.stdout)

    status, summaries = http("GET", f"{ALTEREGO}/v1/summaries", AE_TOKEN)
    check("a daily summary was written", status == 200 and bool(summaries)
          and summaries[0]["headline"] == "A day of planning", str(summaries))
    status, tags = http("GET", f"{ALTEREGO}/v1/tags?days=7", AE_TOKEN)
    check("tags exist", status == 200 and any(t["tag"] == "project timeline" for t in tags),
          str(tags))
    status, hits = http("GET", f"{ALTEREGO}/v1/search?q=friday", AE_TOKEN)
    check("memory search finds the extracted fact", status == 200 and bool(hits), str(hits))
    status, tasks = http("GET", f"{ALTEREGO}/v1/tasks", AE_TOKEN)
    check("an action item is waiting for approval", status == 200 and bool(tasks)
          and tasks[0]["status"] == "pending", str(tasks))
    status, _ = http("POST", f"{ALTEREGO}/v1/tasks/{tasks[0]['id']}/approve", AE_TOKEN)
    check("approving a task works", status == 200)
    status, ent = http("GET", f"{ALTEREGO}/v1/entities/Project%20timeline", AE_TOKEN)
    check("knowledge graph has the entity and relation", status == 200
          and any(r["predicate"] == "depends_on" for r in ent["relations"]), str(ent))
    status, answer = http("POST", f"{ALTEREGO}/v1/ask", AE_TOKEN,
                          {"question": "When will the first draft be ready?"})
    check("ask returns a grounded, cited answer", status == 200 and answer["grounded"]
          and answer["citations"] and "Friday" in answer["answer"], str(answer))

    # ── the twin ────────────────────────────────────────────────────────────
    twin_checks(convs)

    # nightly is idempotent: a second run fetches nothing new and makes no new LLM work
    r = exec_in("alterego-api", "omi-alterego", "nightly")
    check("second nightly run is idempotent", r.returncode == 0 and "0 fetched" in r.stdout
          and "0 tagged" in r.stdout and "0 extracted" in r.stdout, r.stdout)

    # ── containers are limited and unprivileged ─────────────────────────────
    ids = subprocess.run(COMPOSE + ["ps", "-q"], capture_output=True, text=True).stdout.split()
    inspect = json.loads(subprocess.run(["docker", "inspect", *ids], capture_output=True,
                                        text=True).stdout)
    for c in inspect:
        name = c["Name"].lstrip("/")
        host = c["HostConfig"]
        check(f"{name}: not privileged, no docker socket",
              not host["Privileged"] and not any("docker.sock" in (m.get("Source") or "")
                                                 for m in c["Mounts"]))
        check(f"{name}: memory and cpu limited", host["Memory"] > 0 and host["NanoCpus"] > 0)
        check(f"{name}: read-only root filesystem", host["ReadonlyRootfs"] is True)
        check(f"{name}: all capabilities dropped", "ALL" in (host["CapDrop"] or []))
        check(f"{name}: no-new-privileges", "no-new-privileges:true" in (host["SecurityOpt"] or []))
        user = (c["Config"].get("User") or "").split(":")[0]
        check(f"{name}: runs as a non-root user", user not in ("", "0", "root"), repr(user))
        published = [b["HostIp"] for binds in (c["NetworkSettings"]["Ports"] or {}).values()
                     for b in (binds or [])]
        check(f"{name}: ports bound to 127.0.0.1 only", all(h == "127.0.0.1" for h in published),
              str(published))

    # ── no secret in container logs ─────────────────────────────────────────
    logs = subprocess.run(COMPOSE + ["logs", "--no-color"], capture_output=True, text=True)
    blob = logs.stdout + logs.stderr
    for name, secret in (("API_TOKEN", API_TOKEN), ("STT_TOKEN", STT_TOKEN),
                         ("ALTEREGO_API_TOKEN", AE_TOKEN)):
        check(f"{name} does not appear in the logs", secret not in blob)

    print(f"\n{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
