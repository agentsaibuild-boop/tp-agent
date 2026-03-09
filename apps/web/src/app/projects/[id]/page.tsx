"use client";
import { useState } from "react";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { getProject } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import ChatPanel from "@/components/chat/ChatPanel";
import OutlinePanel from "@/components/outline/OutlinePanel";
import SchedulePanel from "@/components/schedule/SchedulePanel";
import EvidencePanel from "@/components/evidence/EvidencePanel";
import FileUploadPanel from "@/components/ui/FileUploadPanel";
import LegislationPanel from "@/components/legislation/LegislationPanel";

type Tab = "chat" | "outline" | "schedule" | "files" | "legislation";

export default function ProjectPage() {
  return <ProjectPageContent />;
}

function ProjectPageContent() {
  const { id } = useParams<{ id: string }>();
  const { user, loading, logout } = useAuth();
  const [activeTab, setActiveTab] = useState<Tab>("chat");
  const [selectedSectionUid, setSelectedSectionUid] = useState<string | null>(null);

  const { data: project } = useQuery({
    queryKey: ["project", id],
    queryFn: () => getProject(id),
    enabled: !!user,  // wait for auth before fetching
  });

  // AuthProvider handles redirect; show nothing while loading
  if (loading) return null;

  const tabs: { key: Tab; label: string }[] = [
    { key: "chat", label: "Оркестратор" },
    { key: "outline", label: "Структура" },
    { key: "schedule", label: "График" },
    { key: "legislation", label: "Законодателство" },
    { key: "files", label: "Файлове" },
  ];

  return (
    <div className="flex flex-col h-screen">
      {/* Header */}
      <div className="bg-white border-b px-6 py-3 flex items-center gap-4">
        <a href="/" className="text-gray-400 hover:text-gray-600 text-sm shrink-0">← Проекти</a>
        <div className="flex-1 min-w-0">
          <h1 className="font-semibold text-gray-900 truncate">{project?.name || "..."}</h1>
          {project?.location && <p className="text-xs text-gray-500 truncate">{project.location}</p>}
        </div>
        <div className="flex items-center gap-3 shrink-0">
          {user && <span className="text-sm text-gray-500 hidden sm:block">{user.display_name}</span>}
          <button
            className="text-sm text-gray-500 hover:text-gray-800 border border-gray-200 rounded-lg px-3 py-1.5"
            onClick={logout}
          >
            Изход
          </button>
        </div>
      </div>

      {/* Tab navigation */}
      <div className="bg-white border-b px-6">
        <div className="flex gap-0">
          {tabs.map((tab) => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                activeTab === tab.key
                  ? "border-blue-600 text-blue-600"
                  : "border-transparent text-gray-500 hover:text-gray-700"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Content */}
      <div className="flex flex-1 overflow-hidden">
        <div className="flex-1 overflow-auto">
          {activeTab === "chat" && (
            <ChatPanel
              projectId={id}
              onSectionSelect={(uid) => { setSelectedSectionUid(uid); setActiveTab("outline"); }}
            />
          )}
          {activeTab === "outline" && (
            <OutlinePanel
              projectId={id}
              selectedSectionUid={selectedSectionUid}
              onSectionSelect={setSelectedSectionUid}
            />
          )}
          {activeTab === "schedule" && <SchedulePanel projectId={id} />}
          {activeTab === "legislation" && <LegislationPanel projectId={id} />}
          {activeTab === "files" && <FileUploadPanel projectId={id} />}
        </div>

        {/* Evidence sidebar - visible when section is selected */}
        {selectedSectionUid && activeTab === "outline" && (
          <div className="w-80 border-l bg-white overflow-auto">
            <EvidencePanel projectId={id} sectionUid={selectedSectionUid} />
          </div>
        )}
      </div>
    </div>
  );
}
