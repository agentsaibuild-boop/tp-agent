from __future__ import annotations
import io
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH


def build_docx(
    outline_json: dict,
    gen_map: dict[str, dict],  # section_uid -> {text: "..."}
    project_meta: dict,
) -> bytes:
    """
    Build a .docx from the locked outline + generated texts.
    Evidence/sources are NOT included in the document.
    """
    doc = Document()

    # Title
    title = doc.add_heading(outline_json.get("title", "Техническо предложение"), level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Meta paragraph (name, date) - no sources
    if project_meta.get("project_id"):
        meta_para = doc.add_paragraph()
        meta_para.add_run(f"Дата на генериране: {project_meta.get('generated_at', '')}").italic = True

    doc.add_paragraph()  # spacer

    # Render sections recursively
    _render_sections(doc, outline_json.get("sections", []), gen_map, level=1)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _render_sections(doc: Document, sections: list[dict], gen_map: dict, level: int):
    for section in sections:
        uid = section.get("section_uid", "")
        numbering = section.get("numbering", "")
        title = section.get("title", "")

        heading_text = f"{numbering} {title}".strip()
        # Map level: 1→Heading 1, 2→Heading 2, 3→Heading 3 (max)
        heading_level = min(level, 3)
        doc.add_heading(heading_text, level=heading_level)

        # Add generated text if available
        if uid in gen_map:
            text = gen_map[uid].get("text", "")
            if text:
                # Split on double newlines for paragraphs
                paragraphs = text.split("\n\n")
                for para_text in paragraphs:
                    para_text = para_text.strip()
                    if para_text:
                        # Remove [ЛИПСВА ИНФОРМАЦИЯ] markers in export (leave placeholder text)
                        doc.add_paragraph(para_text)

        # Render children
        if section.get("children"):
            _render_sections(doc, section["children"], gen_map, level=level + 1)
