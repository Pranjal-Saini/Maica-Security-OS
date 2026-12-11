import hashlib
import json
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import sql
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict

from . import agents, ai, alerts, breach, consent, dashboard, datamap, evidence, find, notices, policies, readiness, rights, settings, vendors
from .auth import ANALYST, AUDITOR, DPO, OWNER, ROLES, SYSTEM_OWNER, User, current_user, require
from .db import pool, tenant_tx


@asynccontextmanager
async def lifespan(app):
    pool.open()
    yield
    pool.close()


app = FastAPI(title="Security OS API", version="0.1.0", lifespan=lifespan)

READ = tuple(ROLES)
# ponytail: system_owner may edit any system in the tenant; scope to owned systems when ownership lands.
WRITE = (OWNER, DPO, ANALYST, SYSTEM_OWNER)
GOVERN = (OWNER, DPO, AUDITOR)


# Constraint violations are client errors: the DB is the validator for required fields,
# enums, formats and cross-tenant references.
@app.exception_handler(psycopg.errors.IntegrityError)
@app.exception_handler(psycopg.errors.DataError)
async def db_validation_error(request: Request, exc: psycopg.Error):
    return JSONResponse({"detail": exc.diag.message_primary}, status_code=422)


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/me")
def me(user: User = Depends(current_user)):
    return {"sub": user.sub, "tenant_id": user.tenant_id, "roles": sorted(user.roles)}


# ---- Compliance graph: one generic CRUD router per entity -----------------------------
# Fields are optional here; NOT NULL and CHECK constraints in the migration enforce what is
# required. tenant_id is not a field: the DB fills it from the token's tenant.

class Entity(BaseModel):
    model_config = ConfigDict(extra="forbid")


class System(Entity):
    name: str | None = None
    kind: str | None = None
    owner_email: str | None = None
    country: str | None = None
    connected: bool | None = None


class DataCategory(Entity):
    name: str | None = None
    sensitivity: str | None = None
    children: bool | None = None
    retention_days: int | None = None


class Purpose(Entity):
    name: str | None = None
    description: str | None = None
    legal_basis: str | None = None


class Processor(Entity):
    name: str | None = None
    country: str | None = None
    contract_signed: bool | None = None
    services: str | None = None
    contact_email: str | None = None
    dpa_expires_on: date | None = None


class ProcessingActivity(Entity):
    system_id: UUID | None = None
    data_category_id: UUID | None = None
    purpose_id: UUID | None = None
    processor_id: UUID | None = None
    retention_days: int | None = None


def graph_router(slug: str, table: str, Model: type[Entity]) -> APIRouter:
    r = APIRouter(prefix=f"/graph/{slug}", tags=["compliance graph"])
    t = sql.Identifier(table)

    def fields(body: Entity) -> dict:
        data = body.model_dump(exclude_unset=True)
        if not data:
            raise HTTPException(422, "empty body")
        return data

    @r.get("")
    def list_rows(user: User = Depends(require(*READ))):
        with tenant_tx(user) as c:
            return c.execute(sql.SQL("select * from {} order by created_at").format(t)).fetchall()  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query

    @r.post("", status_code=201)
    def create(body: Model, user: User = Depends(require(*WRITE))):
        d = fields(body)
        q = sql.SQL("insert into {} ({}) values ({}) returning *").format(
            t, sql.SQL(", ").join(map(sql.Identifier, d)), sql.SQL(", ").join(sql.Placeholder() * len(d)))
        with tenant_tx(user) as c:
            return c.execute(q, list(d.values())).fetchone()  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query

    @r.patch("/{row_id}")
    def update(row_id: UUID, body: Model, user: User = Depends(require(*WRITE))):
        d = fields(body)
        q = sql.SQL("update {} set {} where id = %s returning *").format(
            t, sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k)) for k in d))
        with tenant_tx(user) as c:
            row = c.execute(q, [*d.values(), row_id]).fetchone()  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
        if not row:
            raise HTTPException(404, "not found")
        return row

    @r.delete("/{row_id}", status_code=204)
    def delete(row_id: UUID, user: User = Depends(require(*WRITE))):
        with tenant_tx(user) as c:
            if not c.execute(sql.SQL("delete from {} where id = %s returning id").format(t), [row_id]).fetchone():  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
                raise HTTPException(404, "not found")

    return r


for _slug, _table, _model in [
    ("systems", "systems", System),
    ("data-categories", "data_categories", DataCategory),
    ("purposes", "purposes", Purpose),
    ("processors", "processors", Processor),
    ("processing-activities", "processing_activities", ProcessingActivity),
]:
    app.include_router(graph_router(_slug, _table, _model))
for _r in (agents, datamap, notices, consent, rights, breach, dashboard, settings, evidence, find, vendors, alerts, policies, ai):
    app.include_router(_r.router)

# Auth is bearer tokens, never cookies, so open CORS adds no ambient-credential risk; it lets the
# consent SDK call /public/* from client sites. Per-site origin checks live in app/public.py.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],  # nosemgrep: python.fastapi.security.wildcard-cors.wildcard-cors
                   allow_headers=["content-type", "authorization"], expose_headers=["content-disposition"])
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
_SDK = Path(__file__).resolve().parents[2] / "sdk"
if _SDK.is_dir():  # dev convenience; in production the SDK is served from a CDN
    app.mount("/sdk", StaticFiles(directory=_SDK / "src"), name="sdk")


# ---- Readiness assessment --------------------------------------------------------------

class AssessmentIn(BaseModel):
    answers: dict[str, str]


@app.get("/readiness/questions", tags=["readiness"])
def questions(user: User = Depends(require(*READ))):
    return readiness.QUESTIONS


@app.post("/readiness/assessments", status_code=201, tags=["readiness"])
def submit_assessment(body: AssessmentIn, user: User = Depends(require(OWNER, DPO))):
    try:
        result = readiness.score(body.answers)
    except ValueError as e:
        raise HTTPException(422, str(e))
    with tenant_tx(user) as c:
        row = c.execute("insert into assessments (answers, score, created_by) values (%s, %s, %s)"
                        " returning id, created_at", (Jsonb(body.answers), result["score"], user.sub)).fetchone()
    return {**row, **result}


@app.get("/readiness/assessments/latest", tags=["readiness"])
def latest_assessment(user: User = Depends(require(*GOVERN))):
    with tenant_tx(user) as c:
        row = c.execute("select * from assessments order by created_at desc limit 1").fetchone()
    if not row:
        raise HTTPException(404, "no assessment yet")
    return {**row, **readiness.score(row["answers"])}


# ---- Audit log -------------------------------------------------------------------------

@app.get("/audit", tags=["audit"])
def audit_entries(limit: int = 100, before: int | None = None, table: str | None = None,
                  user: User = Depends(require(*GOVERN))):
    """Newest first. Page with  before=<smallest id seen>;  table=cases  narrows to one table."""
    with tenant_tx(user) as c:
        rows = c.execute("select id, at, entry from audit_log where (%s::bigint is null or id < %s)"
                         " and (%s::text is null or entry::jsonb->>'table' = %s) order by id desc limit %s",
                         (before, before, table, table, min(max(limit, 1), 1000))).fetchall()
    return [{"id": r["id"], "at": r["at"], **json.loads(r["entry"])} for r in rows]


@app.get("/audit/verify", tags=["audit"])
def audit_verify(user: User = Depends(require(*GOVERN))):
    # ponytail: re-hashes the whole chain per call; add signed checkpoints when chains get long.
    with tenant_tx(user) as c:
        rows = c.execute("select id, entry, prev_hash, hash from audit_log order by id").fetchall()
    return verify_chain(rows)


def verify_chain(rows) -> dict:
    prev = None
    for r in rows:
        expected = hashlib.sha256((prev or b"") + r["entry"].encode()).digest()
        if r["prev_hash"] != prev or r["hash"] != expected:
            return {"ok": False, "entries": len(rows), "broken_at": r["id"]}
        prev = r["hash"]
    return {"ok": True, "entries": len(rows), "broken_at": None}
