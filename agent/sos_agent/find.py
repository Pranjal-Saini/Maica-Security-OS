"""Find one person's records for a rights request. The control plane sends the requester's email and
the locations where this agent earlier found email addresses; the agent counts matching rows or lines
there and returns only (source, location, count). The email stays in memory and is never logged.

Locations from the control plane are treated as untrusted: a SQL location must name a table and
column that really exist (checked against the database's own catalogue, then quoted by SQLAlchemy),
and a file location must resolve inside the configured folder.
"""
from pathlib import Path

from .connectors import READ_ONLY, SYSTEM_SCHEMAS

MAX_FILE_BYTES = 50_000_000


def _count_lines(lines, needle: str) -> int:
    return sum(1 for ln in lines if needle in ln.decode("utf-8", errors="ignore").lower())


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
                schema, _, rest = loc.partition(".")
                tname, _, cname = rest.rpartition(".")
                if schema not in schemas or tname not in insp.get_table_names(schema=schema) \
                        or cname not in {c["name"] for c in insp.get_columns(tname, schema=schema)}:
                    continue  # gone since the scan, or not a real column: never build SQL from it
                c = column(cname)
                q = select(func.count()).select_from(table(tname, schema=schema)).where(func.lower(cast(c, String)) == email)
                out[loc] = conn.execute(q).scalar_one()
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
    matches, errors = [], []
    for src in cfg.get("sources", []):
        locs = [x["location"] for x in job["locations"] if x["source"] == src["name"]]
        if not locs:
            continue
        try:
            counts = FINDERS[src["type"]](src, email, locs)
        except Exception as e:  # noqa: BLE001  one broken source must not stop the others
            errors.append(f"{src['name']}: {type(e).__name__}")
            continue
        matches += [{"source": src["name"], "location": loc, "count": n} for loc, n in counts.items()]
    return {"matches": matches, "error": "; ".join(errors)[:200] or None}
