"""
Docs library API — serves the repo's docs/ folder to the app, read-only.

Git stays the source of truth; the app is a reading room. The Library tab
renders these, and build-tracker tasks link into them via doc_ref
("property-contract.md#section"). No DB storage — content is read from disk
on every request so it is always current with the working tree.

Security: name must match a strict whitelist pattern and resolve inside the
docs directory. No subdirectories, no path traversal, .md only.
"""

import os
import re
from fastapi import APIRouter, Depends, HTTPException

from ...web.deps import get_db, get_current_user

router = APIRouter()

DOCS_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs")
)

_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.md$")

# Docs whose filename starts with '_' are working scratch (e.g. audit traces);
# still listed, but flagged so the UI can de-emphasize them.
_STATUS_PATTERNS = [
    (re.compile(r"\bDRAFT\b|PROPOSAL", re.I), "draft"),
    (re.compile(r"\bRATIFIED\b"), "ratified"),
    (re.compile(r"\bHistorical\b", re.I), "historical"),
]


def _doc_meta(fname: str) -> dict:
    path = os.path.join(DOCS_DIR, fname)
    st = os.stat(path)
    title = fname
    status = None
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            head = f.read(600)
        m = re.search(r"^#\s+(.+)$", head, re.M)
        if m:
            title = m.group(1).strip()
        for pat, label in _STATUS_PATTERNS:
            if pat.search(head):
                status = label
                break
    except OSError:
        pass
    return {
        "name": fname,
        "title": title,
        "status": status,
        "is_scratch": fname.startswith("_"),
        "size_bytes": st.st_size,
        "modified_at": int(st.st_mtime),
    }


@router.get("")
def list_docs(db=Depends(get_db), user=Depends(get_current_user)):
    """Manifest of docs/*.md, newest-modified first."""
    if not os.path.isdir(DOCS_DIR):
        return {"results": []}
    names = [f for f in os.listdir(DOCS_DIR) if _NAME_RE.match(f)]
    metas = [_doc_meta(f) for f in sorted(names)]
    metas.sort(key=lambda m: m["modified_at"], reverse=True)
    return {"results": metas}


@router.get("/{name}")
def get_doc(name: str, db=Depends(get_db), user=Depends(get_current_user)):
    """Raw markdown content of one doc."""
    if not _NAME_RE.match(name):
        raise HTTPException(400, "Invalid doc name")
    path = os.path.abspath(os.path.join(DOCS_DIR, name))
    if not path.startswith(DOCS_DIR + os.sep) or not os.path.isfile(path):
        raise HTTPException(404, "Doc not found")
    with open(path, encoding="utf-8", errors="ignore") as f:
        content = f.read()
    meta = _doc_meta(name)
    meta["content"] = content
    return meta
