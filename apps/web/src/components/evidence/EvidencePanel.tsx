"use client";
import { useQuery } from "@tanstack/react-query";
import { getGeneration } from "@/lib/api";
import type { EvidenceParagraph, UsedSource, VerifierWarning } from "@/lib/types";

interface Props {
  projectId: string;
  sectionUid: string;
}

const SOURCE_TYPE_LABELS: Record<string, string> = {
  tender_doc: "Документация",
  schedule: "График",
  lex: "Законодателство",
  example_tp: "Примерно ТП",
};

const SOURCE_TYPE_COLORS: Record<string, string> = {
  tender_doc: "bg-blue-50 text-blue-700 border-blue-200",
  schedule: "bg-green-50 text-green-700 border-green-200",
  lex: "bg-purple-50 text-purple-700 border-purple-200",
  example_tp: "bg-gray-50 text-gray-600 border-gray-200",
};

export default function EvidencePanel({ projectId, sectionUid }: Props) {
  const { data: gen, isLoading } = useQuery({
    queryKey: ["generation", projectId, sectionUid],
    queryFn: () => getGeneration(projectId, sectionUid),
    retry: false,
  });

  if (isLoading) return <div className="p-4 text-sm text-gray-500">Зареждане...</div>;
  if (!gen) return <div className="p-4 text-sm text-gray-400">Генерирайте текст за да видите evidences.</div>;

  const evidenceMap: EvidenceParagraph[] = gen.evidence_map || [];
  const verifierWarnings: VerifierWarning[] = gen.flags?.warnings || [];

  return (
    <div className="p-4 space-y-4">
      <h3 className="font-semibold text-sm">Evidence панел</h3>
      <p className="text-xs text-gray-400">trace: {gen.trace_id?.slice(0, 8)}</p>

      {/* Verifier warnings */}
      {verifierWarnings.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Предупреждения от Verifier</p>
          {verifierWarnings.map((w, i) => (
            <div key={i} className={`text-xs rounded-lg p-2 border ${
              w.severity === "error" || w.severity === "critical"
                ? "bg-red-50 border-red-200 text-red-700"
                : "bg-yellow-50 border-yellow-200 text-yellow-700"
            }`}>
              <p className="font-medium">{w.code}</p>
              <p>{w.message}</p>
              {w.suggested_actions?.map((a, ai) => (
                <p key={ai} className="mt-1 opacity-80">→ {a}</p>
              ))}
            </div>
          ))}
        </div>
      )}

      {/* Evidence per paragraph */}
      <div className="space-y-3">
        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">Доказателства по абзац</p>
        {evidenceMap.length === 0 && (
          <p className="text-xs text-gray-400">Няма evidence данни.</p>
        )}
        {evidenceMap.map((ev, i) => (
          <div key={i} className={`rounded-lg border p-3 space-y-2 ${
            ev.evidence_status === "stale" ? "border-yellow-300 bg-yellow-50" :
            ev.evidence_status === "missing" ? "border-red-300 bg-red-50" :
            "border-gray-200"
          }`}>
            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-400 font-mono">абзац {i + 1}</span>
              <span className={`text-xs px-1.5 py-0.5 rounded ${
                ev.evidence_status === "fresh" ? "bg-green-100 text-green-700" :
                ev.evidence_status === "stale" ? "bg-yellow-100 text-yellow-700" :
                "bg-red-100 text-red-700"
              }`}>
                {ev.evidence_status === "fresh" ? "актуален" : ev.evidence_status === "stale" ? "остарял" : "липсва"}
              </span>
            </div>

            <div className="space-y-1">
              {(ev.used_sources || []).map((src, si) => (
                <SourceTag key={si} source={src} />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function SourceTag({ source }: { source: UsedSource }) {
  const label = SOURCE_TYPE_LABELS[source.type] || source.type;
  const color = SOURCE_TYPE_COLORS[source.type] || "bg-gray-50 text-gray-600 border-gray-200";

  return (
    <div className={`text-xs rounded border px-2 py-1 ${color}`}>
      <span className="font-medium">{label}</span>
      {source.type === "lex" && source.article_ref && (
        <span className="ml-1 opacity-80">{source.act_name}, {source.article_ref}</span>
      )}
      {source.type === "schedule" && source.mpp_task_uid && (
        <span className="ml-1 opacity-80">задача #{source.mpp_task_uid} · {source.field}</span>
      )}
      {source.type === "tender_doc" && source.page && (
        <span className="ml-1 opacity-80">стр. {source.page}</span>
      )}
      {source.type === "example_tp" && source.snippet_kind && (
        <span className="ml-1 opacity-80">({source.snippet_kind})</span>
      )}
    </div>
  );
}
