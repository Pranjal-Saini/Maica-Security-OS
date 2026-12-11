"""Optional AI writing help (D79, open question 22). Off unless an Owner saves the company's own Claude API
key in Settings, so each company pays for its own use. First task: a plain-language draft of the reply to
a rights request, which the DPO checks and edits before sending.

Metadata only (CLAUDE.md): the request type, its dates, and each system's name and outcome. Never the
requester's email or phone, their message, the values they asked to correct, or task notes (staff type
free text there). What was sent is recorded in the audit log, so it can be shown later.
"""
import json
from uuid import UUID

import anthropic
from fastapi import APIRouter, Depends, HTTPException

from . import crypto
from .auth import DPO, OWNER, User, require
from .db import tenant_tx

router = APIRouter(tags=["ai"])
MODEL = "claude-opus-5-5"
SYSTEM = (
    "You draft replies from a company's privacy team to a person who made a data rights request under India's "
    "DPDP Act (and, where relevant, GDPR). Write in very plain, warm, short English that anyone can follow. "
    "Say what was asked, what was done in each system, and how to raise a grievance if they are not satisfied. "
    "You are given facts only, never the person's name: open with 'Dear requester' and leave [placeholders] for "
    "anything you are not given, such as names or dates of a call. Do not invent facts, laws, deadlines or "
    "promises. Reply with the letter text only.")
OUTCOME = {"done": "dealt with", "not_found": "no records about the person were found", "open": "still being checked"}


def _facts(c, case_id) -> dict:
    case = c.execute("select kind, status, verified_at, due_at from cases where id = %s", (case_id,)).fetchone()
    if not case:
        raise HTTPException(404, "not found")
    systems = c.execute("select s.name, t.status from case_tasks t join systems s on s.id = t.system_id"
                        " where t.case_id = %s order by s.name", (case_id,)).fetchall()
    done = {r["name"]: r["action"] for r in c.execute(   # what the agent did, by system: no counts or columns
        "select distinct s.name, j.action from case_matches m join find_jobs j on j.id = m.job_id"
        " join systems s on s.id = m.system_id where m.case_id = %s and j.action <> 'find' and m.matches > 0",
        (case_id,)).fetchall()}
    return {"request_type": case["kind"], "status": case["status"],
            "verified_on": case["verified_at"] and f"{case['verified_at']:%d %b %Y}",
            "reply_due_by": case["due_at"] and f"{case['due_at']:%d %b %Y}",
            "systems": [{"system": s["name"], "outcome": OUTCOME[s["status"]],
                         **({"action": {"erase": "erased", "export": "copied for the person",
                                        "correct": "corrected"}[done[s["name"]]]} if s["name"] in done else {})}
                        for s in systems]}


@router.post("/cases/{case_id}/ai-draft")
def ai_draft(case_id: UUID, user: User = Depends(require(OWNER, DPO))):
    with tenant_tx(user) as c:
        row = c.execute("select ai_key_enc from org_settings").fetchone()
        if not row or not row["ai_key_enc"]:
            raise HTTPException(409, "AI help is off. An Owner can switch it on in Settings with your company's own Claude API key.")
        facts = _facts(c, case_id)
        key = crypto.decrypt(user.tenant_id, row["ai_key_enc"])
        c.execute("select log_event('AI_CALL', %s::jsonb)", (json.dumps(
            {"feature": "rights_reply_draft", "case_id": str(case_id), "model": MODEL, "sent": facts}),))
    try:   # outside the transaction: no database connection held while waiting
        r = anthropic.Anthropic(api_key=key, timeout=90).beta.messages.create(
            model=MODEL, max_tokens=16000, system=SYSTEM, output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            messages=[{"role": "user", "content": "Draft the reply from these facts:\n" + json.dumps(facts, indent=2)}])
    except anthropic.AuthenticationError:
        raise HTTPException(400, "Claude rejected the saved API key. An Owner can replace it in Settings.")
    except anthropic.RateLimitError:
        raise HTTPException(429, "Claude is busy or the key's usage limit was reached. Try again in a minute.")
    except (anthropic.APIStatusError, anthropic.APIConnectionError):
        raise HTTPException(502, "Couldn't reach Claude. Write the reply by hand or try again later.")
    if r.stop_reason == "refusal":
        raise HTTPException(502, "Claude declined to draft this reply. Write it by hand.")
    text = "".join(b.text for b in r.content if b.type == "text").strip()
    if not text:
        raise HTTPException(502, "Claude returned no text. Write the reply by hand or try again.")
    return {"draft": text, "model": r.model}
