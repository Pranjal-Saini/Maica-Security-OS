"""Find one person's records for a rights request. The control plane sends the requester's email and
the locations where this agent earlier found email addresses; the agent counts matching rows or lines
there and returns only (source, location, count, categories): the categories are detector codes for
the kinds of data held with the person in those rows or lines (e.g. IN_PAN), never values. The email
stays in memory and is never logged. In files and S3 the whole address must match: a@x.in does not
count aa@x.in or a@x.in.co. When a DPO added the requester's mobile number, the job also carries
'phone' (10 digits) and each location says which identifier to match ('kind': email or phone); a
phone matches on its digits alone, with or without a 0 or 91 prefix and spaces or dashes.

Erasure (D72) is off unless the client switches it on for a source, in agent.toml:
    actions = ["erase"]
    write_dsn = "${CRM_WRITE_DSN}"     # a separate login allowed to delete; the scan login stays read-only
The control plane sends an 'erase' job only after a DPO approves it, listing each location and how many
records the search found there. For each location, in its own transaction, the agent counts again and
deletes only if the count is unchanged and at most MAX_ERASE; otherwise it changes nothing.

Access copies: for an 'export' job (a DPO asked for a copy of an access request) the agent reads the
person's records at the matched locations and writes them to one file in the client's own folder:
    export_dir = "/srv/sos-exports"    # on the client's server; staff send the file to the person
Only the counts, the file's SHA-256 and its size go back. The records never leave the network.

Locations from the control plane are treated as untrusted: a SQL location must name a table and
column that really exist (checked against the database's own catalogue, then quoted by SQLAlchemy),
and a file location must resolve inside the configured folder.
"""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .connectors import READ_ONLY, SYSTEM_SCHEMAS
from .detect import detect

MAX_FILE_BYTES = 50_000_000
MAX_ERASE = 100   # per location: more than this means the match is wider than one person
MAX_EXPORT = 1000  # per location, for access copies: more is left for a person to check
SAMPLE_ROWS = 20   # of the person's rows per location, checked for which kinds of data sit with them


def erase_enabled(src: dict) -> bool:
    return src.get("type") in ("postgres", "mysql") and "erase" in src.get("actions", []) and bool(src.get("write_dsn"))


def _line_match(who: tuple[str, str]):
    """A test for one line: the whole email address, or the phone's digits with no other digits around them."""
    kind, value = who
    if kind == "email":
        whole = re.compile(r"(?<![\w.%+-])" + re.escape(value) + r"(?![\w-]|\.\w)")
        return lambda t: bool(whole.search(t.lower()))
    digits = re.compile(r"(?<!\d)(?:91|0)?" + re.escape(value) + r"(?!\d)")
    return lambda t: bool(digits.search(re.sub(r"(?<=\d)[\s-]+(?=\d)", "", t)))


def _matching_lines(lines, who: tuple[str, str]) -> list[str]:
    hit = _line_match(who)
    return [t for ln in lines if hit(t := ln.decode("utf-8", errors="ignore").rstrip("\r\n"))]


def _sql_match(col, who: tuple[str, str], dialect: str):
    from sqlalchemy import String, cast, func

    kind, value = who
    if kind == "email":
        return func.lower(cast(col, String)) == value
    digits = cast(col, String).regexp_replace("[^0-9]", "", flags="g" if dialect == "postgresql" else None)
    return digits.in_([value, "0" + value, "91" + value])


def _kinds(texts) -> list[str]:
    """Detector codes present in the person's own rows or lines. Codes only, never values."""
    return sorted(set().union(*(detect(t) for t in texts)))


def _real(insp, schemas, loc: str):
    """(schema, table, column) if the location names a real column, else None: never build SQL from it."""
    schema, _, rest = loc.partition(".")
    tname, _, cname = rest.rpartition(".")
    if schema not in schemas or tname not in insp.get_table_names(schema=schema) \
            or cname not in {c["name"] for c in insp.get_columns(tname, schema=schema)}:
        return None
    return schema, tname, cname


def find_sql(src: dict, who: tuple[str, str], locations: list[str]) -> dict[str, tuple[int, list[str]]]:
    from sqlalchemy import MetaData, Table, create_engine, func, inspect, select, text

    out = {}
    eng = create_engine(src["dsn"])
    try:
        insp = inspect(eng)
        schemas = set(insp.get_schema_names()) - SYSTEM_SCHEMAS
        with eng.connect() as conn:
            if stmt := READ_ONLY.get(eng.dialect.name):
                conn.execute(text(stmt))
            for loc in locations:
                if not (real := _real(insp, schemas, loc)):
                    continue  # gone since the scan, or not a real column
                schema, tname, cname = real
                t = Table(tname, MetaData(), schema=schema, autoload_with=conn)
                match = _sql_match(t.c[cname], who, eng.dialect.name)
                n = conn.execute(select(func.count()).select_from(t).where(match)).scalar_one()
                rows = conn.execute(select(t).where(match).limit(SAMPLE_ROWS)).all() if n else []
                out[loc] = (n, _kinds(str(v) for r in rows for v in r
                                      if v is not None and not isinstance(v, (bytes, bytearray, memoryview))))
    finally:
        eng.dispose()
    return out


def erase_sql(src: dict, who: tuple[str, str], locations: list[dict]) -> dict[str, int]:
    """Delete the person's rows, location by location. Returns {location: rows deleted} for the locations
    where the re-count matched; a location left out of the result was not touched."""
    from sqlalchemy import column, create_engine, delete, func, inspect, select, table

    if not erase_enabled(src):
        raise PermissionError("erasure is not switched on for this source")
    out = {}
    eng = create_engine(src["write_dsn"])
    try:
        insp = inspect(eng)
        schemas = set(insp.get_schema_names()) - SYSTEM_SCHEMAS
        for loc in locations:
            if not (real := _real(insp, schemas, loc["location"])):
                continue
            schema, tname, cname = real
            t, match = table(tname, schema=schema), _sql_match(column(cname), who, eng.dialect.name)
            with eng.begin() as conn:   # one transaction per location: all of it or nothing
                now = conn.execute(select(func.count()).select_from(t).where(match)).scalar_one()
                if now != loc["expected"] or not 0 < now <= MAX_ERASE:
                    continue        # changed since the search, or too wide: leave it for a person
                deleted = conn.execute(delete(t).where(match)).rowcount
                if deleted != now:
                    raise RuntimeError("deleted count differs from the re-count")   # rolls back
            out[loc["location"]] = deleted
    finally:
        eng.dispose()
    return out


def export_sql(src: dict, who: tuple[str, str], locations: list[str]) -> dict[str, list[dict]]:
    """The person's whole rows at each location (read-only login), for an access copy."""
    from sqlalchemy import MetaData, Table, create_engine, inspect, select, text

    out = {}
    eng = create_engine(src["dsn"])
    try:
        insp = inspect(eng)
        schemas = set(insp.get_schema_names()) - SYSTEM_SCHEMAS
        with eng.connect() as conn:
            if stmt := READ_ONLY.get(eng.dialect.name):
                conn.execute(text(stmt))
            for loc in locations:
                if not (real := _real(insp, schemas, loc)):
                    continue
                schema, tname, cname = real
                t = Table(tname, MetaData(), schema=schema, autoload_with=conn)
                q = select(t).where(_sql_match(t.c[cname], who, eng.dialect.name)).limit(MAX_EXPORT + 1)
                out[loc] = [dict(r._mapping) for r in conn.execute(q)]
    finally:
        eng.dispose()
    return out


def lines_files(src: dict, who: tuple[str, str], locations: list[str]) -> dict[str, list[str]]:
    root = Path(src["path"]).resolve()
    out = {}
    for loc in locations:
        p = (root / loc).resolve()
        if not p.is_relative_to(root) or not p.is_file() or p.stat().st_size > MAX_FILE_BYTES:
            continue
        with p.open("rb") as f:
            out[loc] = _matching_lines(f, who)
    return out


def lines_s3(src: dict, who: tuple[str, str], locations: list[str]) -> dict[str, list[str]]:
    import boto3

    s3 = boto3.client("s3", region_name=src.get("region"))
    out = {}
    for key in locations:
        if not key.startswith(src.get("prefix", "")):
            continue
        obj = s3.get_object(Bucket=src["bucket"], Key=key)
        if obj["ContentLength"] <= MAX_FILE_BYTES:
            out[key] = _matching_lines(obj["Body"].iter_lines(), who)
    return out


def find_files(src: dict, who: tuple[str, str], locations: list[str]) -> dict[str, tuple[int, list[str]]]:
    return {k: (len(v), _kinds(v[:SAMPLE_ROWS])) for k, v in lines_files(src, who, locations).items()}


def find_s3(src: dict, who: tuple[str, str], locations: list[str]) -> dict[str, tuple[int, list[str]]]:
    return {k: (len(v), _kinds(v[:SAMPLE_ROWS])) for k, v in lines_s3(src, who, locations).items()}


FINDERS = {"postgres": find_sql, "mysql": find_sql, "files": find_files, "s3": find_s3}
EXPORTERS = {"postgres": export_sql, "mysql": export_sql, "files": lines_files, "s3": lines_s3}


def write_copy(cfg: dict, job_id: str, records: list[dict]) -> dict:
    """Write the access copy into the client's export folder; return only its fingerprint and size."""
    folder = Path(cfg["export_dir"])
    if not folder.is_dir():
        raise FileNotFoundError("export_dir does not exist")
    data = json.dumps({"request": job_id, "created_at": datetime.now(timezone.utc).isoformat(),
                       "records": records}, default=str, ensure_ascii=False, indent=2).encode()
    fd = os.open(folder / f"access-{job_id}.json", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def run_job(cfg: dict, job: dict) -> dict:
    """One job -> the result payload. Errors name the source and the error type only."""
    ids = {"email": job["email"].strip().lower()}
    if job.get("phone"):
        ids["phone"] = re.sub(r"\D", "", job["phone"])
    action = job.get("action", "find")
    if action == "export" and not cfg.get("export_dir"):
        return {"matches": [], "error": "export_dir is not set in agent.toml"}
    matches, errors, copy = [], [], []
    for src in cfg.get("sources", []):
        for kind, value in ids.items():
            locs = [x for x in job["locations"] if x["source"] == src["name"] and x.get("kind", "email") == kind]
            if not locs:
                continue
            who, places, kinds = (kind, value), [x["location"] for x in locs], {}
            try:
                if action == "erase":
                    counts = erase_sql(src, who, locs)
                elif action == "export":
                    found = EXPORTERS[src["type"]](src, who, places)
                    found = {loc: recs for loc, recs in found.items() if len(recs) <= MAX_EXPORT}  # too wide: a person checks
                    copy += [{"source": src["name"], "location": loc, "matched_by": kind, "records": recs}
                             for loc, recs in found.items()]
                    counts = {loc: len(recs) for loc, recs in found.items()}
                else:
                    found = FINDERS[src["type"]](src, who, places)
                    counts, kinds = {loc: n for loc, (n, _) in found.items()}, {loc: k for loc, (_, k) in found.items()}
            except Exception as e:  # noqa: BLE001  one broken source must not stop the others
                errors.append(f"{src['name']}: {type(e).__name__}")
                continue
            matches += [{"source": src["name"], "location": loc, "kind": kind, "count": n,
                         **({"categories": kinds[loc]} if loc in kinds else {})} for loc, n in counts.items()]
    result = {"matches": matches, "error": None}
    if action == "export":
        try:
            result["file"] = write_copy(cfg, job["id"], copy)
        except OSError as e:
            errors.append(f"export_dir: {type(e).__name__}")
            result["matches"] = []      # nothing was handed over
    result["error"] = "; ".join(errors)[:200] or None
    return result
