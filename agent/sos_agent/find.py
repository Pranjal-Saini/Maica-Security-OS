"""Find one person's records for a rights request. The control plane sends the requester's email and
the locations where this agent earlier found email addresses; the agent counts matching rows or lines
there and returns only (source, location, count). The email stays in memory and is never logged.

Erasure (D72) is off unless the client switches it on for a source, in agent.toml:
    actions = ["erase"]
    write_dsn = "${CRM_WRITE_DSN}"     # a separate login allowed to delete; the scan login stays read-only
The control plane sends an 'erase' job only after a DPO approves it, listing each location and how many
records the search found there. For each location, in its own transaction, the agent counts again and
deletes only if the count is unchanged and at most MAX_ERASE; otherwise it changes nothing.

Locations from the control plane are treated as untrusted: a SQL location must name a table and
column that really exist (checked against the database's own catalogue, then quoted by SQLAlchemy),
and a file location must resolve inside the configured folder.
"""
from pathlib import Path

from .connectors import READ_ONLY, SYSTEM_SCHEMAS

MAX_FILE_BYTES = 50_000_000
MAX_ERASE = 100   # per location: more than this means the match is wider than one person


def erase_enabled(src: dict) -> bool:
    return src.get("type") in ("postgres", "mysql") and "erase" in src.get("actions", []) and bool(src.get("write_dsn"))


def _count_lines(lines, needle: str) -> int:
    return sum(1 for ln in lines if needle in ln.decode("utf-8", errors="ignore").lower())


def _real(insp, schemas, loc: str):
    """(schema, table, column) if the location names a real column, else None: never build SQL from it."""
    schema, _, rest = loc.partition(".")
    tname, _, cname = rest.rpartition(".")
    if schema not in schemas or tname not in insp.get_table_names(schema=schema) \
            or cname not in {c["name"] for c in insp.get_columns(tname, schema=schema)}:
        return None
    return schema, tname, cname


def find_sql(src: dict, email: str, locations: list[str]) -> dict[str, int]:
    from sqlalchemy import String, cast, column, create_engine, func, inspect, select, table, text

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
                q = select(func.count()).select_from(table(tname, schema=schema)).where(
                    func.lower(cast(column(cname), String)) == email)
                out[loc] = conn.execute(q).scalar_one()
    finally:
        eng.dispose()
    return out


def erase_sql(src: dict, email: str, locations: list[dict]) -> dict[str, int]:
    """Delete the person's rows, location by location. Returns {location: rows deleted} for the locations
    where the re-count matched; a location left out of the result was not touched."""
    from sqlalchemy import String, cast, column, create_engine, delete, func, inspect, select, table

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
            t, match = table(tname, schema=schema), func.lower(cast(column(cname), String)) == email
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


def find_files(src: dict, email: str, locations: list[str]) -> dict[str, int]:
    root = Path(src["path"]).resolve()
    out = {}
    for loc in locations:
        p = (root / loc).resolve()
        if not p.is_relative_to(root) or not p.is_file() or p.stat().st_size > MAX_FILE_BYTES:
            continue
        with p.open("rb") as f:
            out[loc] = _count_lines(f, email)
    return out


def find_s3(src: dict, email: str, locations: list[str]) -> dict[str, int]:
    import boto3

    s3 = boto3.client("s3", region_name=src.get("region"))
    out = {}
    for key in locations:
        if not key.startswith(src.get("prefix", "")):
            continue
        obj = s3.get_object(Bucket=src["bucket"], Key=key)
        if obj["ContentLength"] <= MAX_FILE_BYTES:
            out[key] = _count_lines(obj["Body"].iter_lines(), email)
    return out


FINDERS = {"postgres": find_sql, "mysql": find_sql, "files": find_files, "s3": find_s3}


def run_job(cfg: dict, job: dict) -> dict:
    """One job -> the result payload. Errors name the source and the error type only."""
    email = job["email"].strip().lower()
    erase = job.get("action") == "erase"
    matches, errors = [], []
    for src in cfg.get("sources", []):
        locs = [x for x in job["locations"] if x["source"] == src["name"]]
        if not locs:
            continue
        try:
            if erase:
                counts = erase_sql(src, email, locs)
            else:
                counts = FINDERS[src["type"]](src, email, [x["location"] for x in locs])
        except Exception as e:  # noqa: BLE001  one broken source must not stop the others
            errors.append(f"{src['name']}: {type(e).__name__}")
            continue
        matches += [{"source": src["name"], "location": loc, "count": n} for loc, n in counts.items()]
    return {"matches": matches, "error": "; ".join(errors)[:200] or None}
