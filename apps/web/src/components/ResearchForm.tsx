import { useState, type FormEvent } from "react";
import type { ResearchRequest, ResearchStatus, SearchOrder } from "../api/research";

interface ResearchFormProps {
  status: ResearchStatus | null;
  statusError: string | null;
  busy: boolean;
  onSubmit: (request: ResearchRequest) => Promise<void>;
}

const ORDERS: { value: SearchOrder; label: string }[] = [
  { value: "relevance", label: "Most relevant" },
  { value: "viewCount", label: "Most viewed" },
  { value: "date", label: "Newest" },
];

const PERIODS: { value: string; label: string }[] = [
  { value: "", label: "Any time" },
  { value: "30", label: "Last 30 days" },
  { value: "90", label: "Last 3 months" },
  { value: "365", label: "Last year" },
];

function setupHint(status: ResearchStatus): string | null {
  if (status.youtube === "ready") return null;
  return `${status.youtube_message ?? "YouTube research is not available."} Then restart make dev.`;
}

/** Topic search form, with the YouTube quota left today. */
export function ResearchForm({ status, statusError, busy, onSubmit }: ResearchFormProps) {
  const [query, setQuery] = useState("");
  const [order, setOrder] = useState<SearchOrder>("relevance");
  const [period, setPeriod] = useState("");
  const [maxResults, setMaxResults] = useState(25);
  const [region, setRegion] = useState("");
  const [summarize, setSummarize] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const hint = status ? setupHint(status) : null;
  const left = status ? status.quota_limit - status.quota_used_today : 0;
  const lowQuota = status !== null && left < status.search_cost;
  const disabled = busy || !status || hint !== null || lowQuota || query.trim().length < 2;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      await onSubmit({
        query: query.trim(),
        max_results: maxResults,
        order,
        published_within_days: period ? Number(period) : null,
        region_code: region || null,
        summarize,
      });
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not start research");
    }
  };

  return (
    <section className="card" aria-labelledby="research-form-title">
      <h2 id="research-form-title">Research a topic</h2>
      {statusError && <p className="error">{statusError}</p>}
      {hint && <p className="notice">{hint}</p>}
      <form onSubmit={(e) => void submit(e)}>
        <label className="field">
          <span>Topic</span>
          <input
            value={query}
            maxLength={200}
            placeholder="e.g. home composting for beginners"
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <div className="row">
          <label className="field">
            <span>Sort</span>
            <select value={order} onChange={(e) => setOrder(e.target.value as SearchOrder)}>
              {ORDERS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Uploaded</span>
            <select value={period} onChange={(e) => setPeriod(e.target.value)}>
              {PERIODS.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Videos</span>
            <select value={maxResults} onChange={(e) => setMaxResults(Number(e.target.value))}>
              {[10, 25, 50].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Region</span>
            <select value={region} onChange={(e) => setRegion(e.target.value)}>
              <option value="">Any</option>
              <option value="IN">India</option>
              <option value="US">United States</option>
              <option value="GB">United Kingdom</option>
            </select>
          </label>
        </div>
        <label className="checkbox">
          <input
            type="checkbox"
            checked={summarize}
            onChange={(e) => setSummarize(e.target.checked)}
          />
          <span>
            Ask the local AI for angles, gaps and ideas (needs <code>make text-server</code>; about
            1–2 minutes)
          </span>
        </label>
        <div className="row row--end">
          {status && (
            <span className="muted small">
              Quota today: {status.quota_used_today.toLocaleString()} of{" "}
              {status.quota_limit.toLocaleString()} used. A search costs about {status.search_cost}{" "}
              (free when repeated within a day).
            </span>
          )}
          <button type="submit" className="button button--primary" disabled={disabled}>
            {busy ? "Starting…" : "Research"}
          </button>
        </div>
        {lowQuota && (
          <p className="notice">
            Not enough YouTube quota left today. It resets at midnight Pacific time.
          </p>
        )}
        {error && <p className="error">{error}</p>}
      </form>
    </section>
  );
}
