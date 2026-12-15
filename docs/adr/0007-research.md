# ADR-0007: Topic research as background jobs

- Status: Accepted (plan approved by the user on 2026-12-15: "yes, start CS-007")
- Date: 2026-12-15
- Task: CS-007

## Context

CS-006 added the YouTube and text providers. CS-007 makes them useful: the user
types a topic and sees which existing videos do well, plus AI suggestions. On
this Mac the local model needs 1–2 minutes for the suggestions, and YouTube
calls cost quota, so the work must not block the API and must be saved.

## Decision

- **Two job types** on the existing queue (ADR-0004):
  - `research.youtube`: search (100 units) and video details (1 unit), metrics,
    then optional insights from the text model. If the text model fails (for
    example the text server isn't running), the research still succeeds and the
    reason is saved in `insights_error`.
  - `research.insights`: regenerate insights for an earlier run. The API copies
    that run's videos into the payload, so no YouTube quota is used.
- **Results are stored as the job result**, validated by `ResearchResult` and
  `InsightsResult` (`creatorstudio_core.research`). Handlers still never touch
  the database. A project's research is its `research.youtube` jobs; the newest
  successful `research.insights` job replaces a run's insights. A separate
  table can come later if research needs editing or sharing across projects.
- **Metrics:** views per day since upload (videos younger than a day count as one
  day) and engagement ((likes + comments) / views, when public).
- **Insights prompt** in `creatorstudio_core/research/prompts/`, separate from
  code (AGENTS.md §4). It lists the 15 videos with the most views per day,
  titles and numbers only, to keep it short for the slow local model. Output is
  validated against `ResearchInsights` (summary, 2–6 angles, 1–5 gaps, 3–5 ideas)
  with one correction attempt.
- **Third-party text in prompts:** titles and channel names are written by other
  people. They are put on one line each, `<`/`>` are replaced, they are wrapped in
  a `<videos>` block, and the system prompt says not to follow instructions in
  them. The output can only be the validated JSON, shown as text in the UI.
- **Search language:** the API sets `relevance_language` to the project's
  language (YouTube treats it as a preference, not a filter) and asks for
  insights in that language.
- **Date filter** rounds to the start of the UTC day so the same search stays
  cacheable for the whole day.
- **API:** `GET /research/status`, `POST /projects/{id}/research`,
  `GET /projects/{id}/research`, `POST /research/{job_id}/insights`. Starting
  research returns 409 with the setup hint when YouTube isn't ready.
- **UI:** one screen with project picker, research form (with quota left today),
  earlier runs, insights and a sortable video table. It polls every 2 s while a
  job runs. Thumbnails are not loaded; titles link to YouTube.

## Consequences

- A research run costs about 101 units (about 99 runs per day on the free
  quota); repeating it within `CS_RESEARCH_CACHE_HOURS` costs nothing.
- Cancelling stops between steps, but cannot interrupt the model mid-reply (up
  to `CS_TEXT_TIMEOUT_SECONDS`). The worker runs one job at a time, so a long
  insights job delays the next job.
- Insights from the 1.5B model are valid but generic (live test, 2026-12-15).
  They are a starting point, not a strategy; the UI says to check them.
- Not yet: transcripts, comments, channel tracking, trends over time, using
  research in scripts (later tasks).
