import os
import re
import json
import uuid
import shutil
import secrets
from datetime import datetime, date
from decimal import Decimal
from pathlib import Path
from typing import Optional, List, Any

from fastapi import FastAPI, Depends, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Integer, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Mapped, mapped_column, Session
from dotenv import load_dotenv

load_dotenv()
BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

engine = create_engine(f"sqlite:///{BASE_DIR / 'claims.db'}", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()


class Claim(Base):
    __tablename__ = "claims"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_name: Mapped[str] = mapped_column(String, default="")
    policy_number: Mapped[str] = mapped_column(String, default="")
    hospital_name: Mapped[str] = mapped_column(String, default="")
    diagnosis: Mapped[str] = mapped_column(String, default="")
    admission_date: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    discharge_date: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    total_bill: Mapped[int] = mapped_column(Integer, default=0)  # paise
    status: Mapped[str] = mapped_column(String, default="SUBMITTED")
    assigned_to: Mapped[str] = mapped_column(String, default="Claims Queue")
    pending_action: Mapped[str] = mapped_column(String, default="Initial review")
    delay_reason: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    documents = relationship("Document", back_populates="claim", cascade="all, delete-orphan")
    findings = relationship("Finding", back_populates="claim", cascade="all, delete-orphan")
    reviews = relationship("ReviewAction", back_populates="claim", cascade="all, delete-orphan")
    audits = relationship("AuditLog", back_populates="claim", cascade="all, delete-orphan")
    line_items = relationship("LineItem", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"))
    filename: Mapped[str] = mapped_column(String)
    document_type: Mapped[str] = mapped_column(String)
    file_path: Mapped[str] = mapped_column(String)
    extracted_text: Mapped[str] = mapped_column(Text, default="")
    extracted_data: Mapped[str] = mapped_column(Text, default="{}")
    extraction_status: Mapped[str] = mapped_column(String, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    claim = relationship("Claim", back_populates="documents")


class LineItem(Base):
    __tablename__ = "line_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"))
    document_id: Mapped[Optional[int]] = mapped_column(ForeignKey("documents.id"), nullable=True)
    description: Mapped[str] = mapped_column(String)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[int] = mapped_column(Integer, default=0)  # paise
    amount: Mapped[int] = mapped_column(Integer, default=0)  # paise


class Finding(Base):
    __tablename__ = "findings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"))
    category: Mapped[str] = mapped_column(String)
    severity: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String)
    description: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text, default="")
    source_reference: Mapped[str] = mapped_column(String, default="")
    confidence: Mapped[int] = mapped_column(Integer, default=50)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    claim = relationship("Claim", back_populates="findings")


class ReviewAction(Base):
    __tablename__ = "review_actions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"))
    reviewer: Mapped[str] = mapped_column(String)
    action: Mapped[str] = mapped_column(String)
    comments: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    claim = relationship("Claim", back_populates="reviews")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey("claims.id"))
    event: Mapped[str] = mapped_column(String)
    actor: Mapped[str] = mapped_column(String)
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    claim = relationship("Claim", back_populates="audits")


Base.metadata.create_all(engine)

with engine.begin() as connection:
    document_columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(documents)").all()}
    if "extracted_data" not in document_columns:
        connection.exec_driver_sql("ALTER TABLE documents ADD COLUMN extracted_data TEXT NOT NULL DEFAULT '{}'")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class ClaimCreate(BaseModel):
    patient_name: str = ""
    policy_number: str = ""
    hospital_name: str = ""
    diagnosis: str = ""
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    total_bill: int = 0


class ClaimUpdate(BaseModel):
    patient_name: Optional[str] = None
    policy_number: Optional[str] = None
    hospital_name: Optional[str] = None
    diagnosis: Optional[str] = None
    admission_date: Optional[str] = None
    discharge_date: Optional[str] = None
    total_bill: Optional[int] = None


class ReviewRequest(BaseModel):
    reviewer: str = "Reviewer"
    action: str
    comments: str = ""


def claim_dict(c: Claim):
    return {
        "id": c.id, "patient_name": c.patient_name, "policy_number": c.policy_number,
        "hospital_name": c.hospital_name, "diagnosis": c.diagnosis,
        "admission_date": c.admission_date, "discharge_date": c.discharge_date,
        "total_bill": c.total_bill, "status": c.status, "assigned_to": c.assigned_to,
        "pending_action": c.pending_action, "delay_reason": c.delay_reason,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


TRANSITIONS = {
    "SUBMITTED": {"PROCESSING", "PENDING_DOCUMENTS", "UNDER_REVIEW", "REJECTED"},
    "PROCESSING": {"UNDER_REVIEW", "PENDING_DOCUMENTS", "QUERY_RAISED", "REJECTED"},
    "UNDER_REVIEW": {"APPROVED", "REJECTED", "QUERY_RAISED", "PENDING_DOCUMENTS"},
    "QUERY_RAISED": {"UNDER_REVIEW", "PENDING_DOCUMENTS", "REJECTED"},
    "PENDING_DOCUMENTS": {"PROCESSING", "UNDER_REVIEW", "QUERY_RAISED", "REJECTED"},
    "APPROVED": {"SETTLED", "QUERY_RAISED"},
    "REJECTED": set(),
    "SETTLED": set(),
}


def change_status(db: Session, claim: Claim, status: str, actor: str, details: str,
                  owner: Optional[str] = None, pending_action: Optional[str] = None, delay_reason: Optional[str] = None):
    if status == claim.status:
        if owner is not None: claim.assigned_to = owner
        if pending_action is not None: claim.pending_action = pending_action
        if delay_reason is not None: claim.delay_reason = delay_reason
        claim.updated_at = datetime.utcnow()
        db.add(AuditLog(claim_id=claim.id, event="STATUS_RECONFIRMED", actor=actor,
                        details=f"{details}; {status}"))
        db.commit()
        db.refresh(claim)
        return claim
    if status not in TRANSITIONS.get(claim.status, set()):
        raise HTTPException(409, f"Transition {claim.status} -> {status} is not allowed")
    claim.status = status
    if owner is not None: claim.assigned_to = owner
    if pending_action is not None: claim.pending_action = pending_action
    if delay_reason is not None: claim.delay_reason = delay_reason
    claim.updated_at = datetime.utcnow()
    db.add(AuditLog(claim_id=claim.id, event="STATUS_CHANGED", actor=actor,
                    details=f"{details}; {status}"))
    db.commit()
    db.refresh(claim)
    return claim


def document_type_rules(filename: str, text: str) -> tuple[str, int]:
    hay = f"{filename} {text}".lower()
    checks = [("POLICY", ["policy", "insurance", "exclusion", "waiting period", "clause"]),
              ("DISCHARGE", ["discharge", "summary", "admission", "diagnosis"]),
              ("PRESCRIPTION", ["prescription", "medication", "rx", "tablet"]),
              ("BILL", ["invoice", "bill", "room rent", "consultation", "amount"])]
    scores = [(kind, sum(1 for word in words if word in hay)) for kind, words in checks]
    kind, score = max(scores, key=lambda x: x[1])
    confidence = min(95, 45 + score * 12)
    if score == 0:
        return "UNKNOWN", 20
    return kind, confidence


def extract_pdf_text(path: Path) -> str:
    try:
        import fitz
        text_parts = []
        with fitz.open(str(path)) as pdf:
            for page in pdf:
                text_parts.append(page.get_text())
        text = "\n".join(text_parts)
        return text if len(text.strip()) > 40 else ""
    except Exception:
        return ""


def extract_ocr(path: Path) -> tuple[str, str]:
    try:
        import pytesseract
        if path.suffix.lower() == ".pdf":
            import fitz
            with fitz.open(str(path)) as pdf:
                parts = []
                for page in pdf:
                    pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                    img_path = UPLOAD_DIR / f"ocr_{secrets.token_hex(6)}.png"
                    pix.save(str(img_path))
                    parts.append(pytesseract.image_to_string(str(img_path)))
                    img_path.unlink(missing_ok=True)
                return "\n".join(parts), "OCR_COMPLETED"
        from PIL import Image
        text = pytesseract.image_to_string(Image.open(path))
        return text, "OCR_COMPLETED"
    except Exception as exc:
        return "", f"MANUAL_REQUIRED: OCR unavailable ({type(exc).__name__})"


def deterministic_extract(text: str) -> dict:
    data = {"patient_name": None, "policy_number": None, "hospital_name": None,
            "diagnosis": None, "admission_date": None, "discharge_date": None,
            "total_bill": None, "line_items": []}
    patterns = {
        "patient_name": r"(?:patient(?: name)?|name)\s*[:\-]\s*([A-Za-z][A-Za-z .]{2,40})",
        "policy_number": r"(?:policy(?: number)?|policy no\.?|member id)\s*[:\-]\s*([A-Za-z0-9\-\/]+)",
        "hospital_name": r"(?:hospital(?: name)?|provider)\s*[:\-]\s*([A-Za-z0-9 .,&]{3,60})",
        "diagnosis": r"(?:diagnosis|provisional diagnosis)\s*[:\-]\s*([A-Za-z0-9 .,&-]{3,80})",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, text, re.I)
        if match: data[key] = match.group(1).strip()
    dates = re.findall(r"\b(?:\d{2}[/-]\d{2}[/-]\d{4}|\d{4}-\d{2}-\d{2})\b", text)
    if dates:
        data["admission_date"] = dates[0]
        if len(dates) > 1: data["discharge_date"] = dates[-1]
    bill = re.search(r"(?:total(?: bill| amount)?|amount payable)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)", text, re.I)
    if bill:
        try: data["total_bill"] = int(Decimal(bill.group(1).replace(",", "")) * 100)
        except Exception: pass
    return data


def groq_extract(text: str) -> tuple[Optional[dict], str]:
    api_key = os.getenv("GROQ_API_KEY")
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    if not api_key:
        return None, "AI_EXTRACTION_UNAVAILABLE: GROQ_API_KEY is not configured"
    try:
        from groq import Groq
        client = Groq(api_key=api_key, timeout=20)
        prompt = """Extract only verifiable fields from the document text. Return strict JSON with:
patient_name, policy_number, hospital_name, diagnosis, admission_date, discharge_date, total_bill (integer paise),
line_items (description, quantity, unit_price, amount).
Use null for unknown values. Never invent values. Document text:\n""" + text[:12000]
        response = client.chat.completions.create(model=model, messages=[
            {"role": "system", "content": "You are a conservative insurance document extractor. Output JSON only."},
            {"role": "user", "content": prompt}], temperature=0)
        content = response.choices[0].message.content
        match = re.search(r"\{.*\}", content, re.S)
        if not match:
            return None, "AI_EXTRACTION_FALLBACK: malformed AI response"
        result = json.loads(match.group(0))
        return result, "AI_EXTRACTED"
    except Exception as exc:
        return None, f"AI_EXTRACTION_FALLBACK: {type(exc).__name__}: {str(exc)[:160]}"


app = FastAPI(title="AI Cashless Claims Copilot")
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.mount("/files", StaticFiles(directory=UPLOAD_DIR), name="files")


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "cashless-claims-copilot", "ai_configured": bool(os.getenv("GROQ_API_KEY"))}


@app.post("/api/claims")
def create_claim(payload: ClaimCreate, db: Session = Depends(get_db)):
    claim = Claim(**payload.model_dump())
    db.add(claim)
    db.flush()
    db.add(AuditLog(claim_id=claim.id, event="CLAIM_CREATED", actor="System",
                    details="Claim submitted for processing"))
    db.commit()
    db.refresh(claim)
    return claim_dict(claim)


@app.get("/api/claims")
def list_claims(status: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Claim)
    if status:
        query = query.filter(Claim.status == status)
    claims = query.order_by(Claim.updated_at.desc()).all()
    result = []
    for c in claims:
        item = claim_dict(c)
        item["document_count"] = len(c.documents)
        item["finding_count"] = len([f for f in c.findings if not f.resolved])
        result.append(item)
    return result


@app.get("/api/claims/{claim_id}")
def get_claim(claim_id: int, db: Session = Depends(get_db)):
    claim = db.get(Claim, claim_id)
    if not claim: raise HTTPException(404, "Claim not found")
    data = claim_dict(claim)
    data["documents"] = [{"id": d.id, "filename": d.filename, "document_type": d.document_type,
                          "extraction_status": d.extraction_status, "extracted_text": d.extracted_text[:5000],
                          "extracted_data": json.loads(d.extracted_data or "{}"),
                          "file_url": f"/files/{d.file_path}"}
                         for d in claim.documents]
    data["line_items"] = [{"id": i.id, "description": i.description, "quantity": i.quantity,
                           "unit_price": i.unit_price, "amount": i.amount}
                          for i in claim.line_items]
    data["findings"] = [{"id": f.id, "category": f.category, "severity": f.severity,
                         "title": f.title, "description": f.description, "evidence": f.evidence,
                         "source_reference": f.source_reference, "confidence": f.confidence,
                         "resolved": f.resolved} for f in claim.findings]
    data["reviews"] = [{"id": r.id, "reviewer": r.reviewer, "action": r.action,
                        "comments": r.comments, "created_at": r.created_at.isoformat()} for r in claim.reviews]
    data["audit"] = [{"id": a.id, "event": a.event, "actor": a.actor, "details": a.details,
                      "created_at": a.created_at.isoformat()} for a in reversed(claim.audits)]
    return data


@app.patch("/api/claims/{claim_id}")
def update_claim(claim_id: int, payload: ClaimUpdate, db: Session = Depends(get_db)):
    claim = db.get(Claim, claim_id)
    if not claim: raise HTTPException(404, "Claim not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(claim, key, value)
    claim.updated_at = datetime.utcnow()
    db.add(AuditLog(claim_id=claim.id, event="CLAIM_UPDATED", actor="Reviewer",
                    details="Claim fields corrected manually"))
    db.commit()
    db.refresh(claim)
    return claim_dict(claim)


@app.post("/api/claims/{claim_id}/documents")
async def upload_document(claim_id: int, file: UploadFile = File(...),
                          document_type: Optional[str] = Form(None),
                          db: Session = Depends(get_db)):
    claim = db.get(Claim, claim_id)
    if not claim: raise HTTPException(404, "Claim not found")
    allowed = {".pdf", ".jpg", ".jpeg", ".png"}
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in allowed:
        raise HTTPException(400, "Unsupported file type")
    max_size = int(os.getenv("MAX_UPLOAD_SIZE", "10485760"))
    content = await file.read(max_size + 1)
    if len(content) > max_size:
        raise HTTPException(413, "File exceeds configured maximum size")
    safe_name = f"{secrets.token_hex(12)}{suffix}"
    path = UPLOAD_DIR / safe_name
    path.write_bytes(content)
    text = extract_pdf_text(path) if suffix == ".pdf" else ""
    if suffix == ".pdf" and not text:
        text, extraction_status = extract_ocr(path)
    elif suffix != ".pdf":
        text, extraction_status = extract_ocr(path)
    else:
        extraction_status = "EXTRACTED"
    selected = document_type.upper() if document_type else None
    inferred, confidence = document_type_rules(file.filename or "", text)
    doc_type = selected or inferred
    if not selected and confidence < 55:
        doc_type = "UNKNOWN"
        extraction_status = "MANUAL_CLASSIFICATION_REQUIRED"
    document = Document(claim_id=claim_id, filename=Path(file.filename or safe_name).name,
                        document_type=doc_type, file_path=safe_name,
                        extracted_text=text, extracted_data="{}", extraction_status=extraction_status)
    db.add(document)
    db.flush()
    ai_data, ai_status = groq_extract(text) if text.strip() else (None, "NO_TEXT_AVAILABLE")
    fallback = deterministic_extract(text)
    if ai_data:
        for key in ["patient_name", "policy_number", "hospital_name", "diagnosis",
                    "admission_date", "discharge_date", "total_bill"]:
            value = ai_data.get(key)
            if value not in (None, ""):
                setattr(claim, key, value)
    else:
        for key, value in fallback.items():
            if key != "line_items" and value not in (None, ""):
                setattr(claim, key, value)
    extracted = ai_data or fallback
    document.extracted_data = json.dumps(extracted, ensure_ascii=False)
    for item in (extracted.get("line_items") or []) if isinstance(extracted, dict) else []:
        if not isinstance(item, dict):
            continue
        try:
            quantity = max(1, int(item.get("quantity") or 1))
            unit_price = int(item.get("unit_price") or 0)
            amount = int(item.get("amount") or 0)
        except (TypeError, ValueError):
            continue
        db.add(LineItem(claim_id=claim_id, document_id=document.id,
                        description=str(item.get("description") or "Unspecified charge"),
                        quantity=quantity, unit_price=unit_price, amount=amount))
    db.add(AuditLog(claim_id=claim_id, event="DOCUMENT_UPLOADED", actor="System",
                    details=f"{file.filename} uploaded as {doc_type}; {ai_status}"))
    claim.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(document)
    return {"id": document.id, "filename": document.filename, "document_type": document.document_type,
            "extraction_status": document.extraction_status, "ai_status": ai_status,
            "extracted_fields": ai_data or fallback,
            "classification_confidence": confidence}


@app.get("/api/claims/{claim_id}/findings")
def findings(claim_id: int, db: Session = Depends(get_db)):
    return [{"id": f.id, "category": f.category, "severity": f.severity, "title": f.title,
             "description": f.description, "evidence": f.evidence,
             "source_reference": f.source_reference, "confidence": f.confidence,
             "resolved": f.resolved} for f in db.query(Finding).filter(Finding.claim_id == claim_id).all()]


def add_finding(db: Session, claim_id: int, category: str, severity: str, title: str,
                description: str, evidence: str = "", source: str = "", confidence: int = 70):
    key = (claim_id, category, title)
    existing = db.query(Finding).filter(Finding.claim_id == claim_id,
                                        Finding.category == category,
                                        Finding.title == title).first()
    if existing:
        existing.description = description
        existing.evidence = evidence
        existing.source_reference = source
        existing.confidence = confidence
        existing.resolved = False
        existing.severity = severity
    else:
        db.add(Finding(claim_id=claim_id, category=category, severity=severity, title=title,
                       description=description, evidence=evidence, source_reference=source,
                       confidence=confidence))


POLICY_CLAUSES = [
    {"clause_id": "HC-4.2", "page_number": 4, "topic": "Waiting periods",
     "text": "A waiting period of 30 days applies to all claims, except accidental hospitalization."},
    {"clause_id": "HC-5.1", "page_number": 5, "topic": "Pre-existing diseases",
     "text": "Pre-existing diseases are covered after a continuous waiting period of 36 months."},
    {"clause_id": "HC-7.3", "page_number": 7, "topic": "Room rent limits",
     "text": "Room rent is limited to 2 percent of the sum insured per day."},
    {"clause_id": "HC-8.1", "page_number": 8, "topic": "Hospitalization coverage",
     "text": "In-patient hospitalization expenses are covered for a minimum admission period of 24 hours."},
    {"clause_id": "HC-9.4", "page_number": 9, "topic": "Network hospital conditions",
     "text": "Cashless treatment is available only at network hospitals; non-network admissions require reimbursement."},
]


@app.post("/api/claims/{claim_id}/analyze")
def analyze_claim(claim_id: int, db: Session = Depends(get_db)):
    claim = db.get(Claim, claim_id)
    if not claim: raise HTTPException(404, "Claim not found")
    db.query(Finding).filter(Finding.claim_id == claim_id).delete(synchronize_session=False)
    required = {"BILL", "POLICY", "PRESCRIPTION", "DISCHARGE"}
    types = {d.document_type for d in claim.documents if d.document_type != "UNKNOWN"}
    missing = sorted(required - types)
    if missing:
        add_finding(db, claim_id, "COMPLETENESS", "HIGH", "Missing required documents",
                    f"The claim is missing: {', '.join(missing)}.",
                    evidence="Required types: " + ", ".join(sorted(required)),
                    source="Document completeness rules", confidence=100)
    unknown = [d.filename for d in claim.documents if d.document_type == "UNKNOWN"]
    if unknown:
        add_finding(db, claim_id, "COMPLETENESS", "MEDIUM", "Document classification needs confirmation",
                    "One or more uploaded documents could not be classified confidently.",
                    evidence=", ".join(unknown), source="Document classification",
                    confidence=80)
    if not claim.patient_name or not claim.policy_number:
        add_finding(db, claim_id, "EXTRACTION", "MEDIUM", "Missing core extracted fields",
                    "Patient name or policy number may require manual correction.",
                    evidence="Patient/policy extraction validation", confidence=90)
    for d in claim.documents:
        if d.document_type == "POLICY" and d.extracted_text:
            for clause in POLICY_CLAUSES:
                if any(word in d.extracted_text.lower() for word in clause["topic"].lower().split()):
                    add_finding(db, claim_id, "POLICY", "MEDIUM", f"Policy evidence: {clause['topic']}",
                                f"{clause['text']} Human review is required before coverage decisions.",
                                evidence=clause["text"],
                                source=f"Clause {clause['clause_id']}, Page {clause['page_number']}",
                                confidence=75)
    if not any(d.document_type == "POLICY" for d in claim.documents):
        add_finding(db, claim_id, "POLICY", "MEDIUM", "Policy evidence unavailable",
                    "No policy document is available; coverage result is UNKNOWN.",
                    evidence="Policy document check", source="Policy intelligence",
                    confidence=100)
    # Deterministic billing checks based on available claim fields.
    if claim.total_bill and claim.total_bill < 0:
        add_finding(db, claim_id, "BILLING", "HIGH", "Potential anomaly requiring review",
                    "A negative billed amount was detected.", evidence=str(claim.total_bill),
                    confidence=100)
    line_items = db.query(LineItem).filter(LineItem.claim_id == claim_id).all()
    normalized_seen = {}
    line_total = 0
    for item in line_items:
        line_total += item.amount
        normalized = re.sub(r"[^a-z0-9]+", " ", item.description.lower()).strip()
        duplicate_key = (normalized, item.amount, item.quantity)
        if duplicate_key in normalized_seen:
            add_finding(db, claim_id, "BILLING", "HIGH",
                        "Potential duplicate charge requiring review",
                        f"The charge '{item.description}' appears more than once with the same amount and quantity.",
                        evidence=f"{item.description}: quantity {item.quantity}, amount {item.amount}",
                        source="Duplicate charge rules", confidence=95)
        else:
            normalized_seen[duplicate_key] = item.id
        expected = item.quantity * item.unit_price
        if item.unit_price > 0 and item.amount != expected:
            add_finding(db, claim_id, "BILLING", "HIGH",
                        "Potential arithmetic inconsistency requiring review",
                        f"Billed amount for '{item.description}' differs from quantity multiplied by unit price.",
                        evidence=f"{item.quantity} x {item.unit_price} = {expected}; billed {item.amount}",
                        source="Line-item arithmetic rules", confidence=100)
    if line_items and claim.total_bill and line_total != claim.total_bill:
        add_finding(db, claim_id, "BILLING", "HIGH",
                    "Bill total does not match line items",
                    "The sum of itemized charges differs from the declared bill total.",
                    evidence=f"Line-item sum {line_total}; declared total {claim.total_bill}",
                    source="Bill total reconciliation", confidence=100)
    if claim.admission_date and claim.discharge_date:
        try:
            def parse_date(value):
                for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
                    try: return datetime.strptime(value, fmt).date()
                    except ValueError: pass
                return None
            admission, discharge = parse_date(claim.admission_date), parse_date(claim.discharge_date)
            if admission and discharge and discharge < admission:
                add_finding(db, claim_id, "DATE", "HIGH", "Admission/discharge date inconsistency",
                            "Discharge date occurs before admission date.",
                            evidence=f"{claim.admission_date} -> {claim.discharge_date}",
                            confidence=100)
        except Exception:
            pass
    db.flush()
    unresolved = db.query(Finding).filter(Finding.claim_id == claim_id, Finding.resolved == False).all()
    if missing:
        result = "INCOMPLETE"
        change_status(db, claim, "PENDING_DOCUMENTS", "System",
                      "Missing-document analysis completed",
                      owner="Document Desk",
                      pending_action=f"Upload: {', '.join(missing)}",
                      delay_reason="Required documents missing")
    elif unresolved:
        result = "NEEDS_REVIEW"
        change_status(db, claim, "UNDER_REVIEW", "System",
                      "Claim analysis completed; human review required",
                      owner="Claims Reviewer",
                      pending_action="Review findings",
                      delay_reason="Analysis findings require review")
    else:
        result = "CLEAR"
        change_status(db, claim, "UNDER_REVIEW", "System",
                      "Claim analysis completed; no blocking findings",
                      owner="Claims Reviewer",
                      pending_action="Perform final decision",
                      delay_reason="")
    db.commit()
    return {"claim_id": claim_id, "overall_result": result,
            "finding_count": len(unresolved),
            "status": claim.status,
            "findings": [{"title": f.title, "severity": f.severity, "category": f.category,
                          "source_reference": f.source_reference} for f in unresolved]}


@app.post("/api/claims/{claim_id}/review")
def review_claim(claim_id: int, payload: ReviewRequest, db: Session = Depends(get_db)):
    claim = db.get(Claim, claim_id)
    if not claim: raise HTTPException(404, "Claim not found")
    action = payload.action.upper()
    review = ReviewAction(claim_id=claim_id, reviewer=payload.reviewer,
                          action=action, comments=payload.comments)
    db.add(review)
    if action == "APPROVE":
        if claim.status == "APPROVED":
            raise HTTPException(409, "Claim is already approved")
        change_status(db, claim, "APPROVED", payload.reviewer, payload.comments,
                      owner="Settlement Team", pending_action="Process settlement",
                      delay_reason="")
    elif action == "REJECT":
        change_status(db, claim, "REJECTED", payload.reviewer, payload.comments,
                      owner="Claims Operations", pending_action="Send decision",
                      delay_reason="Claim rejected by reviewer")
    elif action == "QUERY":
        change_status(db, claim, "QUERY_RAISED", payload.reviewer, payload.comments,
                      owner="Claimant / Hospital", pending_action="Respond to query",
                      delay_reason="Reviewer query raised")
    elif action == "SETTLE":
        if claim.status != "APPROVED":
            raise HTTPException(409, "Only APPROVED claims can be settled")
        change_status(db, claim, "SETTLED", payload.reviewer, payload.comments,
                      owner="Settlement Complete", pending_action="None",
                      delay_reason="")
    else:
        raise HTTPException(400, "Action must be APPROVE, QUERY, REJECT, or SETTLE")
    db.commit()
    return {"claim_id": claim_id, "status": claim.status, "action": action}


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):
    claims = db.query(Claim).all()
    status_counts = {}
    for c in claims:
        status_counts[c.status] = status_counts.get(c.status, 0) + 1
    return {
        "total_claims": len(claims),
        "total_exposure_paise": sum(c.total_bill or 0 for c in claims),
        "status_counts": status_counts,
        "open_claims": sum(c.status not in {"APPROVED", "REJECTED", "SETTLED"} for c in claims),
        "unresolved_findings": db.query(Finding).filter(Finding.resolved == False).count(),
    }


@app.get("/api/claims/{claim_id}/explanation")
def explanation(claim_id: int, db: Session = Depends(get_db)):
    claim = db.get(Claim, claim_id)
    if not claim: raise HTTPException(404, "Claim not found")
    findings = db.query(Finding).filter(Finding.claim_id == claim_id, Finding.resolved == False).all()
    if not findings:
        text = "The available documents do not show an obvious issue. A human reviewer will make the final decision."
    else:
        text = "The claim needs review because " + "; ".join(f.title.lower() for f in findings[:4]) + "."
    return {"claim_id": claim_id, "status": claim.status, "patient_friendly_explanation": text}
