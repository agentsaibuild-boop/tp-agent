"use client";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  listLexSnapshots,
  suggestLaws,
  submitLexUrl,
  getLexChunks,
  deleteLexSnapshot,
} from "@/lib/api";

interface Props {
  projectId: string;
}

interface LexSnapshotSummary {
  id: string;
  snapshot_id: string;
  act_name: string;
  lex_url: string;
  fetched_at: string;
  content_hash: string;
  chunk_count: number;
  verification_warnings: string[];
}

interface DetectedLaw {
  abbr: string;
  full_name: string;
  citation_count: number;
  already_fetched: boolean;
  lex_search_url: string;
}

interface LexChunk {
  id: string;
  article_ref: string;
  text: string;
}

export default function LegislationPanel({ projectId }: Props) {
  const qc = useQueryClient();
  const [actName, setActName] = useState("");
  const [lexUrl, setLexUrl] = useState("");
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitSuccess, setSubmitSuccess] = useState<string | null>(null);
  const [expandedSnapshot, setExpandedSnapshot] = useState<string | null>(null);
  const [expandedChunks, setExpandedChunks] = useState<Record<string, LexChunk[]>>({});

  const { data: snapshots = [], isLoading } = useQuery<LexSnapshotSummary[]>({
    queryKey: ["lex_snapshots", projectId],
    queryFn: () => listLexSnapshots(projectId),
    refetchInterval: 5000, // poll every 5s to pick up completed fetch jobs
  });

  const { data: suggest, isLoading: suggestLoading, refetch: refetchSuggest } = useQuery({
    queryKey: ["lex_suggest", projectId],
    queryFn: () => suggestLaws(projectId),
    enabled: false, // manual trigger
  });

  const submitMutation = useMutation({
    mutationFn: () => submitLexUrl(projectId, actName, lexUrl),
    onSuccess: (data) => {
      setSubmitSuccess(`Заявката е поставена на опашка (job: ${data.job_id}). Списъкът ще се обнови автоматично.`);
      setSubmitError(null);
      setActName("");
      setLexUrl("");
      qc.invalidateQueries({ queryKey: ["lex_snapshots", projectId] });
    },
    onError: (err: any) => {
      setSubmitError(err?.response?.data?.detail || "Неуспешно изпращане.");
      setSubmitSuccess(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (snapshotId: string) => deleteLexSnapshot(projectId, snapshotId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["lex_snapshots", projectId] }),
  });

  const loadChunks = async (snapshotId: string) => {
    if (expandedChunks[snapshotId]) return;
    const chunks = await getLexChunks(projectId, snapshotId);
    setExpandedChunks((prev) => ({ ...prev, [snapshotId]: chunks }));
  };

  const toggleSnapshot = async (snapshotId: string) => {
    if (expandedSnapshot === snapshotId) {
      setExpandedSnapshot(null);
    } else {
      setExpandedSnapshot(snapshotId);
      await loadChunks(snapshotId);
    }
  };

  const fillFromSuggest = (law: DetectedLaw) => {
    setActName(law.full_name);
    setLexUrl(law.lex_search_url.replace("/search?q=", "/laws/show/"));
    // Note: we pre-fill act_name but user must supply the correct permalink
  };

  return (
    <div className="p-4 space-y-6 max-w-3xl">
      {/* ------------------------------------------------------------------ */}
      {/* Submit new URL                                                       */}
      {/* ------------------------------------------------------------------ */}
      <div className="card p-4 space-y-3">
        <h2 className="font-semibold text-base">Добавяне на нормативен акт от Lex.bg</h2>
        <p className="text-xs text-gray-500">
          Всяко изпращане извлича свежа версия. Предишните snapshot-и се запазват.
        </p>
        <div className="space-y-2">
          <input
            className="input w-full"
            placeholder="Наименование на акта (напр. Закон за устройство на територията)"
            value={actName}
            onChange={(e) => setActName(e.target.value)}
          />
          <input
            className="input w-full"
            placeholder="URL от lex.bg (напр. https://lex.bg/laws/ldoc/...)"
            value={lexUrl}
            onChange={(e) => setLexUrl(e.target.value)}
          />
        </div>
        {submitError && (
          <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded px-3 py-2">{submitError}</p>
        )}
        {submitSuccess && (
          <p className="text-sm text-green-700 bg-green-50 border border-green-200 rounded px-3 py-2">{submitSuccess}</p>
        )}
        <button
          className="btn-primary"
          onClick={() => submitMutation.mutate()}
          disabled={submitMutation.isPending || !actName.trim() || !lexUrl.trim()}
        >
          {submitMutation.isPending ? "Изпращане..." : "Изтегли и индексирай"}
        </button>
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* Auto-detect laws from project docs                                  */}
      {/* ------------------------------------------------------------------ */}
      <div className="card p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="font-semibold text-base">Открити цитирания в документацията</h2>
            <p className="text-xs text-gray-500">Анализ на качените файлове за препратки към закони.</p>
          </div>
          <button
            className="btn-secondary text-sm"
            onClick={() => refetchSuggest()}
            disabled={suggestLoading}
          >
            {suggestLoading ? "Анализиране..." : "Анализирай"}
          </button>
        </div>
        {suggest && (
          <div className="space-y-2">
            {suggest.detected.length === 0 ? (
              <p className="text-sm text-gray-500">Не са открити препратки към познати закони.</p>
            ) : (
              suggest.detected.map((law: DetectedLaw) => (
                <div
                  key={law.abbr}
                  className="flex items-center justify-between p-3 rounded-lg border bg-gray-50"
                >
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-blue-700">{law.abbr}</span>
                      <span className="text-sm">{law.full_name}</span>
                      {law.already_fetched && (
                        <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded">Индексиран</span>
                      )}
                    </div>
                    <p className="text-xs text-gray-500 mt-0.5">{law.citation_count} цитирания</p>
                  </div>
                  {!law.already_fetched && (
                    <button
                      className="btn-secondary text-xs ml-3"
                      onClick={() => fillFromSuggest(law)}
                    >
                      Попълни форма
                    </button>
                  )}
                </div>
              ))
            )}
            <p className="text-xs text-gray-400 pt-1">{suggest.note}</p>
          </div>
        )}
      </div>

      {/* ------------------------------------------------------------------ */}
      {/* Snapshot list                                                        */}
      {/* ------------------------------------------------------------------ */}
      <div className="space-y-2">
        <h2 className="font-semibold text-base">
          Индексирани snapshot-и
          <span className="ml-2 text-sm font-normal text-gray-500">({snapshots.length})</span>
        </h2>
        {isLoading && <p className="text-sm text-gray-400">Зареждане...</p>}
        {!isLoading && snapshots.length === 0 && (
          <p className="text-sm text-gray-500">Няма индексирани актове. Добавете URL горе.</p>
        )}
        {snapshots.map((snap) => (
          <div key={snap.id} className="card border">
            {/* Snapshot header */}
            <div className="flex items-start gap-3 p-4">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-medium text-sm">{snap.act_name}</span>
                  <span className="text-xs text-gray-400 font-mono">{snap.chunk_count} члена</span>
                  {snap.verification_warnings.length > 0 && (
                    <span className="text-xs bg-yellow-100 text-yellow-800 px-2 py-0.5 rounded">
                      {snap.verification_warnings.length} предупреждения
                    </span>
                  )}
                </div>
                <p className="text-xs text-gray-500 mt-0.5 truncate">
                  {snap.lex_url} · {new Date(snap.fetched_at).toLocaleString("bg-BG")}
                </p>
                {/* Verification warnings */}
                {snap.verification_warnings.length > 0 && (
                  <div className="mt-2 space-y-1">
                    {snap.verification_warnings.map((w, i) => (
                      <p key={i} className="text-xs text-yellow-700 bg-yellow-50 border border-yellow-200 rounded px-2 py-1">
                        {w}
                      </p>
                    ))}
                  </div>
                )}
              </div>
              <div className="flex gap-2 shrink-0">
                <button
                  className="text-xs px-3 py-1.5 rounded border border-gray-200 hover:bg-gray-50"
                  onClick={() => toggleSnapshot(snap.snapshot_id)}
                >
                  {expandedSnapshot === snap.snapshot_id ? "Скрий членове" : "Виж членове"}
                </button>
                <button
                  className="text-xs px-3 py-1.5 rounded border border-red-200 text-red-600 hover:bg-red-50"
                  onClick={() => {
                    if (confirm(`Изтриване на snapshot "${snap.act_name}"?`)) {
                      deleteMutation.mutate(snap.snapshot_id);
                    }
                  }}
                  disabled={deleteMutation.isPending}
                >
                  Изтрий
                </button>
              </div>
            </div>

            {/* Chunks */}
            {expandedSnapshot === snap.snapshot_id && (
              <div className="border-t px-4 pb-4 max-h-96 overflow-y-auto">
                {!expandedChunks[snap.snapshot_id] ? (
                  <p className="text-sm text-gray-400 py-3">Зареждане на членовете...</p>
                ) : expandedChunks[snap.snapshot_id].length === 0 ? (
                  <p className="text-sm text-gray-500 py-3">Не са открити членове.</p>
                ) : (
                  <div className="space-y-3 pt-3">
                    {expandedChunks[snap.snapshot_id].map((chunk) => (
                      <div key={chunk.id} className="text-xs">
                        <span className="font-mono font-semibold text-blue-700">{chunk.article_ref}</span>
                        <p className="text-gray-600 mt-0.5 whitespace-pre-wrap line-clamp-4">{chunk.text}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
