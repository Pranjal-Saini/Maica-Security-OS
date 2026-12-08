"""Evidence locker: documents that prove a duty is met (signed processor contracts, policies,
training records). Raw request body upload, so no multipart dependency:

  POST /evidence?title=...&filename=...&duty=processors   body = the file
"""
import base64
import hashlib
import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from . import crypto, readiness
from .auth import AUDITOR, DPO, OWNER, User, require
from .db import tenant_tx

router = APIRouter(tags=["evidence"])
MAX_BYTES = 10 * 1024 * 1024
DUTIES = {q["id"] for q in readiness.QUESTIONS}
COLUMNS = "id, duty, title, filename, size, encode(sha256, 'hex') as sha256, uploaded_by, created_at"


@router.post("/evidence", status_code=201)
async def upload(request: Request, title: Annotated[str, Query(min_length=1, max_length=200)],
                 filename: Annotated[str, Query(min_length=1, max_length=255)], duty: str | None = None,
                 user: User = Depends(require(OWNER, DPO))):
    if duty and duty not in DUTIES:
        raise HTTPException(422, "unknown duty")
    if int(request.headers.get("content-length") or 0) > MAX_BYTES:
        raise HTTPException(413, "file larger than 10 MiB")
    data = await request.body()
    if not data or len(data) > MAX_BYTES:
        raise HTTPException(413 if data else 422, "file larger than 10 MiB" if data else "empty file")
    with tenant_tx(user) as c:
        return c.execute(
            f"insert into evidence_files (duty, title, filename, size, sha256, content_enc) values (%s, %s, %s, %s, %s, %s)"
            f" returning {COLUMNS}",  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query
            (duty, title, filename, len(data), hashlib.sha256(data).digest(),
             crypto.encrypt(user.tenant_id, base64.b64encode(data).decode()))).fetchone()


@router.get("/evidence")
def list_evidence(user: User = Depends(require(OWNER, DPO, AUDITOR))):
    with tenant_tx(user) as c:
        return c.execute(f"select {COLUMNS} from evidence_files order by created_at desc").fetchall()  # nosemgrep: python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query


def read_file(c, tenant_id: str, row: dict) -> bytes:
    return base64.b64decode(crypto.decrypt(tenant_id, row["content_enc"]))


@router.get("/evidence/{file_id}/download")
def download(file_id: UUID, user: User = Depends(require(OWNER, DPO, AUDITOR))):
    """Always served as an opaque attachment, so an uploaded HTML file can't run on the API origin."""
    with tenant_tx(user) as c:
        row = c.execute("select id, filename, content_enc from evidence_files where id = %s", (file_id,)).fetchone()
        if not row:
            raise HTTPException(404, "not found")
        c.execute("select log_event('EXPORT', %s::jsonb)", (json.dumps({"report": "evidence_file", "id": str(file_id)}),))
        data = read_file(c, user.tenant_id, row)
    return Response(data, media_type="application/octet-stream", headers={
        "content-disposition": f'attachment; filename="{safe_name(row["filename"])}"', "x-content-type-options": "nosniff"})


@router.delete("/evidence/{file_id}", status_code=204)
def delete(file_id: UUID, user: User = Depends(require(OWNER))):
    with tenant_tx(user) as c:
        if not c.execute("delete from evidence_files where id = %s returning id", (file_id,)).fetchone():
            raise HTTPException(404, "not found")


def safe_name(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name)[:120] or "file"
