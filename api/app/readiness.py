"""DPDP readiness assessment: one question per row of architecture/dpdp-gdpr-duty-map.md.

Question wording needs legal review before it goes in front of clients.
"""

QUESTIONS = [
    {"id": "data_map", "duty": "Know your data and purposes", "ref": "DPDP s.4, s.7; GDPR Art. 6, 30",
     "module": "Data map and RoPA",
     "text": "Do you keep a current inventory of every system holding personal data, with the data "
             "categories, purposes and legal basis for each?"},
    {"id": "notice", "duty": "Notice", "ref": "DPDP s.5; GDPR Art. 12-14", "module": "Notice builder",
     "text": "Do you give people a plain-language notice listing the personal data you collect, why, "
             "and how to withdraw consent or complain?"},
    {"id": "consent", "duty": "Consent", "ref": "DPDP s.6; GDPR Art. 7", "module": "Consent ledger and banner",
     "text": "Do you record consent per person and purpose, and does a withdrawal stop processing in "
             "every system?"},
    {"id": "children", "duty": "Children and persons with disability", "ref": "DPDP s.9; GDPR Art. 8",
     "module": "Age gate and parental consent",
     "text": "Do you verify parental or guardian consent before processing children's data, and avoid "
             "tracking or targeted ads aimed at children?"},
    {"id": "rights", "duty": "Data principal rights", "ref": "DPDP s.11-14; GDPR Art. 15-22",
     "module": "Rights and grievance portal",
     "text": "Can people ask to access, correct or erase their data and raise grievances, with every "
             "request tracked to a deadline?"},
    {"id": "security", "duty": "Security safeguards", "ref": "DPDP s.8(5), Rule 6; GDPR Art. 32",
     "module": "Security layer",
     "text": "Are encryption, access control, logging and backups in place for every system holding "
             "personal data?"},
    {"id": "breach", "duty": "Breach response", "ref": "DPDP s.8(6), Rule 7; GDPR Art. 33-34",
     "module": "Incident response",
     "text": "Do you have a tested plan to tell affected people and the Data Protection Board about a "
             "breach, with the Board report ready within 72 hours?"},
    {"id": "retention", "duty": "Retention and erasure", "ref": "DPDP s.8(7), Rule 8; GDPR Art. 5(1)(e), 17",
     "module": "Retention engine",
     "text": "Do you erase personal data once its purpose ends, under a written retention policy for "
             "each data category?"},
    {"id": "processors", "duty": "Processors and vendors", "ref": "DPDP s.8(2); GDPR Art. 28",
     "module": "Vendor and partner hub",
     "text": "Do you have a valid contract with every processor that handles personal data for you?"},
    {"id": "transfers", "duty": "Cross-border transfers", "ref": "DPDP s.16; GDPR Ch. V",
     "module": "Transfer register",
     "text": "Do you know every country your personal data is sent to or stored in?"},
    {"id": "contacts", "duty": "Accountability contacts", "ref": "DPDP s.8(9), 8(10); GDPR Art. 37-39",
     "module": "Governance",
     "text": "Have you published a contact person or DPO for data protection questions, and a "
             "grievance process?"},
    {"id": "sdf", "duty": "Significant Data Fiduciary", "ref": "DPDP s.10, Rule 13; GDPR Art. 35",
     "module": "DPIA and audit workspace",
     "text": "If you may be a Significant Data Fiduciary: do you have an India-based DPO, an annual "
             "DPIA and an independent audit? (Answer 'na' if it does not apply.)"},
    {"id": "evidence", "duty": "Proof for the regulator", "ref": "Board inquiries; GDPR Art. 5(2)",
     "module": "Evidence vault",
     "text": "Could you hand over records and logs proving all of the above if the Board asked today?"},
]
POINTS = {"yes": 1.0, "partial": 0.5, "no": 0.0}  # "na" is left out of the score
ANSWERS = set(POINTS) | {"na"}


def score(answers: dict[str, str]) -> dict:
    """Score 0-100 over applicable questions; gaps are every 'no' then 'partial', in question order."""
    ids = {q["id"] for q in QUESTIONS}
    if set(answers) != ids:
        raise ValueError(f"answer every question exactly once; missing {sorted(ids - set(answers))},"
                         f" unknown {sorted(set(answers) - ids)}")
    if bad := {k: v for k, v in answers.items() if v not in ANSWERS}:
        raise ValueError(f"answers must be one of {sorted(ANSWERS)}: {bad}")
    scored = [POINTS[a] for a in answers.values() if a != "na"]
    gaps = [{**q, "answer": answers[q["id"]]} for q in QUESTIONS if answers[q["id"]] in ("no", "partial")]
    gaps.sort(key=lambda g: g["answer"] != "no")
    return {"score": round(100 * sum(scored) / len(scored)) if scored else 0, "gaps": gaps}
