"""Launch-gate canary check: prove that no raw personal data reaches our cloud, end to end.

Plants freshly generated fake Aadhaar, PAN, UPI, mobile and email values in the test MySQL, runs the
real agent CLI (register + scan) against it, confirms the API detected those categories, then
searches a full dump of our database and the API log for every planted value. Cleans up after.

  docker compose up -d && docker compose --profile agent-test up -d mysql   # plus the API on :8000
  cd agent && uv run python ../dev/canary-check.py --api-log <uvicorn log file>

Exit code 0 = passed. Runbook: runbooks/pilot-onboarding.md (gate check).
"""
import argparse
import json
import random
import string
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import pymysql

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "agent"))
from sos_agent.detect import verhoeff_ok  # noqa: E402

API, KEYCLOAK = "http://localhost:8000", "http://localhost:8080/realms/securityos"
MYSQL = dict(host="localhost", port=3307, user="root", password="root_dev", database="crm")


def canaries() -> dict[str, str]:
    rnd = random.SystemRandom()
    digits = lambda n: "".join(rnd.choice(string.digits) for _ in range(n))  # noqa: E731
    letters = lambda n: "".join(rnd.choice(string.ascii_uppercase) for _ in range(n))  # noqa: E731
    while True:
        base = rnd.choice("23456789") + digits(10)
        aadhaar = next((base + d for d in string.digits if verhoeff_ok(base + d)), None)
        if aadhaar:
            break
    tag = digits(6)
    return {
        "aadhaar": aadhaar,
        "pan": letters(3) + "P" + letters(1) + digits(4) + letters(1),
        "upi": f"canary{tag}@okaxis",
        "mobile": rnd.choice("6789") + digits(9),
        "email": f"canary{tag}@example.com",
    }


def call(method: str, path: str, token: str, body: dict | None = None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {token}", "content-type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or "null")


def owner_token() -> str:  # dev realm only: direct grant for the test tenant owner
    data = b"grant_type=password&client_id=sos-web&username=owner@e2e.test&password=dev"
    with urllib.request.urlopen(urllib.request.Request(f"{KEYCLOAK}/protocol/openid-connect/token", data=data)) as r:
        return json.loads(r.read())["access_token"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-log", type=Path, required=True, help="the API's log file for this run")
    args = ap.parse_args()

    values = canaries()
    stamp = str(int(time.time()))
    table, system = f"canary_{stamp}", f"Canary CRM {stamp}"
    db = pymysql.connect(**MYSQL, autocommit=True)
    db.cursor().execute(f"create table {table} (id int primary key, note text)")  # name is generated above
    db.cursor().executemany(f"insert into {table} values (%s, %s)", [
        (1, f"Aadhaar {values['aadhaar'][:4]} {values['aadhaar'][4:8]} {values['aadhaar'][8:]}"),
        (2, f"PAN {values['pan']}"), (3, f"pay to {values['upi']}"),
        (4, f"call +91 {values['mobile']}"), (5, f"mail {values['email']}")])

    token = owner_token()
    agent_id = system_id = None
    try:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp, "agent.toml")
            cfg.write_text(f'control_plane = "{API}"\nname = "canary-{stamp}"\nstate_dir = "{Path(tmp).as_posix()}"\n\n'
                           f'[[sources]]\nname = "{system}"\ntype = "mysql"\n'
                           f'dsn = "mysql+pymysql://root:root_dev@localhost:3307/crm"\ncountry = "IN"\n')
            reg = call("POST", "/agents/tokens", token)["token"]
            agent = lambda *cmd: subprocess.run([sys.executable, "-m", "sos_agent", *cmd, "--config", str(cfg)],  # noqa: E731
                                                check=True, cwd=REPO / "agent")
            agent("register", "--token", reg)
            agent_id = json.loads(Path(tmp, "agent-state.json").read_text())["agent_id"]  # revoked in finally
            agent("scan")

        found = next(s for s in call("GET", "/data-map", token) if s["name"] == system)
        system_id = found["id"]
        codes = {d["code"] for d in found["discovered"]}
        print("detected:", sorted(codes))
        missing = {"IN_AADHAAR", "IN_PAN", "IN_UPI", "EMAIL_ADDRESS"} - codes
        if missing:  # without detection the leak search below would prove nothing
            print("FAILED: not detected", missing)
            return 1

        dump = subprocess.run(["docker", "compose", "exec", "-T", "postgres", "pg_dump", "-U", "sos_owner", "securityos"],
                              check=True, capture_output=True, cwd=REPO).stdout.decode()
        log = args.api_log.read_text(errors="replace")
        print(f"searched: database dump {len(dump):,} chars, API log {len(log):,} chars")
        leaks = [f"{k} in {where}" for k, v in values.items() for where, text in (("database", dump), ("API log", log))
                 if v in text or v.split("@")[0] in text]
        print("CANARY CHECK", "FAILED: " + ", ".join(leaks) if leaks else "PASSED: no planted value in our cloud")
        return 1 if leaks else 0
    finally:
        if agent_id:
            call("POST", f"/agents/{agent_id}/revoke", token)
        if system_id:
            call("DELETE", f"/graph/systems/{system_id}", token)
        db.cursor().execute(f"drop table {table}")


if __name__ == "__main__":
    sys.exit(main())
