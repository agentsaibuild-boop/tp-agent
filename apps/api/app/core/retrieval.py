from __future__ import annotations
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from app.models.chunk import ExtractedChunk, ExampleSnippet
from app.models.legislation import LexChunk
from app.config import get_settings

settings = get_settings()


async def get_embedding(query: str) -> list[float]:
    """Get embedding vector for query text via OpenAI."""
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.embeddings.create(input=query, model="text-embedding-3-small")
    return response.data[0].embedding


async def retrieve_chunks(
    project_id: str,
    module: str,
    query: str | None = None,
    top_k: int = 8,
    db: AsyncSession = None,
    embedding: list[float] | None = None,
) -> list[dict]:
    """Retrieve relevant chunks from extracted_chunks using vector similarity."""
    if query and db:
        if embedding is None:
            embedding = await get_embedding(query)
        # pgvector cosine similarity query
        stmt = text("""
            SELECT id, text, page, section_path, meta_json,
                   1 - (embedding <=> :embedding) AS similarity
            FROM extracted_chunks
            WHERE project_id = :project_id
              AND chunk_type NOT IN ('heading')
              AND (:module IS NULL OR file_id IN (
                  SELECT id FROM project_files WHERE project_id = :project_id AND module = :module
              ))
            ORDER BY embedding <=> :embedding
            LIMIT :top_k
        """)
        result = await db.execute(stmt, {
            "embedding": str(embedding),
            "project_id": str(project_id),
            "module": module,
            "top_k": top_k,
        })
        rows = result.fetchall()
        return [{"id": str(r.id), "text": r.text, "page": r.page, "similarity": r.similarity} for r in rows]

    # Fallback: get latest chunks filtered by module
    from app.models.project import ProjectFile
    base_stmt = select(ExtractedChunk).where(ExtractedChunk.project_id == uuid.UUID(project_id))
    if module:
        base_stmt = base_stmt.where(
            ExtractedChunk.file_id.in_(
                select(ProjectFile.id).where(
                    ProjectFile.project_id == uuid.UUID(project_id),
                    ProjectFile.module == module,
                )
            )
        )
    result = await db.execute(base_stmt.limit(top_k))
    chunks = result.scalars().all()
    return [{"id": str(c.id), "text": c.text, "page": c.page} for c in chunks]


async def retrieve_lex_chunks(
    project_id: str,
    query: str,
    top_k: int = 5,
    db: AsyncSession = None,
    embedding: list[float] | None = None,
) -> list[dict]:
    """Retrieve relevant Lex chunks using vector similarity."""
    if not db:
        return []
    if embedding is None:
        embedding = await get_embedding(query)
    stmt = text("""
        SELECT id, act_name, article_ref, text, snapshot_id,
               1 - (embedding <=> :embedding) AS similarity
        FROM lex_chunks
        WHERE project_id = :project_id
        ORDER BY embedding <=> :embedding
        LIMIT :top_k
    """)
    result = await db.execute(stmt, {
        "embedding": str(embedding),
        "project_id": str(project_id),
        "top_k": top_k,
    })
    rows = result.fetchall()
    return [
        {
            "id": str(r.id),
            "act_name": r.act_name,
            "article_ref": r.article_ref,
            "text": r.text,
            "snapshot_id": str(r.snapshot_id),
        }
        for r in rows
    ]


async def retrieve_example_snippets(
    project_id: str,
    query: str,
    top_k: int = 5,
    db: AsyncSession = None,
    embedding: list[float] | None = None,
) -> list[dict]:
    """Retrieve relevant example snippets using vector similarity."""
    if not db:
        return []
    if embedding is None:
        embedding = await get_embedding(query)
    stmt = text("""
        SELECT id, chunk_id, text, snippet_kind, topics_json,
               applicability_rules_json, risk_flags_json, source_group,
               1 - (embedding <=> :embedding) AS similarity
        FROM example_snippets
        WHERE project_id = :project_id
        ORDER BY embedding <=> :embedding
        LIMIT :top_k
    """)
    result = await db.execute(stmt, {
        "embedding": str(embedding),
        "project_id": str(project_id),
        "top_k": top_k,
    })
    rows = result.fetchall()
    return [
        {
            "id": str(r.id),
            "chunk_id": str(r.chunk_id),
            "text": r.text,
            "snippet_kind": r.snippet_kind,
            "topics": r.topics_json,
            "applicability_rules": r.applicability_rules_json,
            "risk_flags": r.risk_flags_json,
            "source_group": r.source_group,
        }
        for r in rows
    ]
