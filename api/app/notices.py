"""Notice builder (DPDP s.5) and consent collection sites.

A notice version holds every language. Drafts can be edited; published versions are immutable
(DB trigger), and consent records point at the version and language the person saw.
"""
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from psycopg.types.json import Jsonb

from . import crypto
from .auth import DPO, OWNER, ROLES, User, require
from .db import tenant_tx
from .public import rate_limit, site_ctx

router = APIRouter(tags=["notices"])
Lang = Annotated[str, Field(pattern=r"^[a-z]{2,3}$")]  # ISO 639 code: en, hi, ta, bn ...


class Text(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, Field(min_length=1, max_length=200)]
    body: Annotated[str, Field(min_length=1, max_length=50_000)]


class NoticeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: dict[Lang, Text]


def _content(body: NoticeIn) -> Jsonb:
    if "en" not in body.content:
        raise HTTPException(422, "an English version is required")
    return Jsonb({k: v.model_dump() for k, v in body.content.items()})


def _contacts(org: dict) -> list[str]:
    """Officer contacts from Settings, when recorded."""
    out = []
    for role, name, email in (("Data Protection Officer", org.get("dpo_name"), org.get("dpo_email")),
                              ("Grievance officer", org.get("grievance_name"), org.get("grievance_email"))):
        if name or email:
            out.append(f"{role}: {' '.join(x for x in (name, f'<{email}>' if email else None) if x)}.")
    return out


@router.post("/notices/draft")
def generate_draft(user: User = Depends(require(OWNER, DPO))):
    """English draft built from the data map: every purpose with its data categories and legal basis.
    Wording needs legal review; edit before saving."""
    with tenant_tx(user) as c:
        rows = c.execute(
            "select pu.name, pu.description, pu.legal_basis,"
            " coalesce(array_agg(distinct d.name) filter (where d.name is not null), '{}') as categories"
            " from purposes pu left join processing_activities pa on pa.purpose_id = pu.id"
            " left join data_categories d on d.id = pa.data_category_id group by pu.id order by pu.name").fetchall()
        org = c.execute("select legal_name, dpo_name, dpo_email, grievance_name, grievance_email from org_settings").fetchone() or {}
    basis = {"consent": "your consent", "legitimate_use": "a legitimate use permitted by law"}
    lines = ["We collect and use the following personal data, for these purposes:", ""]
    for r in rows:
        cats = ", ".join(r["categories"]) or "no data categories recorded yet"
        lines.append(f"- {r['name']}: {cats}. Basis: {basis.get(r['legal_basis'], r['legal_basis'].replace('_', ' '))}.")
        if r["description"]:
            lines.append(f"  {r['description']}")
    lines += ["", "Where we rely on your consent, you can withdraw it at any time, as easily as you gave it, "
              "from the privacy choices link on our site.",
              "You can ask to access, correct or erase your data, nominate someone to act for you, "
              "or raise a grievance through our privacy request portal.",
              *_contacts(org),
              "If you are not satisfied with our response, you can complain to the Data Protection Board of India."]
    return {"content": {"en": {"title": "Privacy notice", "body": "\n".join(lines)}}}


@router.post("/notices", status_code=201)
def create_notice(body: NoticeIn, user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        return c.execute(
            "insert into notices (version, content, created_by)"
            " values ((select coalesce(max(version), 0) + 1 from notices), %s, %s) returning *",
            (_content(body), user.sub)).fetchone()


@router.patch("/notices/{notice_id}")
def update_notice(notice_id: UUID, body: NoticeIn, user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        row = c.execute("update notices set content = %s where id = %s returning *",
                        (_content(body), notice_id)).fetchone()
    if not row:
        raise HTTPException(404, "not found")
    return row


@router.post("/notices/{notice_id}/publish")
def publish_notice(notice_id: UUID, user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        row = c.execute("update notices set published_at = now() where id = %s and published_at is null returning *",
                        (notice_id,)).fetchone()
    if not row:
        raise HTTPException(409, "not found or already published")
    return row


@router.get("/notices")
def list_notices(user: User = Depends(require(*ROLES))):
    with tenant_tx(user) as c:
        return c.execute("select * from notices order by version desc").fetchall()


# ---- consent collection sites -----------------------------------------------------------

class SiteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(min_length=1, max_length=200)]
    allowed_origins: list[Annotated[str, Field(pattern=r"^https?://[^/\s]+$")]] = []


@router.post("/sites", status_code=201)
def create_site(body: SiteIn, user: User = Depends(require(OWNER, DPO))):
    """The secret signs principal tokens on the client's backend. It is shown once."""
    secret = secrets.token_urlsafe(32)
    with tenant_tx(user) as c:
        row = c.execute("insert into sites (name, allowed_origins, secret_enc) values (%s, %s, %s)"
                        " returning id, name, allowed_origins, created_at",
                        (body.name, body.allowed_origins, crypto.encrypt(user.tenant_id, secret))).fetchone()
    return {**row, "site_key": row["id"], "secret": secret}


class RotateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    overlap_hours: Annotated[int, Field(ge=0, le=720)] = 168  # 0 after a leak: the old secret stops at once


@router.post("/sites/{site_id}/rotate-secret")
def rotate_site_secret(site_id: UUID, body: RotateIn, user: User = Depends(require(OWNER, DPO))):
    """New signing secret, shown once. The old one keeps verifying for overlap_hours so the client
    can update its backends; a rotation during an earlier overlap drops the older secret."""
    secret = secrets.token_urlsafe(32)
    keep = body.overlap_hours > 0
    with tenant_tx(user) as c:
        row = c.execute(
            "update sites set previous_secret_enc = case when %s then secret_enc end,"
            " previous_expires_at = case when %s then now() + make_interval(hours => %s) end,"
            " secret_enc = %s where id = %s returning id, previous_expires_at",
            (keep, keep, body.overlap_hours, crypto.encrypt(user.tenant_id, secret), site_id)).fetchone()
    if not row:
        raise HTTPException(404, "not found")
    return {"site_key": row["id"], "secret": secret, "previous_valid_until": row["previous_expires_at"]}


@router.get("/sites")
def list_sites(user: User = Depends(require(*ROLES))):
    with tenant_tx(user) as c:
        return c.execute("select id, name, allowed_origins, created_at,"
                         " case when previous_expires_at > now() then previous_expires_at end as previous_valid_until"
                         " from sites order by created_at").fetchall()


# ---- public -----------------------------------------------------------------------------

@router.get("/public/{site_key}/notice", tags=["public"])
def public_notice(site_key: UUID, request: Request, lang: str = "en"):
    """Latest published notice in the requested language (English fallback) plus the purposes
    that need consent, for the banner."""
    rate_limit(request, "notice", 120, 60)
    site = site_ctx(site_key, request)
    with tenant_tx(site.user) as c:
        n = c.execute("select id, version, content from notices where published_at is not null"
                      " order by version desc limit 1").fetchone()
        purposes = c.execute("select id, name, description from purposes where legal_basis = 'consent'"
                             " order by name").fetchall()
    if not n:
        raise HTTPException(404, "no published notice")
    language = lang if lang in n["content"] else "en"
    return {"notice_id": n["id"], "version": n["version"], "language": language,
            "languages": sorted(n["content"]), **n["content"][language], "purposes": purposes}
