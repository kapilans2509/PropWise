import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.agents import documents as doc_agent
from app.agents.trace import run_agent
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import current_user
from app.models import Document, DocumentChunk, Property
from app.schemas import Citation, DocQueryIn, DocQueryOut, DocumentOut
from app.services.common import audit, get_or_404

router = APIRouter(prefix="/api/documents", tags=["documents"])
ALLOWED = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown",
           ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
MAGIC = {"application/pdf": b"%PDF", "image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8"}
DOC_TYPES = {"brochure", "floor_plan", "description", "ownership", "other"}


@router.post("/upload", response_model=DocumentOut, status_code=201)
def upload(file: UploadFile = File(...), doc_type: str = Form("other"), property_id: int | None = Form(None),
           db: Session = Depends(get_db), user=Depends(current_user)):
    s = get_settings()
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(415, f"Allowed types: {', '.join(ALLOWED)}")
    if doc_type not in DOC_TYPES:
        raise HTTPException(422, f"doc_type must be one of {sorted(DOC_TYPES)}")
    if property_id is not None:
        get_or_404(db, Property, property_id, "Property")
    limit = s.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File larger than {s.max_upload_mb} MB")
    ctype = ALLOWED[ext]
    if ctype in MAGIC and not data.startswith(MAGIC[ctype]):
        raise HTTPException(415, "File content does not match its extension")
    try:
        pages = doc_agent.read_text(data, ctype)
    except Exception:
        raise HTTPException(422, "Could not read this PDF; it may be encrypted or damaged")

    folder = Path(s.upload_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stored = folder / f"{uuid.uuid4().hex}{ext}"  # never trust the client filename on disk
    stored.write_bytes(data)

    full_text = "\n".join(t for _, t in pages)
    extracted = doc_agent.extract_facts(full_text)
    extracted["pages"] = len(pages)
    if not full_text.strip():
        extracted["note"] = "No text layer found (scanned or image file). OCR is not enabled, so it cannot be searched."
    doc = Document(property_id=property_id, filename=Path(file.filename).name[:255], stored_path=str(stored), content_type=ctype,
                   size_bytes=len(data), doc_type=doc_type, uploaded_by_id=user.id, extracted=extracted)
    db.add(doc)
    db.flush()
    for i, (page, text) in enumerate(doc_agent.chunk(pages)):
        db.add(DocumentChunk(document_id=doc.id, page=page, idx=i, text=text))
    audit(db, user, "document.upload", "document", doc.id, doc_type=doc_type, size=len(data))
    return doc


def visible_docs(query, user):
    """Ownership papers are for admins and whoever uploaded them: hidden from listing, search, download and delete."""
    if user.role == "admin":
        return query
    return query.filter(or_(Document.doc_type != "ownership", Document.uploaded_by_id == user.id))


def get_doc(db: Session, doc_id: int, user) -> Document:
    doc = visible_docs(db.query(Document), user).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


@router.get("", response_model=list[DocumentOut])
def list_docs(property_id: int | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    q = visible_docs(db.query(Document), user)
    if property_id:
        q = q.filter_by(property_id=property_id)
    return q.order_by(Document.created_at.desc()).all()


@router.get("/{doc_id}/file")
def download(doc_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    doc = get_doc(db, doc_id, user)
    audit(db, user, "document.download", "document", doc.id)
    return FileResponse(doc.stored_path, media_type=doc.content_type, filename=doc.filename)


@router.delete("/{doc_id}", status_code=204)
def delete_doc(doc_id: int, db: Session = Depends(get_db), user=Depends(current_user)):
    doc = get_doc(db, doc_id, user)
    Path(doc.stored_path).unlink(missing_ok=True)
    db.delete(doc)
    audit(db, user, "document.delete", "document", doc_id)
    return Response(status_code=204)


@router.post("/query", response_model=DocQueryOut)
def query(body: DocQueryIn, db: Session = Depends(get_db), user=Depends(current_user)):
    q = visible_docs(db.query(DocumentChunk, Document.filename).join(Document), user)
    if body.property_id:
        q = q.filter(Document.property_id == body.property_id)
    if body.document_ids:
        q = q.filter(Document.id.in_(body.document_ids))
    rows = q.all()
    names = {c.id: fn for c, fn in rows}
    ranked = doc_agent.bm25(body.question, [c for c, _ in rows])
    hits = [(s, c, names[c.id]) for s, c in ranked]

    result = run_agent(db, "document_intelligence", lambda: doc_agent.answer(body.question, hits),
                       input={"question_chars": len(body.question), "chunks_searched": len(rows)})
    audit(db, user, "document.query", "document", None, answered=result["answered"])
    citations = [Citation(document_id=c.document_id, filename=fn, page=c.page, excerpt=c.text[:400]) for _, c, fn in hits[:3]]
    return DocQueryOut(answer=result["answer"], answered=result["answered"], citations=citations,
                       missing=result["missing"], provider=get_settings().active_llm)
