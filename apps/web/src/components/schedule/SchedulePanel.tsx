"use client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getSchedule, lockSchedule } from "@/lib/api";
import type { ScheduleTask } from "@/lib/types";

interface Props {
  projectId: string;
}

export default function SchedulePanel({ projectId }: Props) {
  const qc = useQueryClient();

  const { data: scheduleData, isLoading, error } = useQuery({
    queryKey: ["schedule", projectId],
    queryFn: () => getSchedule(projectId),
    retry: false,
  });

  const lockMutation = useMutation({
    mutationFn: () => lockSchedule(projectId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["schedule", projectId] }),
  });

  if (isLoading) return <div className="p-6 text-gray-500">Зареждане на графика...</div>;

  if (error || !scheduleData) {
    return (
      <div className="p-6">
        <div className="card p-6">
          <p className="font-medium text-red-700 mb-2">Няма наличен нормализиран график</p>
          <p className="text-sm text-gray-600 mb-4">За да продължите трябва да качите и обработите график:</p>
          <ol className="text-sm text-gray-600 list-decimal list-inside space-y-1">
            <li>Качете .mpp файл в таб "Файлове" → Модул: Линеен график</li>
            <li>Или качете PDF/Excel export като fallback</li>
            <li>Изчакайте обработката да завърши (статус: done)</li>
            <li>Презаредете тази страница</li>
          </ol>
        </div>
      </div>
    );
  }

  const { schedule, status_locked } = scheduleData;
  const tasks: ScheduleTask[] = schedule?.tasks || [];
  const resources = schedule?.resources || [];

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-semibold text-lg">Линеен график</h2>
          <p className="text-sm text-gray-500">
            {tasks.length} задачи · {resources.length} ресурси ·{" "}
            <span className={status_locked ? "text-green-600 font-medium" : "text-yellow-600"}>
              {status_locked ? "Заключен" : "Незаключен"}
            </span>
          </p>
          {schedule?.source && (
            <p className="text-xs text-gray-400">
              Тип: {schedule.source.source_type} · Извлечен: {schedule.source.extracted_at?.slice(0, 10)}
            </p>
          )}
        </div>
        {!status_locked && (
          <button className="btn-success" onClick={() => lockMutation.mutate()} disabled={lockMutation.isPending}>
            Заключи графика
          </button>
        )}
      </div>

      {/* Tasks table */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 border-b">
              <tr>
                <th className="text-left px-4 py-2 text-gray-500 font-medium w-16">WBS</th>
                <th className="text-left px-4 py-2 text-gray-500 font-medium">Задача</th>
                <th className="text-left px-4 py-2 text-gray-500 font-medium w-28">Начало</th>
                <th className="text-left px-4 py-2 text-gray-500 font-medium w-28">Край</th>
                <th className="text-left px-4 py-2 text-gray-500 font-medium w-20">Дни</th>
                <th className="text-left px-4 py-2 text-gray-500 font-medium">Ресурси</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {tasks.map((task, i) => (
                <tr key={i} className="hover:bg-gray-50">
                  <td className="px-4 py-2 text-gray-400 font-mono text-xs">{task.wbs}</td>
                  <td className="px-4 py-2 font-medium">{task.name}</td>
                  <td className="px-4 py-2 text-gray-600">{task.start || "—"}</td>
                  <td className="px-4 py-2 text-gray-600">{task.finish || "—"}</td>
                  <td className="px-4 py-2 text-center">{task.duration_days ?? "—"}</td>
                  <td className="px-4 py-2 text-gray-600 text-xs">
                    {task.resources?.join(", ") || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Resources */}
      {resources.length > 0 && (
        <div className="card p-4">
          <h3 className="font-medium mb-3">Ресурси</h3>
          <div className="grid grid-cols-3 gap-2">
            {resources.map((r: any, i: number) => (
              <div key={i} className="text-sm bg-gray-50 rounded-lg px-3 py-2">
                <span className="font-medium">{r.name}</span>
                <span className="text-gray-500 ml-2">({r.type})</span>
                {r.qty && <span className="text-gray-400 ml-1">×{r.qty}</span>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
