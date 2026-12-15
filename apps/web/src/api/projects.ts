import { apiRequest } from "./client";

export interface Project {
  id: string;
  title: string;
  language: string;
  target_duration_seconds: number;
  status: string;
  created_at: string;
  updated_at: string;
}

export async function listProjects(signal?: AbortSignal): Promise<Project[]> {
  const page = await apiRequest<{ items: Project[] }>(
    "/projects?limit=200",
    signal ? { signal } : {},
  );
  return page.items;
}

export function createProject(title: string, language: string): Promise<Project> {
  return apiRequest<Project>("/projects", { method: "POST", body: { title, language } });
}
