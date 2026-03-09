"use client";
import { useRef } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listFiles, uploadFile } from "@/lib/api";
import type { ProjectFile } from "@/lib/types";

interface Props { projectId: string; }

// "legislation" is intentionally excluded: laws must come from Lex.bg URLs
// via the Законодателство tab, not file uploads.
const MODULE_INFO = {
  examples: { label: "Примерни ТП", desc: "До 30 файла (.pdf/.docx) — Проектиране, Инженеринг, Строителство", color: "bg-purple-50 border-purple-200" },
  tender_docs: { label: "Документация за поръчката", desc: "До 20 файла (.pdf/.docx) — спецификации, изисквания, методика", color: "bg-blue-50 border-blue-200" },
  schedule: { label: "Линеен график и ресурси", desc: ".mpp (препоръчано) или PDF/Excel export", color: "bg-green-50 border-green-200" },
} as const;

const STATUS_COLOR: Record<string, string> = {
  pending: "text-gray-500",
  processing: "text-blue-600",
  done: "text-green-600",
  error: "text-red-600",
};

export default function FileUploadPanel({ projectId }: Props) {
  const qc = useQueryClient();

  const { data: files = [] } = useQuery<ProjectFile[]>({
    queryKey: ["files", projectId],
    queryFn: () => listFiles(projectId),
    refetchInterval: 5000, // poll for status updates
  });

  const uploadMutation = useMutation({
    mutationFn: ({ module, file }: { module: string; file: File }) =>
      uploadFile(projectId, module, file),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["files", projectId] }),
  });

  const filesByModule = (module: string) => files.filter((f) => f.module === module);

  return (
    <div className="p-4 space-y-4">
      <h2 className="font-semibold text-lg">Входни данни</h2>
      <p className="text-sm text-gray-500">Качете файловете по модули. Обработката стартира автоматично след качване.</p>

      {(Object.keys(MODULE_INFO) as Array<keyof typeof MODULE_INFO>).map((module) => (
        <ModuleCard
          key={module}
          module={module}
          info={MODULE_INFO[module]}
          files={filesByModule(module)}
          onUpload={(file) => uploadMutation.mutate({ module, file })}
          uploading={uploadMutation.isPending}
        />
      ))}
    </div>
  );
}

interface ModuleCardProps {
  module: string;
  info: { label: string; desc: string; color: string };
  files: ProjectFile[];
  onUpload: (file: File) => void;
  uploading: boolean;
}

function ModuleCard({ module, info, files, onUpload, uploading }: ModuleCardProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file) onUpload(file);
  };

  return (
    <div className={`card border-2 ${info.color} p-4`}>
      <div className="flex items-start justify-between mb-2">
        <div>
          <p className="font-semibold">{info.label}</p>
          <p className="text-xs text-gray-500">{info.desc}</p>
        </div>
        <button
          className="btn-secondary text-sm"
          onClick={() => inputRef.current?.click()}
          disabled={uploading}
        >
          + Качи файл
        </button>
      </div>

      <input
        ref={inputRef}
        type="file"
        className="hidden"
        accept=".pdf,.docx,.mpp,.xlsx,.xls"
        onChange={(e) => e.target.files?.[0] && onUpload(e.target.files[0])}
      />

      {/* Drop zone */}
      <div
        className="border-2 border-dashed border-gray-300 rounded-lg p-4 text-center text-sm text-gray-400 cursor-pointer hover:border-gray-400"
        onDrop={handleDrop}
        onDragOver={(e) => e.preventDefault()}
        onClick={() => inputRef.current?.click()}
      >
        Плъзнете файл тук
      </div>

      {/* File list */}
      {files.length > 0 && (
        <div className="mt-3 space-y-1">
          {files.map((f) => (
            <div key={f.id} className="bg-white rounded-lg px-3 py-2 border">
              <div className="flex items-center justify-between text-sm">
                <span className="truncate max-w-xs">{f.filename}</span>
                <span className={`text-xs font-medium flex items-center gap-1 ${STATUS_COLOR[f.ingest_status] || "text-gray-500"}`}>
                  {f.ingest_status === "pending" && "Изчакване..."}
                  {f.ingest_status === "processing" && (
                    <>
                      <span className="inline-block w-3 h-3 border-2 border-blue-500 border-t-transparent rounded-full animate-spin" />
                      Обработка...
                    </>
                  )}
                  {f.ingest_status === "done" && "✓ Готово"}
                  {f.ingest_status === "error" && "✗ Грешка"}
                </span>
              </div>
              {f.ingest_status === "error" && f.ingest_error && (
                <p className="text-xs text-red-500 mt-1 break-words">{f.ingest_error}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
