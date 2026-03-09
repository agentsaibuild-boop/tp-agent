"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { createProject, listProjects } from "@/lib/api";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import type { Project } from "@/lib/types";
import { useAuth } from "@/lib/auth";

export default function HomePage() {
  return <HomeContent />;
}

function HomeContent() {
  const router = useRouter();
  const qc = useQueryClient();
  const { user, loading, logout } = useAuth();
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ name: "", location: "", description: "", contracting_authority: "", tender_date: "" });

  const { data: projects = [], isLoading } = useQuery<Project[]>({
    queryKey: ["projects"],
    queryFn: listProjects,
    enabled: !!user,  // wait for auth before fetching
  });

  const createMutation = useMutation({
    mutationFn: () => createProject(form),
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      router.push(`/projects/${data.id}`);
    },
  });

  // AuthProvider handles redirect to /login; show nothing while loading
  if (loading) return null;

  return (
    <div className="min-h-screen">
      {/* App header */}
      <header className="bg-white border-b px-6 py-3 flex items-center justify-between">
        <div>
          <span className="font-bold text-gray-900 text-lg">TP Agent</span>
          <span className="ml-2 text-xs text-gray-400">v1.3</span>
        </div>
        <div className="flex items-center gap-4">
          {user && (
            <span className="text-sm text-gray-600">{user.display_name}</span>
          )}
          <button
            className="text-sm text-gray-500 hover:text-gray-800 border border-gray-200 rounded-lg px-3 py-1.5"
            onClick={logout}
          >
            Изход
          </button>
        </div>
      </header>

      <div className="max-w-4xl mx-auto p-8">
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Проекти</h1>
          <p className="text-gray-500 mt-1">AI асистент за Технически предложения</p>
        </div>
        <button className="btn-primary" onClick={() => setShowForm(true)}>
          + Нов проект
        </button>
      </div>

      {showForm && (
        <div className="card p-6 mb-6">
          <h2 className="text-lg font-semibold mb-4">Нов проект</h2>
          <div className="grid grid-cols-2 gap-4">
            <div className="col-span-2">
              <label className="block text-sm font-medium mb-1">Наименование на обекта *</label>
              <input className="w-full border rounded-lg px-3 py-2" value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Местоположение</label>
              <input className="w-full border rounded-lg px-3 py-2" value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })} />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Дата на поръчката</label>
              <input type="date" className="w-full border rounded-lg px-3 py-2" value={form.tender_date}
                onChange={(e) => setForm({ ...form, tender_date: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label className="block text-sm font-medium mb-1">Възложител</label>
              <input className="w-full border rounded-lg px-3 py-2" value={form.contracting_authority}
                onChange={(e) => setForm({ ...form, contracting_authority: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label className="block text-sm font-medium mb-1">Описание</label>
              <textarea className="w-full border rounded-lg px-3 py-2 h-24" value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
          </div>
          <div className="flex gap-3 mt-4">
            <button className="btn-primary" onClick={() => createMutation.mutate()} disabled={!form.name || createMutation.isPending}>
              {createMutation.isPending ? "Създаване..." : "Създай проект"}
            </button>
            <button className="btn-secondary" onClick={() => setShowForm(false)}>Отказ</button>
          </div>
        </div>
      )}

      {isLoading ? (
        <p className="text-gray-500">Зареждане...</p>
      ) : projects.length === 0 ? (
        <div className="card p-12 text-center text-gray-400">
          <p className="text-xl mb-2">Няма проекти</p>
          <p>Създайте нов проект за да започнете</p>
        </div>
      ) : (
        <div className="space-y-3">
          {projects.map((p) => (
            <div key={p.id} className="card p-4 flex items-center justify-between hover:bg-gray-50 cursor-pointer"
              onClick={() => router.push(`/projects/${p.id}`)}>
              <div>
                <p className="font-semibold">{p.name}</p>
                <p className="text-sm text-gray-500">{p.location} {p.tender_date && `· ${p.tender_date}`}</p>
              </div>
              <span className="text-blue-600 text-sm">Отвори →</span>
            </div>
          ))}
        </div>
      )}
      </div>
    </div>
  );
}
