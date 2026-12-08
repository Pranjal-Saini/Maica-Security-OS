"""Vendor hub (DPDP s.8(2), GDPR Art. 28): the processor register with what each vendor handles, its DPA
renewal date, a security questionnaire and a computed risk tier. Name, country, contract, contact,
services and DPA date are edited through /graph/processors; the questionnaire through this router.
"""
from datetime import date, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict

from .auth import DPO, OWNER, ROLES, User, require
from .db import tenant_tx

router = APIRouter(tags=["vendors"])

# Security due diligence. Wording is ours, not a legal text; extend with pilot feedback.
QUESTIONS = [
    {"id": "encryption", "text": "Encrypts our data at rest and in transit"},
    {"id": "access", "text": "Limits staff access to our data, with MFA and access logs"},
    {"id": "breach_notice", "text": "Tells us of a breach affecting our data within 24 hours"},
    {"id": "subprocessors", "text": "Lists its sub-processors and tells us before adding one"},
    {"id": "deletion", "text": "Deletes or returns our data when the contract ends, with proof"},
    {"id": "certification", "text": "Holds a current ISO 27001 or SOC 2 report"},
    {"id": "location", "text": "Keeps our data in India, or tells us where it is stored"},
    {"id": "training", "text": "Trains its staff in data protection every year"},
]
QIDS = {q["id"] for q in QUESTIONS}
RENEW_WITHIN = timedelta(days=30)


class QuestionnaireIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, Literal["yes", "partial", "no"]]


def assess(p: dict, sensitive: bool, today: date) -> dict:
    """Risk points with reasons; tier high at 5+, medium at 2+. Deliberately simple and explainable."""
    reasons = []
    def add(points, why):
        reasons.append({"points": points, "why": why})
    if not p["contract_signed"]:
        add(3, "no contract recorded")
    if p["dpa_expires_on"] and p["dpa_expires_on"] < today:
        add(3, f"DPA expired on {p['dpa_expires_on']}")
    elif p["dpa_expires_on"] and p["dpa_expires_on"] < today + RENEW_WITHIN:
        add(1, f"DPA expires on {p['dpa_expires_on']}")
    if p["country"] is None:
        add(1, "country unknown")
    elif p["country"] != "IN":
        add(2, f"data processed abroad ({p['country']})")
    if sensitive:
        add(2, "handles high-sensitivity data")
    answers = p["questionnaire"] or {}
    if not answers:
        add(2, "security questionnaire not done")
    for q in QUESTIONS:
        a = answers.get(q["id"])
        if a == "no":
            add(1, f"no: {q['text'].lower()}")
        elif a == "partial":
            add(0.5, f"partly: {q['text'].lower()}")
    score = sum(r["points"] for r in reasons)
    return {"score": score, "tier": "high" if score >= 5 else "medium" if score >= 2 else "low", "reasons": reasons}


def build_vendors(c, today: date | None = None) -> list[dict]:
    today = today or date.today()
    rows = c.execute(
        "select p.*, coalesce(array_agg(distinct d.name) filter (where d.name is not null), '{}') as categories,"
        " coalesce(array_agg(distinct s.name) filter (where s.name is not null), '{}') as systems,"
        " coalesce(bool_or(d.sensitivity = 'high' or d.children), false) as sensitive"
        " from processors p left join processing_activities pa on pa.processor_id = p.id"
        " left join data_categories d on d.id = pa.data_category_id left join systems s on s.id = pa.system_id"
        " group by p.id order by p.name").fetchall()
    return [{**{k: v for k, v in r.items() if k != "sensitive"}, "risk": assess(r, r["sensitive"], today)} for r in rows]


@router.get("/vendors")
def vendors(user: User = Depends(require(*ROLES))):
    with tenant_tx(user) as c:
        return build_vendors(c)


@router.get("/vendors/questions")
def questions(user: User = Depends(require(*ROLES))):
    return QUESTIONS


@router.put("/vendors/{vendor_id}/questionnaire")
def answer(vendor_id: UUID, body: QuestionnaireIn, user: User = Depends(require(OWNER, DPO))):
    if unknown := set(body.answers) - QIDS:
        raise HTTPException(422, f"unknown questions: {sorted(unknown)}")
    with tenant_tx(user) as c:
        row = c.execute("update processors set questionnaire = %s, reviewed_at = now() where id = %s returning id",
                        (Jsonb(body.answers), vendor_id)).fetchone()
        if not row:
            raise HTTPException(404, "not found")
        return next(v for v in build_vendors(c) if v["id"] == vendor_id)
