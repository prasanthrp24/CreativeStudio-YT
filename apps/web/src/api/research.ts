import { apiRequest } from "./client";

export type JobState =
  "queued" | "running" | "awaiting_approval" | "succeeded" | "failed" | "cancelled";

export interface Job {
  id: string;
  type: string;
  state: JobState;
  progress: number;
  error: string | null;
}

export interface ResearchStatus {
  youtube: "ready" | "not_configured" | "disabled";
  youtube_message: string | null;
  quota_used_today: number;
  quota_limit: number;
  search_cost: number;
  text: "local" | "external" | "disabled";
  text_message: string | null;
}

export interface ResearchVideo {
  video_id: string;
  url: string;
  title: string;
  channel_title: string;
  published_at: string;
  duration_seconds: number | null;
  view_count: number | null;
  like_count: number | null;
  comment_count: number | null;
  views_per_day: number | null;
  engagement_rate: number | null;
  thumbnail_url: string | null;
}

export interface VideoIdea {
  title: string;
  hook: string;
  angle: string;
}

export interface ResearchInsights {
  summary: string;
  common_angles: string[];
  gaps: string[];
  ideas: VideoIdea[];
}

export interface ResearchResult {
  query: string;
  searched_at: string;
  videos: ResearchVideo[];
  quota_units: number;
  quota_used_today: number;
}

export interface ResearchReport {
  id: string;
  state: JobState;
  progress: number;
  error: string | null;
  request: { query?: string; max_results?: number; order?: string; summarize?: boolean };
  created_at: string;
  finished_at: string | null;
  result: ResearchResult | null;
  insights: ResearchInsights | null;
  insights_model: string | null;
  insights_error: string | null;
  insights_job: Job | null;
}

export type SearchOrder = "relevance" | "viewCount" | "date" | "rating";

export interface ResearchRequest {
  query: string;
  max_results: number;
  order: SearchOrder;
  published_within_days: number | null;
  region_code: string | null;
  summarize: boolean;
}

export const ACTIVE_STATES: readonly JobState[] = ["queued", "running"];

export function isActive(state: JobState | undefined): boolean {
  return state !== undefined && ACTIVE_STATES.includes(state);
}

export function getResearchStatus(signal?: AbortSignal): Promise<ResearchStatus> {
  return apiRequest<ResearchStatus>("/research/status", signal ? { signal } : {});
}

export async function listResearch(
  projectId: string,
  signal?: AbortSignal,
): Promise<ResearchReport[]> {
  const page = await apiRequest<{ items: ResearchReport[] }>(
    `/projects/${encodeURIComponent(projectId)}/research`,
    signal ? { signal } : {},
  );
  return page.items;
}

export function startResearch(projectId: string, request: ResearchRequest): Promise<Job> {
  return apiRequest<Job>(`/projects/${encodeURIComponent(projectId)}/research`, {
    method: "POST",
    body: request,
  });
}

export function regenerateInsights(researchId: string): Promise<Job> {
  return apiRequest<Job>(`/research/${encodeURIComponent(researchId)}/insights`, {
    method: "POST",
  });
}

export function cancelJob(jobId: string): Promise<Job> {
  return apiRequest<Job>(`/jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" });
}
