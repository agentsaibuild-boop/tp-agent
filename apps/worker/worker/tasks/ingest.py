"""
Deterministic ingest/transform pipeline (NO LLM).
Handles: PDF/DOCX text extraction, OCR, chunking, embedding generation,
auto-tagging of example snippets.
"""
from __future__ import annotations
import uuid
import hashlib
import structlog
import json

logger = structlog.get_logger()


def process_file(
    file_id: str,
    project_id: str,
    module: str,  # examples|tender_docs|schedule|legislation
    storage_key: str,
    file_hash: str,
):
    """Main ingest entry point dispatched by RQ."""
    log = logger.bind(file_id=file_id, project_id=project_id, module=module)
    log.info("ingest_start")

    from worker.db import get_session
    from worker.storage import download_file

    session = get_session()
    try:
        _update_file_status(session, file_id, "processing")
        raw = download_file(storage_key)

        if module == "schedule":
            _process_schedule(session, file_id, project_id, storage_key, raw, file_hash)
        else:
            chunks = _extract_and_chunk(raw, storage_key)
            embeddings = _embed_chunks([c["text"] for c in chunks])
            _save_chunks(session, file_id, project_id, module, chunks, embeddings)

            if module == "examples":
                _autotag_examples(session, file_id, project_id, chunks, embeddings)

        _update_file_status(session, file_id, "done")
        log.info("ingest_done", num_chunks=len(chunks) if module != "schedule" else 0)

    except Exception as e:
        log.error("ingest_error", error=str(e))
        _update_file_status(session, file_id, "error", str(e))
        raise
    finally:
        session.close()


def _extract_and_chunk(raw: bytes, storage_key: str) -> list[dict]:
    """Extract text and split into chunks. Deterministic, no LLM."""
    filename = storage_key.split("/")[-1].lower()

    if filename.endswith(".pdf"):
        text_pages = _extract_pdf(raw)
    elif filename.endswith(".docx"):
        text_pages = _extract_docx(raw)
    else:
        text_pages = [(1, raw.decode("utf-8", errors="replace"))]

    chunks = []
    for page_num, text in text_pages:
        # Split into ~500 token chunks with 50 token overlap
        page_chunks = _split_text(text, chunk_size=500, overlap=50)
        for i, chunk_text in enumerate(page_chunks):
            chunks.append({
                "id": str(uuid.uuid4()),
                "text": chunk_text,
                "page": page_num,
                "section_path": f"page_{page_num}_chunk_{i}",
                "chunk_type": "text",
            })
    return chunks


def _extract_pdf(raw: bytes) -> list[tuple[int, str]]:
    """Extract text from PDF using pdfplumber, OCR as fallback."""
    import pdfplumber
    import io
    results = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            text = page.extract_text() or ""
            if not text.strip():
                # OCR fallback
                text = _ocr_page(page)
            if text.strip():
                results.append((i, text))
    return results


def _ocr_page(page) -> str:
    """OCR a pdfplumber page using Tesseract (Bulgarian + English)."""
    try:
        import pytesseract
        from PIL import Image
        import io
        img = page.to_image(resolution=300).original
        return pytesseract.image_to_string(img, lang="bul+eng")
    except Exception:
        return ""


def _extract_docx(raw: bytes) -> list[tuple[int, str]]:
    """Extract text from DOCX, treating each paragraph as sequential text."""
    from docx import Document
    import io
    doc = Document(io.BytesIO(raw))
    full_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    return [(1, full_text)]


def _split_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Simple word-boundary chunking."""
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunk = " ".join(words[start:end])
        if chunk.strip():
            chunks.append(chunk)
        start = end - overlap
    return chunks


def _embed_chunks(texts: list[str]) -> list[list[float]]:
    """Generate embeddings using OpenAI text-embedding-3-small (batch)."""
    import os
    from openai import OpenAI
    if not texts:
        return []
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))
    response = client.embeddings.create(input=texts, model="text-embedding-3-small")
    return [item.embedding for item in response.data]


def _save_chunks(session, file_id: str, project_id: str, module: str, chunks: list[dict], embeddings: list[list[float]]):
    """Save extracted chunks + embeddings to DB."""
    from sqlalchemy import text
    for chunk, emb in zip(chunks, embeddings):
        session.execute(text("""
            INSERT INTO extracted_chunks (id, project_id, file_id, chunk_type, text, page, section_path, embedding, meta_json)
            VALUES (:id, :project_id, :file_id, :chunk_type, :text, :page, :section_path, :embedding, :meta_json)
        """), {
            "id": chunk["id"],
            "project_id": project_id,
            "file_id": file_id,
            "chunk_type": chunk["chunk_type"],
            "text": chunk["text"],
            "page": chunk["page"],
            "section_path": chunk["section_path"],
            "embedding": str(emb),
            "meta_json": json.dumps({"module": module}),
        })
    session.commit()


def _autotag_examples(session, file_id: str, project_id: str, chunks: list[dict], embeddings: list[list[float]]):
    """
    Auto-tag example TP snippets: detect generic_boilerplate vs context_specific,
    identify risk_flags (numbers, specific models, staff counts).
    Deterministic rules - no LLM.
    """
    import re
    from sqlalchemy import text as sql_text

    NUMBER_PATTERN = re.compile(r'\b\d+[\.,]?\d*\s*(бр|кг|т|м|лв|лева|дни|месец|год|%|мВт|кВт)\b', re.IGNORECASE)
    MODEL_PATTERN = re.compile(r'\b[A-Z]{2,}-?\d{3,}\b')  # e.g. CAT-320, PC200
    STAFF_PATTERN = re.compile(r'\b(инженер|техник|специалист|ръководител|лице)\s+\d+\b', re.IGNORECASE)

    for chunk, emb in zip(chunks, embeddings):
        text = chunk["text"]
        risk_flags = []
        if NUMBER_PATTERN.search(text):
            risk_flags.append("contains_numbers")
        if MODEL_PATTERN.search(text):
            risk_flags.append("mentions_specific_models")
        if STAFF_PATTERN.search(text):
            risk_flags.append("mentions_staff_counts")

        snippet_kind = "context_specific" if risk_flags else "generic_boilerplate"

        session.execute(sql_text("""
            INSERT INTO example_snippets
              (id, project_id, file_id, chunk_id, text, embedding, snippet_kind, topics_json, applicability_rules_json, risk_flags_json)
            VALUES
              (:id, :project_id, :file_id, :chunk_id, :text, :embedding, :snippet_kind, :topics, :rules, :flags)
        """), {
            "id": str(uuid.uuid4()),
            "project_id": project_id,
            "file_id": file_id,
            "chunk_id": chunk["id"],
            "text": text,
            "embedding": str(emb),
            "snippet_kind": snippet_kind,
            "topics": json.dumps([]),
            "rules": json.dumps({}),
            "flags": json.dumps(risk_flags),
        })
    session.commit()


def _process_schedule(session, file_id: str, project_id: str, storage_key: str, raw: bytes, file_hash: str):
    """Dispatch to schedule-specific ingest."""
    from worker.tasks.schedule import process_schedule_file
    process_schedule_file(session, file_id, project_id, storage_key, raw, file_hash)


def _update_file_status(session, file_id: str, status: str, error: str | None = None):
    from sqlalchemy import text
    session.execute(text("""
        UPDATE project_files SET ingest_status = :status, ingest_error = :error WHERE id = :id
    """), {"status": status, "error": error, "id": file_id})
    session.commit()
