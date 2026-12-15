import { useState, type FormEvent } from "react";
import type { Project } from "../api/projects";

interface ProjectPickerProps {
  projects: Project[];
  selectedId: string | null;
  loading: boolean;
  error: string | null;
  onSelect: (id: string) => void;
  onCreate: (title: string, language: string) => Promise<void>;
}

/** Choose a project, or create one. Research is saved per project. */
export function ProjectPicker({
  projects,
  selectedId,
  loading,
  error,
  onSelect,
  onCreate,
}: ProjectPickerProps) {
  const [title, setTitle] = useState("");
  const [language, setLanguage] = useState("en");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim()) return;
    setCreating(true);
    setCreateError(null);
    try {
      await onCreate(title.trim(), language);
      setTitle("");
    } catch (e: unknown) {
      setCreateError(e instanceof Error ? e.message : "Could not create the project");
    } finally {
      setCreating(false);
    }
  };

  return (
    <section className="card" aria-labelledby="project-title">
      <h2 id="project-title">Project</h2>
      {loading && <p className="muted">Loading projects…</p>}
      {error && <p className="error">{error}</p>}
      {!loading && !error && projects.length === 0 && (
        <p className="muted">No projects yet. Create one to start researching.</p>
      )}
      {projects.length > 0 && (
        <label className="field">
          <span>Current project</span>
          <select value={selectedId ?? ""} onChange={(e) => onSelect(e.target.value)}>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title} ({p.language})
              </option>
            ))}
          </select>
        </label>
      )}
      <form className="row" onSubmit={(e) => void submit(e)}>
        <label className="field field--grow">
          <span>New project</span>
          <input
            value={title}
            maxLength={200}
            placeholder="e.g. Composting for beginners"
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <label className="field">
          <span>Language</span>
          <select value={language} onChange={(e) => setLanguage(e.target.value)}>
            <option value="en">English</option>
            <option value="ta">Tamil</option>
            <option value="hi">Hindi</option>
          </select>
        </label>
        <button type="submit" className="button" disabled={creating || !title.trim()}>
          {creating ? "Creating…" : "Create"}
        </button>
      </form>
      {createError && <p className="error">{createError}</p>}
    </section>
  );
}
