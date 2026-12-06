"""Connectors read samples from a client system. Each yields (location, [text samples]).

Samples stay in memory inside the agent; only counts derived from them leave (see scan.py).
"""
from pathlib import Path

SAMPLE_ROWS = 200        # ponytail: first N rows, not a random sample; use TABLESAMPLE when skew matters
MAX_BYTES = 1_000_000    # per file / object
TEXT_EXT = {".txt", ".csv", ".tsv", ".json", ".jsonl", ".log", ".md", ".xml", ".html", ".yaml", ".yml"}
SYSTEM_SCHEMAS = {"information_schema", "pg_catalog", "pg_toast", "mysql", "performance_schema", "sys"}
READ_ONLY = {  # belt and braces on top of read-only credentials
    "postgresql": "set session characteristics as transaction read only",
    "mysql": "set session transaction read only",
}


def sql_source(src):
    from sqlalchemy import Integer, String, column, create_engine, inspect, select, table, text

    eng = create_engine(src["dsn"])
    try:
        insp = inspect(eng)
        with eng.connect() as conn:
            if stmt := READ_ONLY.get(eng.dialect.name):
                conn.execute(text(stmt))
            for schema in src.get("schemas") or insp.get_schema_names():
                if schema in SYSTEM_SCHEMAS:
                    continue
                for tname in insp.get_table_names(schema=schema):
                    for col in insp.get_columns(tname, schema=schema):
                        if not isinstance(col["type"], (String, Integer)):
                            continue
                        c = column(col["name"])
                        q = select(c).select_from(table(tname, schema=schema)).where(c.is_not(None)).limit(SAMPLE_ROWS)
                        values = [str(v) for v in conn.execute(q).scalars()]
                        if values:
                            yield f"{schema}.{tname}.{col['name']}", values
    finally:
        eng.dispose()


def _lines(data: bytes) -> list[str]:
    return [ln for ln in data.decode("utf-8", errors="ignore").splitlines() if ln.strip()][:SAMPLE_ROWS]


def files_source(src):
    # ponytail: text formats only; PDFs and Office files need Apache Tika (planned).
    root = Path(src["path"])
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in TEXT_EXT:
            with p.open("rb") as f:
                if lines := _lines(f.read(MAX_BYTES)):
                    yield p.relative_to(root).as_posix(), lines


def s3_source(src):
    import boto3  # credentials come from the agent host's standard AWS config, never from us

    s3 = boto3.client("s3", region_name=src.get("region"))
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=src["bucket"], Prefix=src.get("prefix", "")):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if Path(key).suffix.lower() in TEXT_EXT:
                body = s3.get_object(Bucket=src["bucket"], Key=key, Range=f"bytes=0-{MAX_BYTES - 1}")["Body"].read()
                if lines := _lines(body):
                    yield key, lines


# source type -> (connector, system kind reported to the control plane)
CONNECTORS = {
    "postgres": (sql_source, "database"),
    "mysql": (sql_source, "database"),
    "files": (files_source, "file_store"),
    "s3": (s3_source, "file_store"),
}
