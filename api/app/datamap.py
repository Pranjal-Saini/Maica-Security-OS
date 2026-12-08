"""Data map (declared processing vs. what agents discovered) and RoPA export."""
import csv
import io
from collections import defaultdict

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from .auth import AUDITOR, DPO, OWNER, ROLES, User, require
from .db import tenant_tx

router = APIRouter(tags=["data map"])
HOME_COUNTRY = "IN"  # ponytail: India-first; make it a tenant setting when non-Indian tenants arrive


@router.get("/data-map")
def data_map(user: User = Depends(require(*ROLES))):
    with tenant_tx(user) as c:
        return build_data_map(c)


def build_data_map(c) -> list[dict]:
    systems = c.execute("select id, name, kind, country, connected, connector, last_scan_at from systems order by name").fetchall()
    found = c.execute(
        "select f.system_id, d.id, d.name, d.code, d.sensitivity, count(*) as locations, sum(f.matches) as matches"
        " from findings f join data_categories d on d.id = f.data_category_id"
        " group by f.system_id, d.id order by d.name").fetchall()
    declared = c.execute(
        "select pa.system_id, d.id as category_id, d.name as category, pu.name as purpose, pu.legal_basis,"
        " p.name as processor, p.country as processor_country, p.contract_signed"
        " from processing_activities pa join data_categories d on d.id = pa.data_category_id"
        " join purposes pu on pu.id = pa.purpose_id left join processors p on p.id = pa.processor_id").fetchall()

    by_sys_found, by_sys_declared = defaultdict(list), defaultdict(list)
    for f in found:
        by_sys_found[f.pop("system_id")].append(f)
    for d in declared:
        by_sys_declared[d.pop("system_id")].append(d)

    out = []
    for s in systems:
        disc, decl = by_sys_found[s["id"]], by_sys_declared[s["id"]]
        declared_ids = {d["category_id"] for d in decl}
        risks = [{"type": "undeclared_data", "detail": f"{f['name']} found but no purpose recorded"}
                 for f in disc if f["id"] not in declared_ids]
        if s["country"] and s["country"] != HOME_COUNTRY:
            risks.append({"type": "stored_abroad", "detail": f"system located in {s['country']}"})
        for p in {(d["processor"], d["processor_country"], d["contract_signed"]) for d in decl if d["processor"]}:
            if p[1] and p[1] != HOME_COUNTRY:
                risks.append({"type": "processor_abroad", "detail": f"{p[0]} in {p[1]}"})
            if not p[2]:
                risks.append({"type": "no_processor_contract", "detail": p[0]})
        out.append({**s, "discovered": disc, "declared": decl, "risks": risks})
    return out


ROPA_COLUMNS = ["system", "system_country", "data_category", "sensitivity", "children", "purpose", "legal_basis",
                "processor", "processor_country", "processor_contract", "retention_days"]


def _cell(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s  # no spreadsheet formula injection


@router.get("/inventory")
def inventory(user: User = Depends(require(*ROLES))):
    """Every finding with where it is, who owns the system, and the category's sensitivity and retention."""
    with tenant_tx(user) as c:
        findings = c.execute(
            "select f.id, f.location, f.matches, f.sampled, f.first_seen, s.id as system_id, s.name as system,"
            " s.kind, s.owner_email, s.last_scan_at, d.id as category_id, d.name as category, d.code"
            " from findings f join systems s on s.id = f.system_id join data_categories d on d.id = f.data_category_id"
            " order by s.name, f.location, d.name").fetchall()
        categories = c.execute(
            "select d.id, d.name, d.code, d.sensitivity, d.children, d.retention_days,"
            " (select count(*) from findings f where f.data_category_id = d.id) as locations"
            " from data_categories d order by d.name").fetchall()
    return {"findings": findings, "categories": categories}


@router.get("/ropa.csv")
def ropa(user: User = Depends(require(OWNER, DPO, AUDITOR))):
    """Record of processing activities (GDPR Art. 30; DPDP data map evidence). Each export is audited."""
    with tenant_tx(user) as c:
        rows = ropa_rows(c)
        c.execute("select log_event('EXPORT', %s::jsonb)", ('{"report": "ropa", "rows": %d}' % len(rows),))
    return Response(ropa_csv(rows), media_type="text/csv",
                    headers={"content-disposition": "attachment; filename=ropa.csv"})


def ropa_rows(c) -> list[dict]:
    return c.execute(
        "select s.name as system, s.country as system_country, d.name as data_category, d.sensitivity,"
        " d.children, pu.name as purpose, pu.legal_basis, p.name as processor, p.country as processor_country,"
        " p.contract_signed as processor_contract, coalesce(pa.retention_days, d.retention_days) as retention_days"
        " from processing_activities pa join systems s on s.id = pa.system_id"
        " join data_categories d on d.id = pa.data_category_id join purposes pu on pu.id = pa.purpose_id"
        " left join processors p on p.id = pa.processor_id order by s.name, d.name, pu.name").fetchall()


def ropa_csv(rows) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(ROPA_COLUMNS)
    w.writerows([_cell(r[k]) for k in ROPA_COLUMNS] for r in rows)
    return buf.getvalue()
