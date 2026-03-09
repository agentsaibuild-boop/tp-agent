"""
Deterministic schedule extraction from .mpp / PDF / Excel.
NO LLM - library-based parsing only.
Provenance is preserved for every task/resource.
"""
from __future__ import annotations
import uuid
import json
import hashlib
import structlog
from datetime import datetime

logger = structlog.get_logger()


def process_schedule_file(session, file_id: str, project_id: str, storage_key: str, raw: bytes, file_hash: str):
    """Extract schedule from .mpp or PDF/Excel export. Saves normalized schedule + raw tables."""
    filename = storage_key.split("/")[-1].lower()
    log = logger.bind(file_id=file_id, project_id=project_id, filename=filename)

    snapshot_id = str(uuid.uuid4())

    try:
        if filename.endswith(".mpp"):
            tasks, resources, assignments = _parse_mpp(raw, snapshot_id, file_id)
            source_type = "mpp"
        elif filename.endswith(".xlsx") or filename.endswith(".xls"):
            tasks, resources, assignments = _parse_excel(raw, snapshot_id, file_id)
            source_type = "excel_export"
        elif filename.endswith(".pdf"):
            tasks, resources, assignments = _parse_pdf_schedule(raw, snapshot_id, file_id)
            source_type = "pdf_export"
        else:
            raise ValueError(f"Unsupported schedule format: {filename}")

        _save_schedule_snapshot(session, snapshot_id, project_id, file_id, file_hash, "ok")
        _save_mpp_tables(session, project_id, snapshot_id, tasks, resources, assignments)
        _save_normalized_schedule(session, project_id, snapshot_id, file_id, file_hash, tasks, resources, source_type)

        log.info("schedule_extracted", tasks=len(tasks), resources=len(resources))

    except Exception as e:
        log.error("schedule_extraction_failed", error=str(e))
        _save_schedule_snapshot(session, snapshot_id, project_id, file_id, file_hash, "error", str(e))
        raise


def _parse_mpp(raw: bytes, snapshot_id: str, file_id: str) -> tuple[list, list, list]:
    """
    Parse MS Project .mpp using mpxj CLI JAR (Java 17, /opt/mpxj/mpxj-cli.jar).

    mpxj CLI writes output to a file (not stdout):
      java -jar mpxj-cli.jar convert source.mpp output.json

    mpxj JSON structure:
      { "project": { "tasks": [...], "resources": [...], "assignments": [...] } }

    Falls back to empty schedule on any error (logged as warning).
    """
    import subprocess
    import tempfile
    import os
    import json as _json

    tmp_mpp = None
    tmp_json = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".mpp", delete=False) as f:
            f.write(raw)
            tmp_mpp = f.name

        tmp_json = tmp_mpp.replace(".mpp", ".json")

        result = subprocess.run(
            ["/opt/mpxj/mpxj-cli.sh", tmp_mpp, tmp_json],
            capture_output=True,
            text=True,
            timeout=120,
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"mpxj exited {result.returncode}: {result.stderr.strip()[:500]}"
            )

        with open(tmp_json, "r", encoding="utf-8") as jf:
            data = _json.load(jf)

        return _normalize_mpxj_output(data, snapshot_id, file_id)

    except Exception as e:
        logger.warning("mpp_parse_failed", error=str(e), fallback="empty_schedule")
        return [], [], []
    finally:
        for path in (tmp_mpp, tmp_json):
            if path and os.path.exists(path):
                try:
                    os.unlink(path)
                except OSError:
                    pass


def _normalize_mpxj_output(data: dict, snapshot_id: str, file_id: str) -> tuple[list, list, list]:
    """
    Normalize mpxj JSON output to our schema. Preserves UniqueID provenance.

    mpxj wraps everything under {"project": {...}}.
    Falls back to top-level keys if "project" key is absent (older versions).
    """
    project = data.get("project", data)

    tasks = []
    for t in project.get("tasks", []):
        name = (t.get("name") or "").strip()
        # Skip blank, summary-only, and milestone rows
        if not name or t.get("summary") or t.get("milestone"):
            continue
        uid = t.get("uniqueID", 0)
        tasks.append({
            "mpp_task_uid": uid,
            "wbs": t.get("wbs", ""),
            "name": name,
            "start": _fmt_date(t.get("start")),
            "finish": _fmt_date(t.get("finish")),
            "duration_days": _duration_to_days(t.get("duration")),
            "percent_complete": t.get("percentageComplete", 0),
            "predecessors": [
                p.get("taskUniqueID")
                for p in t.get("predecessors", [])
                if p.get("taskUniqueID") is not None
            ],
            "resources": [],  # filled from assignments below
            "source_ref": {
                "source_type": "mpp",
                "schedule_snapshot_id": snapshot_id,
                "file_id": file_id,
                "mpp_task_uid": uid,
            },
        })

    resources = []
    for r in project.get("resources", []):
        name = (r.get("name") or "").strip()
        if not name:
            continue
        uid = r.get("uniqueID", 0)
        resources.append({
            "mpp_resource_uid": uid,
            "name": name,
            "type": _resource_type(r.get("type", "")),
            "qty": r.get("maxUnits", 1),
            "source_ref": {
                "source_type": "mpp",
                "schedule_snapshot_id": snapshot_id,
                "mpp_resource_uid": uid,
            },
        })

    resource_map = {r["mpp_resource_uid"]: r["name"] for r in resources}
    task_map = {t["mpp_task_uid"]: t for t in tasks}

    assignments = []
    for a in project.get("assignments", []):
        task_uid = a.get("taskUniqueID")
        res_uid = a.get("resourceUniqueID")
        if task_uid in task_map and res_uid in resource_map:
            task_map[task_uid]["resources"].append(resource_map[res_uid])
            assignments.append({
                "mpp_assignment_uid": a.get("uniqueID", 0),
                "task_uid": task_uid,
                "resource_uid": res_uid,
            })

    return tasks, resources, assignments


def _parse_excel(raw: bytes, snapshot_id: str, file_id: str) -> tuple[list, list, list]:
    """Parse Excel export of MS Project schedule."""
    import openpyxl, io
    wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True)
    ws = wb.active
    headers = [str(cell.value).strip() if cell.value else "" for cell in ws[1]]

    tasks = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        row_data = dict(zip(headers, row))
        name = row_data.get("Ime") or row_data.get("Name") or row_data.get("Задача") or ""
        if not name:
            continue
        uid = len(tasks) + 1
        tasks.append({
            "mpp_task_uid": uid,
            "wbs": str(row_data.get("WBS", uid)),
            "name": str(name),
            "start": _fmt_date(row_data.get("Начало") or row_data.get("Start")),
            "finish": _fmt_date(row_data.get("Край") or row_data.get("Finish")),
            "duration_days": _parse_int(row_data.get("Продължителност") or row_data.get("Duration")),
            "predecessors": [],
            "resources": [],
            "source_ref": {"source_type": "excel_export", "schedule_snapshot_id": snapshot_id, "file_id": file_id, "mpp_task_uid": uid},
        })
    return tasks, [], []


def _parse_pdf_schedule(raw: bytes, snapshot_id: str, file_id: str) -> tuple[list, list, list]:
    """Parse PDF Gantt/schedule export - best-effort text extraction."""
    import pdfplumber, io, re
    tasks = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()
            for table in tables:
                for i, row in enumerate(table):
                    if i == 0:
                        continue  # header
                    name = (row[1] if len(row) > 1 else "") or ""
                    if not name:
                        continue
                    uid = len(tasks) + 1
                    tasks.append({
                        "mpp_task_uid": uid,
                        "wbs": str(uid),
                        "name": str(name).strip(),
                        "start": None, "finish": None, "duration_days": None,
                        "predecessors": [], "resources": [],
                        "source_ref": {"source_type": "pdf_export", "schedule_snapshot_id": snapshot_id, "file_id": file_id, "mpp_task_uid": uid},
                    })
    return tasks, [], []


def _save_schedule_snapshot(session, snapshot_id, project_id, file_id, file_hash, status, error=None):
    from sqlalchemy import text
    session.execute(text("""
        INSERT INTO schedule_snapshots (id, project_id, file_id, file_hash, status, error_message)
        VALUES (:id, :project_id, :file_id, :file_hash, :status, :error)
        ON CONFLICT DO NOTHING
    """), {"id": snapshot_id, "project_id": project_id, "file_id": file_id, "file_hash": file_hash, "status": status, "error": error})
    session.commit()


def _save_mpp_tables(session, project_id, snapshot_id, tasks, resources, assignments):
    from sqlalchemy import text
    for t in tasks:
        session.execute(text("""
            INSERT INTO schedule_mpp_tasks (id, project_id, schedule_snapshot_id, mpp_task_uid, raw_json)
            VALUES (:id, :project_id, :snapshot_id, :uid, :raw)
        """), {"id": str(uuid.uuid4()), "project_id": project_id, "snapshot_id": snapshot_id, "uid": t["mpp_task_uid"], "raw": json.dumps(t)})
    for r in resources:
        session.execute(text("""
            INSERT INTO schedule_mpp_resources (id, project_id, schedule_snapshot_id, mpp_resource_uid, raw_json)
            VALUES (:id, :project_id, :snapshot_id, :uid, :raw)
        """), {"id": str(uuid.uuid4()), "project_id": project_id, "snapshot_id": snapshot_id, "uid": r["mpp_resource_uid"], "raw": json.dumps(r)})
    for a in assignments:
        session.execute(text("""
            INSERT INTO schedule_mpp_assignments (id, project_id, schedule_snapshot_id, mpp_assignment_uid, raw_json)
            VALUES (:id, :project_id, :snapshot_id, :uid, :raw)
        """), {"id": str(uuid.uuid4()), "project_id": project_id, "snapshot_id": snapshot_id, "uid": a["mpp_assignment_uid"], "raw": json.dumps(a)})
    session.commit()


def _save_normalized_schedule(session, project_id, snapshot_id, file_id, file_hash, tasks, resources, source_type):
    from sqlalchemy import text
    # Increment version per project so order_by(version.desc()) is deterministic
    ver_result = session.execute(text("""
        SELECT COALESCE(MAX(version), 0) + 1 FROM schedule_normalized WHERE project_id = :project_id
    """), {"project_id": project_id})
    version = ver_result.scalar()
    schedule_json = {
        "schedule_snapshot_id": snapshot_id,
        "source": {"file_id": file_id, "file_hash": file_hash, "source_type": source_type, "extracted_at": datetime.utcnow().isoformat()},
        "tasks": tasks,
        "resources": resources,
    }
    session.execute(text("""
        INSERT INTO schedule_normalized (id, project_id, schedule_snapshot_id, schedule_json, version)
        VALUES (:id, :project_id, :snapshot_id, :schedule_json, :version)
    """), {"id": str(uuid.uuid4()), "project_id": project_id, "snapshot_id": snapshot_id, "schedule_json": json.dumps(schedule_json), "version": version})
    session.commit()


def _fmt_date(val) -> str | None:
    if val is None:
        return None
    if isinstance(val, str):
        return val[:10]  # take YYYY-MM-DD
    try:
        return val.strftime("%Y-%m-%d")
    except Exception:
        return str(val)


def _duration_to_days(duration_str) -> int | None:
    if not duration_str:
        return None
    import re
    m = re.search(r'(\d+)', str(duration_str))
    return int(m.group(1)) if m else None


def _parse_int(val) -> int | None:
    try:
        return int(float(str(val)))
    except Exception:
        return None


def _resource_type(type_str: str) -> str:
    s = str(type_str).lower()
    if "work" in s or "labor" in s or "person" in s:
        return "person"
    if "material" in s:
        return "material"
    if "cost" in s:
        return "other"
    return "machine"
