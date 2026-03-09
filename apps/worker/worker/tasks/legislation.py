"""
Deterministic Lex.bg fetch + snapshot + parsing.
Creates immutable snapshots (append-only).
NO LLM - only HTTP fetch + HTML parsing.

Verification:
- H1 tag is checked against act_name
- Page must contain "Обн." or "Чл." to confirm it is a normative act
- If fewer than 3 articles parsed → warning (likely a fragment page)
"""
from __future__ import annotations
import uuid
import hashlib
import json
import re
import structlog
from datetime import datetime

logger = structlog.get_logger()


def fetch_lex_snapshot(project_id: str, act_name: str, lex_url: str):
    """Fetch a normative act from Lex.bg and save immutable snapshot."""
    log = logger.bind(project_id=project_id, act_name=act_name)
    log.info("lex_fetch_start")

    from worker.db import get_session
    from worker.storage import upload_file

    session = get_session()
    snapshot_id = str(uuid.uuid4())

    try:
        raw_html, normalized_text, soup = _fetch_and_normalize(lex_url)
        content_hash = hashlib.sha256(raw_html.encode()).hexdigest()

        # --- Verify page integrity before storing ---
        verification_warnings = _verify_page_integrity(soup, act_name)

        # Store raw HTML and normalized text in MinIO (immutable)
        raw_key = f"{project_id}/lex/{snapshot_id}/raw.html"
        text_key = f"{project_id}/lex/{snapshot_id}/normalized.txt"
        upload_file(raw_key, raw_html.encode(), "text/html")
        upload_file(text_key, normalized_text.encode(), "text/plain")

        # Save snapshot record (includes verification_warnings)
        _save_snapshot(
            session, snapshot_id, project_id, act_name, lex_url,
            content_hash, raw_key, text_key, verification_warnings,
        )

        # Parse into chunks (by article)
        chunks = _parse_articles(normalized_text, act_name, snapshot_id)

        # Warn if very few articles found (likely a fragment or error page)
        if 0 < len(chunks) < 3:
            verification_warnings.append(
                f"Открити са само {len(chunks)} член(а) - страницата може да е фрагмент, не пълен закон."
            )
            _update_warnings(session, snapshot_id, verification_warnings)

        # Embed and save
        if chunks:
            texts = [c["text"] for c in chunks]
            embeddings = _embed_texts(texts)
            _save_chunks(session, project_id, snapshot_id, chunks, embeddings)

        log.info(
            "lex_fetch_done",
            snapshot_id=snapshot_id,
            chunks=len(chunks),
            warnings=len(verification_warnings),
        )

    except Exception as e:
        log.error("lex_fetch_error", error=str(e))
        raise
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Fetch + normalize
# ---------------------------------------------------------------------------

def _fetch_and_normalize(lex_url: str) -> tuple[str, str, object]:
    """Fetch HTML from Lex.bg, return (raw_html, normalized_text, soup)."""
    import httpx
    from bs4 import BeautifulSoup

    headers = {"User-Agent": "TP-Agent/1.0 (legal research tool; contact: admin@tpagent.bg)"}
    resp = httpx.get(lex_url, headers=headers, timeout=30, follow_redirects=True)
    resp.raise_for_status()

    raw_html = resp.text
    soup = BeautifulSoup(raw_html, "lxml")

    # Remove navigation, scripts, styles
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    # Extract main content
    content = soup.find("div", class_=re.compile(r"act|content|lex", re.I))
    if not content:
        content = soup.find("body")

    normalized = content.get_text(separator="\n", strip=True) if content else soup.get_text(separator="\n", strip=True)
    normalized = re.sub(r'\n{3,}', '\n\n', normalized)

    return raw_html, normalized, soup


# ---------------------------------------------------------------------------
# Page integrity verification
# ---------------------------------------------------------------------------

def _verify_page_integrity(soup, act_name: str) -> list[str]:
    """
    Secondary check via H1 and page content indicators.
    Returns list of warning strings (empty = all OK).
    """
    warnings: list[str] = []

    # 1. H1 check - does the page title match the expected act_name?
    h1 = soup.find("h1")
    h1_text = h1.get_text(strip=True) if h1 else ""

    if not h1_text:
        warnings.append(
            "Страницата няма H1 заглавие. Провери дали URL води към конкретен нормативен акт."
        )
    else:
        # Normalize both for comparison (lowercase, remove extra spaces)
        h1_norm = re.sub(r'\s+', ' ', h1_text.lower())
        act_norm = re.sub(r'\s+', ' ', act_name.lower())

        # Accept match if either contains the other or significant word overlap
        act_words = set(w for w in act_norm.split() if len(w) > 3)
        h1_words = set(w for w in h1_norm.split() if len(w) > 3)
        overlap = act_words & h1_words

        if not overlap and act_norm not in h1_norm and h1_norm not in act_norm:
            warnings.append(
                f"H1 на страницата е '{h1_text[:120]}', "
                f"което не съответства на зададеното '{act_name}'. "
                f"Провери дали URL е правилен."
            )

    # 2. "Обн." check - normative acts in Bulgaria always contain publication reference
    full_text = soup.get_text()
    has_obn = bool(re.search(r'Обн\.', full_text))
    has_articles = bool(re.search(r'Чл\.\s*\d+', full_text, re.IGNORECASE))

    if not has_obn and not has_articles:
        warnings.append(
            "Не е открито 'Обн.' (обнародване в ДВ) нито членове (Чл. X). "
            "Страницата може да не е нормативен акт, а резултат от търсене или фрагмент."
        )
    elif not has_obn:
        warnings.append(
            "Не е открито 'Обн.' (обнародване в Държавен вестник). "
            "Провери дали страницата съдържа пълния закон с действащата редакция."
        )

    return warnings


# ---------------------------------------------------------------------------
# Article parsing
# ---------------------------------------------------------------------------

def _parse_articles(text: str, act_name: str, snapshot_id: str) -> list[dict]:
    """
    Split normalized law text into chunks by article (чл./член/ал.).
    Each chunk = one article or clause.
    """
    article_pattern = re.compile(
        r'(?:Чл(?:ен)?\.?\s*(\d+[а-я]?)\.?(?:\s*\([\d]+\))?)',
        re.IGNORECASE
    )

    chunks = []
    positions = [(m.start(), m.group()) for m in article_pattern.finditer(text)]

    for i, (start, article_header) in enumerate(positions):
        end = positions[i + 1][0] if i + 1 < len(positions) else len(text)
        chunk_text = text[start:end].strip()
        if len(chunk_text) < 10:
            continue

        num_match = re.search(r'\d+[а-я]?', article_header)
        article_num = num_match.group() if num_match else str(i + 1)
        article_ref = f"чл. {article_num}"

        chunks.append({
            "id": str(uuid.uuid4()),
            "act_name": act_name,
            "snapshot_id": snapshot_id,
            "article_ref": article_ref,
            "text": chunk_text[:2000],
        })

    # Fallback: if no articles found, create one chunk from full text
    if not chunks and text.strip():
        chunks.append({
            "id": str(uuid.uuid4()),
            "act_name": act_name,
            "snapshot_id": snapshot_id,
            "article_ref": "общо",
            "text": text[:2000],
        })

    return chunks


# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------

def _embed_texts(texts: list[str]) -> list[list[float]]:
    import os
    from openai import OpenAI
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))
    response = client.embeddings.create(input=texts, model="text-embedding-3-small")
    return [item.embedding for item in response.data]


# ---------------------------------------------------------------------------
# DB helpers
# ---------------------------------------------------------------------------

def _save_snapshot(
    session, snapshot_id, project_id, act_name, lex_url,
    content_hash, raw_key, text_key, verification_warnings,
):
    from sqlalchemy import text
    session.execute(text("""
        INSERT INTO lex_snapshots
          (id, project_id, act_name, lex_url, snapshot_id, content_hash,
           storage_keys, verification_warnings)
        VALUES
          (:id, :project_id, :act_name, :lex_url, :snapshot_id, :content_hash,
           :storage_keys, :verification_warnings)
    """), {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "act_name": act_name,
        "lex_url": lex_url,
        "snapshot_id": snapshot_id,
        "content_hash": content_hash,
        "storage_keys": json.dumps({"raw_html": raw_key, "normalized_text": text_key}),
        "verification_warnings": json.dumps(verification_warnings),
    })
    session.commit()


def _update_warnings(session, snapshot_id: str, warnings: list[str]):
    """Patch verification_warnings after article count is known."""
    from sqlalchemy import text
    session.execute(text("""
        UPDATE lex_snapshots
        SET verification_warnings = :warnings
        WHERE snapshot_id = :snapshot_id
    """), {
        "warnings": json.dumps(warnings),
        "snapshot_id": snapshot_id,
    })
    session.commit()


def _save_chunks(session, project_id, snapshot_id, chunks, embeddings):
    from sqlalchemy import text
    for chunk, emb in zip(chunks, embeddings):
        session.execute(text("""
            INSERT INTO lex_chunks (id, project_id, snapshot_id, act_name, article_ref, text, embedding)
            VALUES (:id, :project_id, :snapshot_id, :act_name, :article_ref, :text, :embedding)
        """), {
            "id": chunk["id"],
            "project_id": project_id,
            "snapshot_id": snapshot_id,
            "act_name": chunk["act_name"],
            "article_ref": chunk["article_ref"],
            "text": chunk["text"],
            "embedding": str(emb),
        })
    session.commit()
