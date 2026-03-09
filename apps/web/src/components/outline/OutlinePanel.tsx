"use client";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getOutline, generateOutline, lockOutline, generateSection, downloadDocx, preExportCheck } from "@/lib/api";
import type { OutlineSection, TPOutline, Generation } from "@/lib/types";
import { getGeneration } from "@/lib/api";
import GenerateAllPanel from "./GenerateAllPanel";

interface Props {
  projectId: string;
  selectedSectionUid: string | null;
  onSectionSelect: (uid: string) => void;
}

export default function OutlinePanel({ projectId, selectedSectionUid, onSectionSelect }: Props) {
  const qc = useQueryClient();
  const [generatingUid, setGeneratingUid] = useState<string | null>(null);
  const [generations, setGenerations] = useState<Record<string, Generation>>({});
  const [precheck, setPrecheck] = useState<any>(null);

  const { data: outline, isLoading, error } = useQuery<TPOutline>({
    queryKey: ["outline", projectId],
    queryFn: () => getOutline(projectId),
    retry: false,
  });

  const generateMutation = useMutation({
    mutationFn: () => generateOutline(projectId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outline", projectId] }),
  });

  const lockMutation = useMutation({
    mutationFn: () => lockOutline(projectId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outline", projectId] }),
  });

  const handleGenerateSection = async (sectionUid: string) => {
    setGeneratingUid(sectionUid);
    try {
      const gen = await generateSection(projectId, sectionUid, "A");
      setGenerations((prev) => ({ ...prev, [sectionUid]: gen }));
    } catch (e: any) {
      alert(e?.response?.data?.detail || "Грешка при генериране на секцията.");
    } finally {
      setGeneratingUid(null);
    }
  };

  const handleExport = async () => {
    try {
      const check = await preExportCheck(projectId);
      setPrecheck(check);
      if (check.can_export) {
        downloadDocx(projectId);
      }
    } catch (e: any) {
      alert(e?.response?.data?.detail || "Грешка при проверка за експорт.");
    }
  };

  if (isLoading) return <div className="p-6 text-gray-500">Зареждане на структурата...</div>;

  if (error || !outline) {
    return (
      <div className="p-6">
        <div className="card p-6 text-center">
          <p className="text-gray-500 mb-4">Няма генерирана структура. Качете документацията и генерирайте.</p>
          <button
            className="btn-primary"
            onClick={() => generateMutation.mutate()}
            disabled={generateMutation.isPending}
          >
            {generateMutation.isPending ? "Генериране..." : "Генерирай структура"}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="p-4 space-y-4">
      {/* Header controls */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-semibold text-lg">{outline.outline.title}</h2>
          <p className="text-sm text-gray-500">
            Версия {outline.version} ·{" "}
            <span className={outline.status_locked ? "text-green-600 font-medium" : "text-yellow-600"}>
              {outline.status_locked ? "Заключена" : "Незаключена"}
            </span>
          </p>
        </div>
        <div className="flex gap-2">
          {!outline.status_locked && (
            <button className="btn-success" onClick={() => lockMutation.mutate()} disabled={lockMutation.isPending}>
              Заключи структурата
            </button>
          )}
          {outline.status_locked && (
            <>
              <GenerateAllPanel
                projectId={projectId}
                onComplete={() => qc.invalidateQueries({ queryKey: ["outline", projectId] })}
              />
              <button className="btn-primary" onClick={handleExport}>
                Експортирай .docx
              </button>
            </>
          )}
        </div>
      </div>

      {/* Pre-export check results */}
      {precheck && !precheck.can_export && (
        <div className="card p-4 border-red-200 bg-red-50">
          <p className="font-medium text-red-800 mb-2">Открити са {precheck.issue_count} проблема преди експорт:</p>
          {precheck.issues.map((issue: any, i: number) => (
            <div key={i} className={`text-sm mb-1 ${issue.blocking ? "text-red-700" : "text-yellow-700"}`}>
              {issue.blocking ? "БЛОКИРАЩО" : "ПРЕДУПРЕЖДЕНИЕ"}: {issue.message}
            </div>
          ))}
          <button className="btn-danger mt-2 text-sm" onClick={() => downloadDocx(projectId, true)}>
            Все пак експортирай
          </button>
        </div>
      )}

      {/* Sections tree */}
      <div className="space-y-1">
        {outline.outline.sections.map((section) => (
          <SectionItem
            key={section.section_uid}
            section={section}
            depth={0}
            selectedUid={selectedSectionUid}
            generatingUid={generatingUid}
            generations={generations}
            onSelect={onSectionSelect}
            onGenerate={handleGenerateSection}
            outlineLocked={outline.status_locked}
          />
        ))}
      </div>
    </div>
  );
}

interface SectionItemProps {
  section: OutlineSection;
  depth: number;
  selectedUid: string | null;
  generatingUid: string | null;
  generations: Record<string, Generation>;
  onSelect: (uid: string) => void;
  onGenerate: (uid: string) => void;
  outlineLocked: boolean;
}

function SectionItem({ section, depth, selectedUid, generatingUid, generations, onSelect, onGenerate, outlineLocked }: SectionItemProps) {
  const [expanded, setExpanded] = useState(true);
  const isSelected = selectedUid === section.section_uid;
  const isGenerating = generatingUid === section.section_uid;
  const generation = generations[section.section_uid];

  const hasMissingInfo = generation?.text?.includes("[ЛИПСВА ИНФОРМАЦИЯ]");
  const hasVerifierWarnings = (generation?.verifier?.warnings?.length ?? 0) > 0;

  return (
    <div>
      <div
        className={`flex items-center gap-2 px-3 py-2 rounded-lg cursor-pointer group ${
          isSelected ? "bg-blue-50 border border-blue-200" : "hover:bg-gray-50"
        }`}
        style={{ paddingLeft: `${12 + depth * 20}px` }}
      >
        {/* Expand toggle */}
        {section.children.length > 0 && (
          <button onClick={() => setExpanded(!expanded)} className="text-gray-400 w-4">
            {expanded ? "▼" : "▶"}
          </button>
        )}
        {section.children.length === 0 && <span className="w-4" />}

        {/* Section number + title */}
        <span className="text-gray-400 text-sm font-mono w-12 shrink-0">{section.numbering}</span>
        <span className="flex-1 text-sm font-medium" onClick={() => onSelect(section.section_uid)}>
          {section.title}
        </span>

        {/* Status indicators */}
        {hasMissingInfo && <span className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded">ЛИПСВА</span>}
        {hasVerifierWarnings && !hasMissingInfo && (
          <span className="text-xs bg-yellow-100 text-yellow-700 px-2 py-0.5 rounded">ВНИМАНИЕ</span>
        )}
        {generation && !hasMissingInfo && !hasVerifierWarnings && (
          <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded">OK</span>
        )}

        {/* Generate button */}
        {outlineLocked && (
          <button
            className="opacity-0 group-hover:opacity-100 text-xs px-2 py-1 bg-blue-600 text-white rounded transition-opacity"
            onClick={(e) => { e.stopPropagation(); onGenerate(section.section_uid); }}
            disabled={isGenerating}
          >
            {isGenerating ? "..." : "Генерирай"}
          </button>
        )}
      </div>

      {/* Generated text preview */}
      {isSelected && generation && (
        <div className={`mx-3 mb-2 p-3 text-sm rounded-lg border ${
          hasMissingInfo ? "border-red-200 bg-red-50" : "border-gray-200 bg-gray-50"
        }`}>
          <p className="whitespace-pre-wrap text-gray-700 line-clamp-6">{generation.text}</p>
          {generation.verifier?.warnings?.map((w, i) => (
            <div key={i} className="mt-2 text-xs bg-yellow-100 text-yellow-800 rounded px-2 py-1">
              {w.message}
            </div>
          ))}
        </div>
      )}

      {/* Children */}
      {expanded && section.children.map((child) => (
        <SectionItem
          key={child.section_uid}
          section={child}
          depth={depth + 1}
          selectedUid={selectedUid}
          generatingUid={generatingUid}
          generations={generations}
          onSelect={onSelect}
          onGenerate={onGenerate}
          outlineLocked={outlineLocked}
        />
      ))}
    </div>
  );
}
