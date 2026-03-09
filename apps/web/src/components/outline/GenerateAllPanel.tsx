"use client";
import { useState, useRef } from "react";
import { generateAllSections } from "@/lib/api";

interface Props {
  projectId: string;
  onComplete: () => void; // refresh outline/generations after done
}

type SectionStatus = "pending" | "generating" | "done" | "skipped" | "error";

interface SectionProgress {
  section_uid: string;
  title: string;
  status: SectionStatus;
  warnings_count?: number;
  error?: string;
}

interface StreamSummary {
  total: number;
  generated: number;
  skipped: number;
  errors: number;
}

export default function GenerateAllPanel({ projectId, onComplete }: Props) {
  const [isOpen, setIsOpen] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [force, setForce] = useState(false);
  const [variant, setVariant] = useState<"A" | "B">("A");
  const [sections, setSections] = useState<SectionProgress[]>([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState<StreamSummary | null>(null);
  const [fatalError, setFatalError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const start = async () => {
    setIsRunning(true);
    setSections([]);
    setSummary(null);
    setFatalError(null);

    abortRef.current = new AbortController();

    try {
      const response = await generateAllSections(projectId, variant, force, abortRef.current.signal);
      if (!response.ok) {
        const err = await response.json().catch(() => ({}));
        setFatalError(err?.detail || `HTTP ${response.status}`);
        setIsRunning(false);
        return;
      }

      const reader = response.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed) continue;
          try {
            const event = JSON.parse(trimmed);
            handleEvent(event);
          } catch {
            // skip malformed line
          }
        }
      }
    } catch (err: any) {
      if (err?.name !== "AbortError") {
        setFatalError(err?.message || "Грешка при свързване.");
      }
    } finally {
      setIsRunning(false);
      onComplete();
    }
  };

  const handleEvent = (event: any) => {
    if (event.type === "start") {
      setTotal(event.total);
    } else if (event.type === "progress") {
      setSections((prev) => {
        const idx = prev.findIndex((s) => s.section_uid === event.section_uid);
        const updated: SectionProgress = {
          section_uid: event.section_uid,
          title: event.title,
          status: event.status,
          warnings_count: event.warnings_count,
          error: event.error,
        };
        if (idx >= 0) {
          const next = [...prev];
          next[idx] = updated;
          return next;
        }
        return [...prev, updated];
      });
    } else if (event.type === "summary") {
      setSummary({
        total: event.total,
        generated: event.generated,
        skipped: event.skipped,
        errors: event.errors,
      });
    }
  };

  const cancel = () => {
    abortRef.current?.abort();
    setIsRunning(false);
  };

  const doneCount = sections.filter((s) => s.status === "done").length;
  const progress = total > 0 ? Math.round((doneCount / total) * 100) : 0;

  if (!isOpen) {
    return (
      <button
        className="btn-secondary text-sm"
        onClick={() => setIsOpen(true)}
      >
        Генерирай всички секции
      </button>
    );
  }

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-2xl w-full max-w-2xl flex flex-col max-h-[85vh]">
        {/* Header */}
        <div className="px-6 py-4 border-b flex items-center justify-between">
          <div>
            <h2 className="font-semibold text-lg">Генериране на всички секции</h2>
            {total > 0 && (
              <p className="text-sm text-gray-500">{doneCount} / {total} завършени</p>
            )}
          </div>
          {!isRunning && (
            <button onClick={() => setIsOpen(false)} className="text-gray-400 hover:text-gray-600 text-xl">×</button>
          )}
        </div>

        {/* Options (only before run) */}
        {!isRunning && !summary && sections.length === 0 && (
          <div className="px-6 py-4 space-y-3">
            <div className="flex items-center gap-6">
              <label className="flex items-center gap-2 text-sm">
                <input type="radio" value="A" checked={variant === "A"} onChange={() => setVariant("A")} />
                Вариант A (по шаблон)
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="radio" value="B" checked={variant === "B"} onChange={() => setVariant("B")} />
                Вариант B (от нулата)
              </label>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={force} onChange={(e) => setForce(e.target.checked)} />
              Регенерирай вече генерирани секции (force)
            </label>
          </div>
        )}

        {/* Progress bar */}
        {isRunning && (
          <div className="px-6 pt-3">
            <div className="w-full bg-gray-100 rounded-full h-2">
              <div
                className="bg-blue-600 h-2 rounded-full transition-all duration-500"
                style={{ width: `${progress}%` }}
              />
            </div>
            <p className="text-xs text-gray-500 mt-1 text-right">{progress}%</p>
          </div>
        )}

        {/* Fatal error */}
        {fatalError && (
          <div className="mx-6 mt-4 p-3 bg-red-50 border border-red-200 rounded text-sm text-red-700">
            {fatalError}
          </div>
        )}

        {/* Section list */}
        {sections.length > 0 && (
          <div className="flex-1 overflow-y-auto px-6 py-3 space-y-1">
            {sections.map((s) => (
              <div key={s.section_uid} className="flex items-center gap-3 py-1.5">
                <StatusIcon status={s.status} />
                <span className="flex-1 text-sm truncate">{s.title}</span>
                {s.warnings_count != null && s.warnings_count > 0 && (
                  <span className="text-xs bg-yellow-100 text-yellow-700 px-2 py-0.5 rounded shrink-0">
                    {s.warnings_count} предупреждения
                  </span>
                )}
                {s.error && (
                  <span className="text-xs text-red-600 truncate max-w-xs" title={s.error}>{s.error}</span>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Summary */}
        {summary && (
          <div className="px-6 py-3 bg-gray-50 border-t text-sm grid grid-cols-4 gap-2 text-center">
            <div><p className="font-semibold text-gray-900">{summary.total}</p><p className="text-gray-500 text-xs">Общо</p></div>
            <div><p className="font-semibold text-green-700">{summary.generated}</p><p className="text-gray-500 text-xs">Генерирани</p></div>
            <div><p className="font-semibold text-gray-500">{summary.skipped}</p><p className="text-gray-500 text-xs">Пропуснати</p></div>
            <div><p className="font-semibold text-red-600">{summary.errors}</p><p className="text-gray-500 text-xs">Грешки</p></div>
          </div>
        )}

        {/* Actions */}
        <div className="px-6 py-4 border-t flex justify-end gap-3">
          {!isRunning && !summary && (
            <>
              <button className="btn-secondary" onClick={() => setIsOpen(false)}>Отказ</button>
              <button className="btn-primary" onClick={start}>Стартирай</button>
            </>
          )}
          {isRunning && (
            <button className="btn-danger" onClick={cancel}>Спри</button>
          )}
          {summary && (
            <button className="btn-primary" onClick={() => { setIsOpen(false); setSections([]); setSummary(null); }}>Затвори</button>
          )}
        </div>
      </div>
    </div>
  );
}

function StatusIcon({ status }: { status: SectionStatus }) {
  switch (status) {
    case "generating":
      return <span className="w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full animate-spin shrink-0" />;
    case "done":
      return <span className="text-green-600 shrink-0">✓</span>;
    case "skipped":
      return <span className="text-gray-400 shrink-0">–</span>;
    case "error":
      return <span className="text-red-500 shrink-0">✗</span>;
    default:
      return <span className="text-gray-300 shrink-0">○</span>;
  }
}
