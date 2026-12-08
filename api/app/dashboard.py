"""Readiness dashboard and the evidence pack.

Readiness per duty = the latest self-assessment, overridden wherever the platform has live evidence
(a published notice, overdue requests, a breach drill...). Evidence beats self-assessment both ways.
"""
import csv
import hashlib
import io
import json
import zipfile
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from . import evidence, readiness, vendors
from .auth import DPO, OWNER, ROLES, User, require
from .datamap import build_data_map, ropa_csv, ropa_rows
from .db import tenant_tx

router = APIRouter(tags=["dashboard"])
DPDP_DATE = date(2027, 5, 13)
DUTY_IDS = {q["id"] for q in readiness.QUESTIONS}


def live_evidence(c) -> dict[str, tuple[str, str]]:
    """duty id -> (answer, why) for duties the platform can check itself."""
    one = lambda q, *a: c.execute(q, a).fetchone()  # noqa: E731
    ev = {}

    systems = one("select count(*) as n from systems")["n"]
    undeclared = sum(1 for s in build_data_map(c) for r in s["risks"] if r["type"] == "undeclared_data")
    if systems == 0:
        ev["data_map"] = ("no", "no systems in the data map yet")
    elif undeclared:
        ev["data_map"] = ("partial", f"{undeclared} data categories found with no purpose recorded")
    else:
        ev["data_map"] = ("yes", f"{systems} systems mapped, nothing undeclared")

    published = one("select count(*) as n from notices where published_at is not null")["n"]
    ev["notice"] = ("yes", "a notice is published") if published else ("no", "no published notice")

    consent_purposes = one("select count(*) as n from purposes where legal_basis = 'consent'")["n"]
    sites = one("select count(*) as n from sites")["n"]
    if consent_purposes:
        ev["consent"] = (("yes", "consent purposes, a published notice and a collection site exist")
                         if published and sites else ("partial", "consent purposes exist but no published notice or site"))

    overdue = one("select count(*) as n from cases where status = 'open' and due_at < now()")["n"]
    if not sites:
        ev["rights"] = ("no", "no site, so no rights portal is live")
    elif overdue:
        ev["rights"] = ("partial", f"{overdue} rights requests are overdue")
    else:
        ev["rights"] = ("yes", "rights portal live, nothing overdue")

    late = one("select count(*) as n from breaches where board_reported_at is null"
               " and now() > aware_at + interval '72 hours' and not is_drill")["n"]
    handled = one("select count(*) as n from breaches where board_reported_at <= aware_at + interval '72 hours'"
                  " and created_at > now() - interval '365 days'")["n"]
    if late:
        ev["breach"] = ("no", f"{late} real breaches missed the 72-hour Board report")
    elif handled:
        ev["breach"] = ("yes", "a breach or drill was reported within 72 hours in the last year")
    else:
        ev["breach"] = ("partial", "no breach drill run yet")

    procs = one("select count(*) as n, count(*) filter (where not contract_signed) as unsigned,"
                " count(*) filter (where dpa_expires_on < current_date) as expired from processors")
    if procs["n"]:
        ev["processors"] = (("partial", f"{procs['unsigned']} processors have no contract recorded") if procs["unsigned"]
                            else ("partial", f"{procs['expired']} processor contracts have expired") if procs["expired"]
                            else ("yes", "every processor has a current contract recorded"))

    unknown = one("select (select count(*) from systems where country is null)"
                  " + (select count(*) from processors where country is null) as n")["n"]
    if systems:
        ev["transfers"] = (("partial", f"{unknown} systems or processors have no country") if unknown
                           else ("yes", "every system and processor has a country"))
    return ev


def build_readiness(c) -> dict:
    latest = c.execute("select answers, created_at from assessments order by created_at desc limit 1").fetchone()
    self_answers = latest["answers"] if latest else {}
    owners = {r["duty"]: r["owner_email"] for r in c.execute("select duty, owner_email from duty_owners")}
    ev = live_evidence(c)
    merged, duties = {}, []
    for q in readiness.QUESTIONS:
        own = self_answers.get(q["id"])
        answer, why = ev.get(q["id"], (own or "no", "self-assessed" if own else "not assessed yet"))
        merged[q["id"]] = answer
        duties.append({"id": q["id"], "duty": q["duty"], "ref": q["ref"], "module": q["module"],
                       "self_assessed": own, "status": answer, "why": why,
                       "source": "evidence" if q["id"] in ev else "self", "owner": owners.get(q["id"])})
    result = readiness.score(merged)
    return {"score": result["score"], "assessed_at": latest["created_at"] if latest else None, "duties": duties,
            "gaps": [{"id": g["id"], "duty": g["duty"], "status": g["answer"], "owner": owners.get(g["id"])}
                     for g in result["gaps"]]}


def build_overview(c) -> dict:
    """Everything on the overview screen; also the weekly digest (app/digest.py)."""
    r = build_readiness(c)
    deadlines = c.execute(
        "select 'breach' as kind, id, title as label, aware_at + interval '72 hours' as due_at, is_drill"
        " from breaches where board_reported_at is null and status <> 'closed'"
        " union all select 'rights_request', id, kind, due_at, false from cases where status = 'open'"
        " order by due_at limit 20").fetchall()
    counts = c.execute(
        "select (select count(*) from systems) as systems, (select count(*) from findings) as findings,"
        " (select count(*) from cases where status = 'open') as open_requests,"
        " (select count(*) from cases where status = 'open' and due_at < now()) as overdue_requests,"
        " (select count(*) from breaches where status <> 'closed' and not is_drill) as open_breaches,"
        " (select count(*) from agents where revoked_at is null) as agents").fetchone()
    return {"readiness": r, "deadlines": deadlines, "counts": counts,
            "days_to_dpdp": (DPDP_DATE - datetime.now(timezone.utc).date()).days}


@router.get("/dashboard")
def dashboard(user: User = Depends(require(*ROLES))):
    with tenant_tx(user) as c:
        return build_overview(c)


class OwnerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner_email: Annotated[str, Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")]


@router.put("/dashboard/owners/{duty}")
def set_owner(duty: str, body: OwnerIn, user: User = Depends(require(OWNER, DPO))):
    if duty not in DUTY_IDS:
        raise HTTPException(404, "unknown duty")
    with tenant_tx(user) as c:
        return c.execute("insert into duty_owners (duty, owner_email) values (%s, %s) on conflict (tenant_id, duty)"
                         " do update set owner_email = excluded.owner_email returning duty, owner_email",
                         (duty, body.owner_email)).fetchone()


# ---- evidence pack ----------------------------------------------------------------------

def _json(obj) -> bytes:
    return json.dumps(obj, indent=2, default=str, ensure_ascii=False).encode()


@router.get("/evidence-pack")
def evidence_pack(user: User = Depends(require(OWNER, DPO, "auditor"))):
    """One zip for an auditor or the Board: readiness, data map, RoPA, notices, consent totals, rights,
    vendor and breach registers (no requester identities), the evidence locker's files, and the audit log. manifest.json lists a SHA-256
    for every file plus the audit chain head, so later tampering with the pack is detectable."""
    from .main import verify_chain  # main imports this module

    with tenant_tx(user) as c:
        audit = c.execute("select id, at, entry, prev_hash, hash from audit_log order by id").fetchall()
        cases = c.execute(
            "select k.id, k.kind, k.status, k.created_at, k.verified_at, k.due_at, k.closed_at,"
            " (k.status = 'open' and k.due_at < now()) as overdue,"
            " count(t.id) as tasks, count(t.id) filter (where t.status <> 'open') as tasks_closed"
            " from cases k left join case_tasks t on t.case_id = k.id where k.status <> 'unverified'"
            " group by k.id order by k.created_at").fetchall()
        files = {
            "readiness.json": _json(build_readiness(c)),
            "data-map.json": _json(build_data_map(c)),
            "ropa.csv": ropa_csv(ropa_rows(c)).encode(),
            "notices.json": _json(c.execute("select version, content, created_at, published_at from notices"
                                            " order by version").fetchall()),
            "consent-summary.json": _json(c.execute(
                "select p.name as purpose, count(*) filter (where s.granted) as granted,"
                " count(*) filter (where not s.granted) as withdrawn_or_refused from purposes p left join"
                " (select distinct on (principal_hash, purpose_id) purpose_id, granted from consents"
                "  order by principal_hash, purpose_id, id desc) s on s.purpose_id = p.id"
                " where p.legal_basis = 'consent' group by p.name order by p.name").fetchall()),
            "vendors.json": _json(vendors.build_vendors(c)),
            "breaches.json": _json(c.execute(
                "select id, title, severity, status, is_drill, aware_at, aware_at + interval '72 hours' as board_due_at,"
                " board_intimated_at, people_notified_at, board_reported_at, closed_at, affected_count, checklist"
                " from breaches order by aware_at").fetchall()),
        }
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=["id", "kind", "status", "created_at", "verified_at", "due_at", "closed_at",
                                            "overdue", "tasks", "tasks_closed"])
        w.writeheader()
        w.writerows(cases)
        files["rights-requests.csv"] = buf.getvalue().encode()
        files["audit-log.jsonl"] = b"".join(
            json.dumps({"id": a["id"], "at": a["at"], "entry": a["entry"], "prev_hash": bytes(a["prev_hash"]).hex()
                        if a["prev_hash"] else None, "hash": bytes(a["hash"]).hex()}, default=str).encode() + b"\n"
            for a in audit)
        for e in c.execute("select id, filename, content_enc from evidence_files order by created_at").fetchall():
            files[f"evidence/{e['id']}-{evidence.safe_name(e['filename'])}"] = evidence.read_file(c, user.tenant_id, e)
        chain = verify_chain(audit)
        tenant = c.execute("select id, name from tenants").fetchone()
        c.execute("select log_event('EXPORT', %s::jsonb)", (json.dumps({"report": "evidence_pack", "files": len(files)}),))

    manifest = {"tenant": tenant, "generated_at": datetime.now(timezone.utc), "generated_by": user.sub,
                "audit_chain": {**chain, "head_hash": bytes(audit[-1]["hash"]).hex() if audit else None},
                "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
        z.writestr("manifest.json", _json(manifest))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    return Response(out.getvalue(), media_type="application/zip",
                    headers={"content-disposition": f"attachment; filename=evidence-pack-{stamp}.zip"})
