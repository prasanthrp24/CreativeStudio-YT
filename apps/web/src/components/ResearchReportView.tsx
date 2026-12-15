import { useMemo, useState } from "react";
import { isActive, type ResearchReport, type ResearchVideo } from "../api/research";
import { formatAge, formatCount, formatDuration, formatPercent } from "../lib/format";

type SortKey = "views_per_day" | "view_count" | "published_at" | "engagement_rate";

const SORTS: { value: SortKey; label: string }[] = [
  { value: "views_per_day", label: "Views per day" },
  { value: "view_count", label: "Total views" },
  { value: "published_at", label: "Newest" },
  { value: "engagement_rate", label: "Engagement" },
];

const STATE_LABELS: Record<ResearchReport["state"], string> = {
  queued: "Waiting for the worker…",
  running: "Researching…",
  awaiting_approval: "Waiting for approval",
  succeeded: "Done",
  failed: "Failed",
  cancelled: "Cancelled",
};

function sortVideos(videos: ResearchVideo[], key: SortKey): ResearchVideo[] {
  const value = (v: ResearchVideo): number =>
    key === "published_at" ? new Date(v.published_at).getTime() : (v[key] ?? -1);
  return [...videos].sort((a, b) => value(b) - value(a));
}

interface ResearchReportViewProps {
  report: ResearchReport;
  onCancel: (jobId: string) => void;
  onRegenerate: (researchId: string) => void;
}

/** One research run: status, AI insights and the videos found. */
export function ResearchReportView({ report, onCancel, onRegenerate }: ResearchReportViewProps) {
  const [sort, setSort] = useState<SortKey>("views_per_day");
  const videos = useMemo(
    () => sortVideos(report.result?.videos ?? [], sort),
    [report.result, sort],
  );
  const regenerating = isActive(report.insights_job?.state);
  const regenerationFailed =
    report.insights_job?.state === "failed" ? report.insights_job.error : null;

  return (
    <section className="card" aria-labelledby="report-title">
      <div className="row row--spread">
        <h2 id="report-title">“{report.result?.query ?? report.request.query ?? "Research"}”</h2>
        <span className={`badge badge--${report.state}`}>{STATE_LABELS[report.state]}</span>
      </div>

      {isActive(report.state) && (
        <div className="row">
          <progress max={1} value={report.progress} aria-label="Research progress" />
          <button type="button" className="button" onClick={() => onCancel(report.id)}>
            Cancel
          </button>
        </div>
      )}
      {report.state === "failed" && report.error && <p className="error">{report.error}</p>}

      {report.result && (
        <p className="muted small">
          {report.result.videos.length} videos ·{" "}
          {report.result.quota_units === 0
            ? "from cache (no quota used)"
            : `${report.result.quota_units} quota units`}{" "}
          · searched {formatAge(report.result.searched_at)}
        </p>
      )}

      {report.state === "succeeded" && (
        <div className="insights">
          <div className="row row--spread">
            <h3>AI insights</h3>
            <button
              type="button"
              className="button"
              disabled={regenerating}
              onClick={() => onRegenerate(report.id)}
            >
              {regenerating ? "Generating…" : report.insights ? "Regenerate" : "Generate"}
            </button>
          </div>
          {regenerating && (
            <p className="muted small">The local model is writing. This takes 1–2 minutes.</p>
          )}
          {regenerationFailed && <p className="error">{regenerationFailed}</p>}
          {!report.insights && report.insights_error && !regenerating && (
            <p className="notice">No insights: {report.insights_error}</p>
          )}
          {report.insights && (
            <>
              <p>{report.insights.summary}</p>
              <div className="columns">
                <div>
                  <h4>Common angles</h4>
                  <ul>
                    {report.insights.common_angles.map((a) => (
                      <li key={a}>{a}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <h4>Gaps</h4>
                  <ul>
                    {report.insights.gaps.map((g) => (
                      <li key={g}>{g}</li>
                    ))}
                  </ul>
                </div>
              </div>
              <h4>Video ideas</h4>
              <ol className="ideas">
                {report.insights.ideas.map((idea, i) => (
                  <li key={`${i}-${idea.title}`}>
                    <strong>{idea.title}</strong>
                    <span>{idea.hook}</span>
                    <span className="muted small">{idea.angle}</span>
                  </li>
                ))}
              </ol>
              <p className="muted small">
                Written by {report.insights_model ?? "the text model"}. Check facts before using.
              </p>
            </>
          )}
        </div>
      )}

      {videos.length > 0 && (
        <>
          <div className="row row--spread">
            <h3>Videos</h3>
            <label className="field field--inline">
              <span>Sort by</span>
              <select value={sort} onChange={(e) => setSort(e.target.value as SortKey)}>
                {SORTS.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="table-wrap">
            <table className="videos">
              <thead>
                <tr>
                  <th scope="col">Video</th>
                  <th scope="col">Views</th>
                  <th scope="col">Per day</th>
                  <th scope="col">Engagement</th>
                  <th scope="col">Length</th>
                  <th scope="col">Uploaded</th>
                </tr>
              </thead>
              <tbody>
                {videos.map((v) => (
                  <tr key={v.video_id}>
                    <td>
                      <a href={v.url} target="_blank" rel="noreferrer noopener">
                        {v.title}
                      </a>
                      <div className="muted small">{v.channel_title}</div>
                    </td>
                    <td>{formatCount(v.view_count)}</td>
                    <td>{formatCount(v.views_per_day)}</td>
                    <td>{formatPercent(v.engagement_rate)}</td>
                    <td>{formatDuration(v.duration_seconds)}</td>
                    <td>{formatAge(v.published_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {report.state === "succeeded" && videos.length === 0 && (
        <p className="muted">YouTube returned no videos. Try a broader topic.</p>
      )}
    </section>
  );
}
