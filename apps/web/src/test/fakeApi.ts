import { vi } from "vitest";

type Handler = (init?: RequestInit) => unknown;
export type Routes = Record<string, Handler | unknown>;

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status });
}

/**
 * Mock fetch by "METHOD /path" (query string ignored). Values are bodies, or
 * functions returning a body or a Response. Unknown routes return 404.
 */
export function mockApi(routes: Routes) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://localhost");
    const path = url.pathname.replace(/^\/api/, "");
    const key = `${init?.method ?? "GET"} ${path}`;
    if (!(key in routes)) return json({ detail: `no mock for ${key}` }, 404);
    const route = routes[key];
    const value = typeof route === "function" ? (route as Handler)(init) : route;
    return value instanceof Response ? value : json(value);
  });
}

export const healthy = {
  status: "ok",
  service: "api",
  version: "0.1.0",
  environment: "development",
  workspace_writable: true,
};

export const readyStatus = {
  youtube: "ready",
  youtube_message: null,
  quota_used_today: 101,
  quota_limit: 10000,
  search_cost: 101,
  text: "local",
  text_message: null,
};

export const project = {
  id: "p1",
  title: "Compost",
  language: "en",
  target_duration_seconds: 180,
  status: "draft",
  created_at: "2026-12-15T10:00:00Z",
  updated_at: "2026-12-15T10:00:00Z",
};

const video = (id: string, title: string, views: number, perDay: number, published: string) => ({
  video_id: id,
  url: `https://www.youtube.com/watch?v=${id}`,
  title,
  channel_title: "Garden Channel",
  published_at: published,
  duration_seconds: 425,
  view_count: views,
  like_count: views / 20,
  comment_count: views / 100,
  views_per_day: perDay,
  engagement_rate: 0.06,
  thumbnail_url: null,
});

export const finishedReport = {
  id: "r1",
  state: "succeeded",
  progress: 1,
  error: null,
  request: { query: "compost" },
  created_at: "2026-12-15T10:00:00Z",
  finished_at: "2026-12-15T10:02:00Z",
  result: {
    query: "compost",
    searched_at: "2026-12-15T10:00:00Z",
    quota_units: 101,
    quota_used_today: 101,
    videos: [
      video("aaaaaaaaaaa", "Old classic", 2_000_000, 1_000, "2021-01-01T00:00:00Z"),
      video("bbbbbbbbbbb", "Rising star", 50_000, 5_000, "2026-12-05T00:00:00Z"),
    ],
  },
  insights: {
    summary: "Practical beginner guides with quick wins perform best.",
    common_angles: ["step by step", "mistakes"],
    gaps: ["apartment composting"],
    ideas: [
      { title: "Compost on a balcony", hook: "No garden? No problem.", angle: "small spaces" },
    ],
  },
  insights_model: "qwen2.5-1.5b",
  insights_error: null,
  insights_job: null,
};
