"""Security OS scanner agent. Runs inside the client network; sends findings (counts), never values.

  python -m sos_agent register --config agent.toml --token <one-time token>
  python -m sos_agent scan --config agent.toml [--dry-run] [--every SECONDS]
  python -m sos_agent jobs --config agent.toml      # answer pending rights-request jobs (searches, erasures, access copies) once

With --every the agent also checks for rights-request searches every minute between scans.

--dry-run prints exactly what would be sent, so a client's security team can inspect it.
"""
import argparse
import base64
import json
import os
import sys
import time
import tomllib
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .connectors import CONNECTORS
from .detect import detect, redact
from .find import correct_enabled, erase_enabled, run_job

MIN_RATIO = 0.05  # report a category when at least 5% of sampled values contain it
MAX_FINDINGS = 5000  # the ingest contract's limit per system


def load_config(path) -> dict:
    cfg = tomllib.loads(Path(path).read_text(encoding="utf-8"))

    def expand(v):  # "${CRM_DSN}" keeps credentials in the agent's environment, not the file
        if isinstance(v, str):
            return os.path.expandvars(v)
        if isinstance(v, dict):
            return {k: expand(x) for k, x in v.items()}
        if isinstance(v, list):
            return [expand(x) for x in v]
        return v

    cfg = expand(cfg)
    url = urlparse(cfg["control_plane"])
    if url.scheme != "https" and url.hostname not in ("localhost", "127.0.0.1"):
        raise SystemExit("control_plane must use https")
    cfg.setdefault("state_dir", ".")
    return cfg


def scan_source(src: dict) -> dict:
    """Build the findings payload for one source. Values never leave this function."""
    connector, kind = CONNECTORS[src["type"]]
    findings = []
    for location, samples in connector(src):
        counts = Counter(code for s in samples for code in detect(s))
        safe_location = redact(location)[:500]  # a file path or key can itself contain PII
        for code, n in sorted(counts.items()):
            if n / len(samples) >= MIN_RATIO:
                findings.append({"location": safe_location, "category": code, "matches": n, "sampled": len(samples)})
    system = {"name": src["name"], "kind": kind, "connector": src["type"], "erase_enabled": erase_enabled(src),
              "correct_enabled": correct_enabled(src)}
    if src.get("country"):
        system["country"] = src["country"]
    return {"system": system, "findings": findings[:MAX_FINDINGS]}


# ---- control-plane client ---------------------------------------------------------------

def _state_path(cfg) -> Path:
    return Path(cfg["state_dir"]) / "agent-state.json"


def register(cfg, token, http=httpx) -> dict:
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    r = http.post(cfg["control_plane"] + "/agent/v1/register", timeout=30,
                  json={"token": token, "name": cfg.get("name", "agent"), "public_key": base64.b64encode(public).decode()})
    r.raise_for_status()
    private = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    state = {"agent_id": r.json()["agent_id"], "private_key": base64.b64encode(private).decode()}
    p = _state_path(cfg)
    p.write_text(json.dumps(state))
    p.chmod(0o600)  # ponytail: key in a file; OS keyring or Vault when clients ask
    return state


def sign(private_key_b64: str, method: str, path: str, ts: str, body: bytes) -> str:
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_key_b64))
    return base64.b64encode(key.sign(b"\n".join([method.encode(), path.encode(), ts.encode(), body]))).decode()


def send(cfg, state, payload, http=httpx) -> dict:
    return signed_post(cfg, state, "/agent/v1/findings", payload, http)


def signed_post(cfg, state, path, payload, http=httpx):
    body = json.dumps(payload).encode()
    ts = str(int(time.time()))
    r = http.post(cfg["control_plane"] + path, content=body, timeout=60, headers={
        "content-type": "application/json", "x-agent-id": state["agent_id"], "x-timestamp": ts,
        "x-signature": sign(state["private_key"], "POST", path, ts, body)})
    r.raise_for_status()
    return r.json()


def load_state(cfg, http=httpx) -> dict:
    p = _state_path(cfg)
    if p.exists():
        return json.loads(p.read_text())
    if os.environ.get("SOS_TOKEN"):
        return register(cfg, os.environ["SOS_TOKEN"], http)
    raise SystemExit("not registered: run `register --token ...` or set SOS_TOKEN")


def run_jobs(cfg, http=httpx) -> int:
    """Claim pending rights-request searches, answer each with counts per location."""
    state = load_state(cfg, http)
    jobs = signed_post(cfg, state, "/agent/v1/jobs/claim", {}, http)
    for job in jobs:
        result = run_job(cfg, job)
        signed_post(cfg, state, f"/agent/v1/jobs/{job['id']}/result", result, http)
        what = {"erase": "erased in", "export": "copied from"}.get(job.get("action"), "checked")
        print(f"job {job['id']}: {len(result['matches'])} locations {what}")  # never the email
    return len(jobs)


def scan_all(cfg, dry_run=False, http=httpx):
    state = None if dry_run else load_state(cfg, http)
    for src in cfg.get("sources", []):
        try:
            payload = scan_source(src)
        except Exception as e:  # one broken source must not stop the others
            print(f"source {src.get('name')!r} failed: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        if dry_run:
            print(json.dumps(payload, indent=2))
        else:
            print(src["name"], send(cfg, state, payload, http))


def main(argv=None):
    p = argparse.ArgumentParser(prog="sos-agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("register")
    r.add_argument("--config", required=True)
    r.add_argument("--token", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--config", required=True)
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--every", type=int, help="repeat every N seconds")
    sub.add_parser("jobs").add_argument("--config", required=True)
    a = p.parse_args(argv)
    cfg = load_config(a.config)
    if a.cmd == "register":
        print("registered as", register(cfg, a.token)["agent_id"])
        return
    if a.cmd == "jobs":
        print("jobs answered:", run_jobs(cfg))
        return
    next_scan = 0.0
    while True:
        if time.monotonic() >= next_scan:
            scan_all(cfg, a.dry_run)
            next_scan = time.monotonic() + (a.every or 0)
        if not a.every:
            break
        if not a.dry_run:
            try:
                run_jobs(cfg)
            except Exception as e:  # noqa: BLE001  a control-plane hiccup must not stop scanning
                print(f"jobs failed: {type(e).__name__}", file=sys.stderr)
        time.sleep(min(60, a.every))


if __name__ == "__main__":
    main()
