export interface Project {
  id: string;
  name: string;
  location?: string;
  description?: string;
  contracting_authority?: string;
  tender_date?: string;
  created_at: string;
}

export interface ProjectFile {
  id: string;
  module: "examples" | "tender_docs" | "schedule";
  filename: string;
  file_hash?: string;
  ingest_status: "pending" | "processing" | "done" | "error";
  ingest_error?: string | null;
  uploaded_at: string;
}

export interface OutlineSection {
  section_uid: string;
  numbering: string;
  title: string;
  origin: "tender_required" | "tender_inferred" | "template" | "user_added";
  children: OutlineSection[];
}

export interface TPOutline {
  outline_id: string;
  version: number;
  status_locked: boolean;
  approved_at?: string;
  outline: {
    title: string;
    sections: OutlineSection[];
  };
}

export interface ScheduleTask {
  mpp_task_uid: number;
  wbs?: string;
  name: string;
  start?: string;
  finish?: string;
  duration_days?: number;
  resources: string[];
  predecessors: number[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  trace_id?: string;
  ui_actions?: UIAction[];
  warnings?: Warning[];
}

export interface UIAction {
  type: string;
  payload: Record<string, unknown>;
}

export interface Warning {
  code: string;
  severity: "info" | "warning" | "error" | "critical";
  message: string;
}

export interface Generation {
  generation_id: string;
  section_uid: string;
  text: string;
  evidence_map: EvidenceParagraph[];
  verifier?: VerifierResult;
  trace_id: string;
}

export interface EvidenceParagraph {
  paragraph_uid: string;
  evidence_status: "fresh" | "stale" | "missing";
  used_sources: UsedSource[];
}

export interface UsedSource {
  type: "tender_doc" | "schedule" | "lex" | "example_tp";
  file_id?: string;
  chunk_id?: string;
  page?: number;
  schedule_snapshot_id?: string;
  mpp_task_uid?: number;
  field?: string;
  snapshot_id?: string;
  act_name?: string;
  article_ref?: string;
  snippet_kind?: string;
}

export interface VerifierResult {
  warnings: VerifierWarning[];
  conflicts: VerifierConflict[];
  questions_to_user: QuestionToUser[];
  needs_user_action: boolean;
}

export interface VerifierWarning {
  code: string;
  severity: string;
  message: string;
  suggested_actions: string[];
}

export interface VerifierConflict {
  conflict_id: string;
  summary: string;
  required_action: string;
}

export interface QuestionToUser {
  field: string;
  question: string;
}
