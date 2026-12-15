import { useCallback, useEffect, useState } from "react";
import { errorMessage } from "../api/client";
import { createProject, listProjects, type Project } from "../api/projects";
import {
  cancelJob,
  getResearchStatus,
  isActive,
  listResearch,
  regenerateInsights,
  startResearch,
  type ResearchReport,
  type ResearchRequest,
  type ResearchStatus,
} from "../api/research";
import { formatDateTime } from "../lib/format";
import { ProjectPicker } from "./ProjectPicker";
import { ResearchForm } from "./ResearchForm";
import { ResearchReportView } from "./ResearchReportView";

export const POLL_INTERVAL_MS = 2_000;

function needsPolling(reports: ResearchReport[]): boolean {
  return reports.some((r) => isActive(r.state) || isActive(r.insights_job?.state));
}

/** Research screen: pick a project, run a search, read past results. */
export function ResearchPage({ pollIntervalMs = POLL_INTERVAL_MS }: { pollIntervalMs?: number }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<string | null>(null);
  const [projectId, setProjectId] = useState<string | null>(null);
  const [status, setStatus] = useState<ResearchStatus | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [reports, setReports] = useState<ResearchReport[]>([]);
  const [reportsError, setReportsError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    listProjects(controller.signal)
      .then((items) => {
        setProjects(items);
        setProjectId((current) => current ?? items[0]?.id ?? null);
      })
      .catch((e: unknown) => {
        if (!controller.signal.aborted) setProjectsError(errorMessage(e));
      })
      .finally(() => {
        if (!controller.signal.aborted) setProjectsLoading(false);
      });
    return () => controller.abort();
  }, []);

  const applyStatus = useCallback((next: ResearchStatus) => {
    setStatus(next);
    setStatusError(null);
  }, []);
  const applyStatusError = useCallback((e: unknown) => {
    setStatusError(`Could not read research status: ${errorMessage(e)}`);
  }, []);
  const applyReports = useCallback((items: ResearchReport[]) => {
    setReports(items);
    setReportsError(null);
    setSelectedId((current) =>
      current && items.some((r) => r.id === current) ? current : (items[0]?.id ?? null),
    );
  }, []);
  const applyReportsError = useCallback((e: unknown) => setReportsError(errorMessage(e)), []);

  const reload = useCallback(
    (id: string): Promise<void> => listResearch(id).then(applyReports, applyReportsError),
    [applyReports, applyReportsError],
  );

  useEffect(() => {
    const controller = new AbortController();
    getResearchStatus(controller.signal).then(applyStatus, (e: unknown) => {
      if (!controller.signal.aborted) applyStatusError(e);
    });
    return () => controller.abort();
  }, [applyStatus, applyStatusError]);

  useEffect(() => {
    if (!projectId) return;
    const controller = new AbortController();
    listResearch(projectId, controller.signal).then(applyReports, (e: unknown) => {
      if (!controller.signal.aborted) applyReportsError(e);
    });
    return () => controller.abort();
  }, [projectId, applyReports, applyReportsError]);

  const polling = needsPolling(reports);
  useEffect(() => {
    if (!projectId || !polling) return;
    const timer = window.setInterval(() => {
      void reload(projectId);
      getResearchStatus().then(applyStatus, applyStatusError);
    }, pollIntervalMs);
    return () => window.clearInterval(timer);
  }, [projectId, polling, pollIntervalMs, reload, applyStatus, applyStatusError]);

  const selectProject = (id: string) => {
    setReports([]);
    setSelectedId(null);
    setProjectId(id);
  };

  const handleCreate = async (title: string, language: string) => {
    const project = await createProject(title, language);
    setProjects((current) => [project, ...current]);
    selectProject(project.id);
  };

  const handleStart = async (request: ResearchRequest) => {
    if (!projectId) return;
    setStarting(true);
    try {
      const job = await startResearch(projectId, request);
      setSelectedId(job.id);
      await reload(projectId);
    } finally {
      setStarting(false);
    }
  };

  const runAction = async (action: () => Promise<unknown>) => {
    setActionError(null);
    try {
      await action();
      if (projectId) await reload(projectId);
    } catch (e: unknown) {
      setActionError(errorMessage(e));
    }
  };

  const selected = reports.find((r) => r.id === selectedId) ?? null;

  return (
    <div className="research">
      <ProjectPicker
        projects={projects}
        selectedId={projectId}
        loading={projectsLoading}
        error={projectsError}
        onSelect={selectProject}
        onCreate={handleCreate}
      />

      {projectId && (
        <ResearchForm
          status={status}
          statusError={statusError}
          busy={starting}
          onSubmit={handleStart}
        />
      )}

      {reportsError && <p className="error">Could not load research: {reportsError}</p>}
      {actionError && <p className="error">{actionError}</p>}

      {reports.length > 1 && (
        <nav className="card history" aria-label="Earlier research">
          <h2>Earlier research</h2>
          <ul>
            {reports.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  className={`link-button${r.id === selectedId ? " link-button--active" : ""}`}
                  aria-current={r.id === selectedId ? "true" : undefined}
                  onClick={() => setSelectedId(r.id)}
                >
                  {r.request.query ?? "Research"}
                </button>{" "}
                <span className="muted small">
                  {formatDateTime(r.created_at)} · {r.state}
                  {r.request.summarize === false ? " · no AI" : ""}
                </span>
              </li>
            ))}
          </ul>
        </nav>
      )}

      {selected && (
        <ResearchReportView
          report={selected}
          onCancel={(id) => void runAction(() => cancelJob(id))}
          onRegenerate={(id) => void runAction(() => regenerateInsights(id))}
        />
      )}
    </div>
  );
}
