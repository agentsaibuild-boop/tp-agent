import axios from "axios";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export const api = axios.create({
  baseURL: API_URL,
  headers: { "Content-Type": "application/json" },
});

// Attach JWT from localStorage on every request
api.interceptors.request.use((config) => {
  const token = typeof window !== "undefined" ? localStorage.getItem("tp_token") : null;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Redirect to /login on 401
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err?.response?.status === 401 && typeof window !== "undefined") {
      const isLoginPage = window.location.pathname === "/login";
      if (!isLoginPage) {
        localStorage.removeItem("tp_token");
        window.location.href = "/login";
      }
    }
    return Promise.reject(err);
  }
);

// Auth
export const register = (email: string, password: string, displayName: string) =>
  api.post("/auth/register", { email, password, display_name: displayName }).then((r) => r.data);

export const login = (email: string, password: string) => {
  const form = new URLSearchParams();
  form.append("username", email);
  form.append("password", password);
  return api.post("/auth/token", form, {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  }).then((r) => {
    localStorage.setItem("tp_token", r.data.access_token);
    return r.data;
  });
};

export const logout = () => {
  localStorage.removeItem("tp_token");
  window.location.href = "/login";
};

export const getMe = () => api.get("/auth/me").then((r) => r.data);

// Projects
export const createProject = (data: Record<string, unknown>) =>
  api.post("/projects/", data).then((r) => r.data);

export const listProjects = () =>
  api.get("/projects/").then((r) => r.data);

export const getProject = (id: string) =>
  api.get(`/projects/${id}`).then((r) => r.data);

// Files
export const uploadFile = (projectId: string, module: string, file: File) => {
  const fd = new FormData();
  fd.append("module", module);
  fd.append("file", file);
  return api.post(`/projects/${projectId}/files/`, fd, {
    headers: { "Content-Type": "multipart/form-data" },
  }).then((r) => r.data);
};

export const listFiles = (projectId: string) =>
  api.get(`/projects/${projectId}/files/`).then((r) => r.data);

// Outline
export const generateOutline = (projectId: string) =>
  api.post(`/projects/${projectId}/outline/generate`).then((r) => r.data);

export const getOutline = (projectId: string) =>
  api.get(`/projects/${projectId}/outline/`).then((r) => r.data);

export const lockOutline = (projectId: string) =>
  api.post(`/projects/${projectId}/outline/lock`, { approved_by: "user" }).then((r) => r.data);

// Schedule
export const getSchedule = (projectId: string) =>
  api.get(`/projects/${projectId}/schedule/`).then((r) => r.data);

export const lockSchedule = (projectId: string) =>
  api.post(`/projects/${projectId}/schedule/lock`, { approved_by: "user" }).then((r) => r.data);

// Chat (Orchestrator)
export const sendChatMessage = (projectId: string, message: string, traceId?: string) =>
  api.post(`/projects/${projectId}/chat/`, { message, trace_id: traceId }).then((r) => r.data);

export const getChatHistory = (projectId: string, limit = 100) =>
  api.get(`/projects/${projectId}/chat/history`, { params: { limit } }).then((r) => r.data);

// Drafting
export const generateSection = (projectId: string, sectionUid: string, variant = "A") =>
  api.post(`/projects/${projectId}/drafting/generate`, { section_uid: sectionUid, variant }).then((r) => r.data);

export const getGeneration = (projectId: string, sectionUid: string) =>
  api.get(`/projects/${projectId}/drafting/${sectionUid}`).then((r) => r.data);

// Export
export const preExportCheck = (projectId: string) =>
  api.get(`/projects/${projectId}/export/precheck`).then((r) => r.data);

export const downloadDocx = async (projectId: string, force = false): Promise<void> => {
  const token = typeof window !== "undefined" ? localStorage.getItem("tp_token") : null;
  const url = `${API_URL}/projects/${projectId}/export/docx${force ? "?force=true" : ""}`;
  const response = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    throw new Error(`Export failed: ${response.status}`);
  }
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objectUrl;
  a.download = `technical-proposal-${projectId}.docx`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(objectUrl);
};

// Drafting - generate all sections (returns raw Response for streaming)
export const generateAllSections = (
  projectId: string,
  variant = "A",
  force = false,
  signal?: AbortSignal,
): Promise<Response> => {
  const token = typeof window !== "undefined" ? localStorage.getItem("tp_token") : null;
  return fetch(`${API_URL}/projects/${projectId}/drafting/generate-all`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ variant, force }),
    signal,
  });
};

// Legislation
export const submitLexUrl = (projectId: string, actName: string, lexUrl: string) =>
  api.post(`/projects/${projectId}/legislation`, { act_name: actName, lex_url: lexUrl }).then((r) => r.data);

export const listLexSnapshots = (projectId: string) =>
  api.get(`/projects/${projectId}/legislation`).then((r) => r.data);

export const suggestLaws = (projectId: string) =>
  api.get(`/projects/${projectId}/legislation/suggest`).then((r) => r.data);

export const getLexSnapshot = (projectId: string, snapshotId: string) =>
  api.get(`/projects/${projectId}/legislation/${snapshotId}`).then((r) => r.data);

export const getLexChunks = (projectId: string, snapshotId: string) =>
  api.get(`/projects/${projectId}/legislation/${snapshotId}/chunks`).then((r) => r.data);

export const deleteLexSnapshot = (projectId: string, snapshotId: string) =>
  api.delete(`/projects/${projectId}/legislation/${snapshotId}`);

// Job status (RQ)
export const getJobStatus = (jobId: string) =>
  api.get(`/jobs/${jobId}`).then((r) => r.data);

// File ingest status (polling)
export const getFileStatus = (projectId: string, fileId: string) =>
  api.get(`/projects/${projectId}/files/${fileId}/status`).then((r) => r.data);
