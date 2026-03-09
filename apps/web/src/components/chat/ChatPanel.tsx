"use client";
import { useState, useRef, useEffect } from "react";
import { sendChatMessage, getChatHistory } from "@/lib/api";
import type { ChatMessage, UIAction } from "@/lib/types";
import { lockOutline, lockSchedule, downloadDocx, preExportCheck } from "@/lib/api";

interface Props {
  projectId: string;
  onSectionSelect?: (uid: string) => void;
}

const WELCOME: ChatMessage = {
  role: "assistant",
  content: "Здравейте! Аз съм вашият AI оркестратор за Технически предложения. Качете документите от 4-те модула и ще ви водя стъпка по стъпка. Как мога да помогна?",
};

export default function ChatPanel({ projectId, onSectionSelect }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([WELCOME]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  // Load persistent history from DB on mount
  useEffect(() => {
    getChatHistory(projectId)
      .then((history: any[]) => {
        if (history.length > 0) {
          setMessages(history.map((m) => ({
            role: m.role as "user" | "assistant",
            content: m.content,
            trace_id: m.trace_id,
            ui_actions: m.ui_actions,
            warnings: m.warnings,
          })));
        }
        setHistoryLoaded(true);
      })
      .catch(() => setHistoryLoaded(true)); // graceful: keep welcome on error
  }, [projectId]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const send = async () => {
    if (!input.trim() || loading) return;
    const userMsg: ChatMessage = { role: "user", content: input };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
      const response = await sendChatMessage(projectId, input);
      const assistantMsg: ChatMessage = {
        role: "assistant",
        content: response.assistant_message || "",
        trace_id: response.trace_id,
        ui_actions: response.ui_actions,
        warnings: response.warnings,
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "Грешка при комуникация с оркестратора. Моля опитайте отново." },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const handleUIAction = async (action: UIAction) => {
    try {
      switch (action.type) {
        case "request_lock_outline":
          await lockOutline(projectId);
          setMessages((prev) => [...prev, { role: "assistant", content: "Структурата е заключена успешно." }]);
          break;
        case "request_lock_schedule":
          await lockSchedule(projectId);
          setMessages((prev) => [...prev, { role: "assistant", content: "Графикът е заключен успешно." }]);
          break;
        case "request_export_confirmation": {
          const check = await preExportCheck(projectId);
          if (!check.can_export) {
            setMessages((prev) => [...prev, {
              role: "assistant",
              content: `Открити са ${check.issue_count} проблема преди експорт. Разгледайте ги в панела Структура.`,
            }]);
          } else {
            downloadDocx(projectId);
          }
          break;
        }
      }
    } catch {
      setMessages((prev) => [...prev, { role: "assistant", content: "Грешка при изпълнение на действието. Моля опитайте отново." }]);
    }
  };

  if (!historyLoaded) {
    return (
      <div className="flex items-center justify-center h-full text-gray-400 text-sm">
        Зареждане на разговора...
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full">
      {/* Messages */}
      <div className="flex-1 overflow-auto p-4 space-y-4">
        {messages.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-2xl rounded-2xl px-4 py-3 ${
                msg.role === "user"
                  ? "bg-blue-600 text-white"
                  : "bg-white border border-gray-200 text-gray-800"
              }`}
            >
              <p className="whitespace-pre-wrap text-sm">{msg.content}</p>

              {/* Warnings */}
              {msg.warnings && msg.warnings.length > 0 && (
                <div className="mt-2 space-y-1">
                  {msg.warnings.map((w, wi) => (
                    <div key={wi} className={`text-xs rounded px-2 py-1 ${
                      w.severity === "error" || w.severity === "critical" ? "bg-red-100 text-red-700" : "bg-yellow-100 text-yellow-700"
                    }`}>
                      {w.message}
                    </div>
                  ))}
                </div>
              )}

              {/* UI Actions */}
              {msg.ui_actions && msg.ui_actions.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {msg.ui_actions.map((action, ai) => (
                    <UIActionButton key={ai} action={action} onAction={handleUIAction} />
                  ))}
                </div>
              )}

              {msg.trace_id && (
                <p className="text-xs text-gray-400 mt-1">trace: {msg.trace_id.slice(0, 8)}</p>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex justify-start">
            <div className="bg-white border rounded-2xl px-4 py-3">
              <span className="text-gray-400 text-sm animate-pulse">Оркестраторът обработва...</span>
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="border-t bg-white p-4">
        <div className="flex gap-2">
          <input
            className="flex-1 border rounded-xl px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="Напишете съобщение..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && send()}
          />
          <button className="btn-primary" onClick={send} disabled={loading || !input.trim()}>
            Изпрати
          </button>
        </div>
      </div>
    </div>
  );
}

function UIActionButton({ action, onAction }: { action: UIAction; onAction: (a: UIAction) => void }) {
  const labels: Record<string, string> = {
    request_lock_outline: "Да, заключи структурата",
    request_lock_schedule: "Да, заключи графика",
    show_preexport_report: "Провери за проблеми",
    request_export_confirmation: "Експортирай .docx",
  };

  const label = labels[action.type] || action.type;

  return (
    <button
      className="text-sm px-3 py-1 rounded-lg bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100"
      onClick={() => onAction(action)}
    >
      {label}
    </button>
  );
}
