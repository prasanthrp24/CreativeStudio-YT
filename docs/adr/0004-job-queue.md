# ADR-0004: SQLite job queue first, LangGraph later

- Status: Accepted
- Date: 2026-12-15
- Task: CS-004

## Context

The two project documents disagree about workflow orchestration:

- `AGENTS.md` §3 says: "Use LangGraph for agent workflow orchestration."
- The architecture document (ADD §3, §4) says: "Start with a durable SQLite job
  queue and one worker; add LangGraph when branching and checkpoint needs
  justify it."

CS-004 needs background jobs now: renders take minutes (CS-003 measured 0.15–0.8×
real time) and must survive restarts, be cancellable and be retried. There are
no multi-step agent workflows yet.

The user chose the simple queue first on 2026-12-15.

## Decision

- Jobs are rows in the SQLite `jobs` table. One worker process claims them one
  at a time. There is no separate broker (no Redis, no Celery).
- States: `queued`, `running`, `succeeded`, `failed`, `cancelled`.
  `awaiting_approval` is reserved for human approval steps.
- Claiming is a single `UPDATE … WHERE id = (oldest runnable) RETURNING`
  statement, so a job is never taken twice. Queue writes use `BEGIN IMMEDIATE`.
- Reliability:
  - Heartbeats every 5 s. A running job with no heartbeat for 60 s is
    requeued, or failed if no attempts are left.
  - Up to 3 attempts with exponential back-off (10 s, 20 s, …, at most 1 h).
    Errors that a retry can't fix fail at once.
  - Cancelling a queued job takes effect immediately. A running job gets a
    flag, and the worker stops the handler (and FFmpeg) at its next heartbeat.
  - A worker shutdown puts the running job back without using up an attempt.
  - Identical requests (same type, project and payload) while a job is still
    active return that job. A partial unique index enforces this.
  - FFmpeg processes are recorded under `.runtime/children/` and stopped on the
    next start-up if a worker was killed.
- Handlers validate their payload with a Pydantic model and never touch the
  database. The worker records results and produced assets in one transaction.
- LangGraph can be added later as a job handler (one job runs one graph, with
  LangGraph's checkpoints stored in SQLite). The queue stays the way work is
  scheduled, retried and cancelled.

## When to revisit

Add LangGraph when a workflow needs branching, loops or resumable multi-step
state, such as research → script → storyboard with approvals and selective
regeneration (R1). Replace the queue itself only if more than one machine must
run jobs, or if SQLite write contention becomes measurable.

## Consequences

- No extra service to run or monitor; fits the 8 GB Mac.
- `AGENTS.md` §3 and this ADR disagree until LangGraph is introduced. This ADR
  records the approved exception; `AGENTS.md` was not changed.
- One job at a time. That suits rendering (CS-003), but slow jobs that don't
  render will also wait in line. A per-type limit can be added later.
- In Docker mode, SQLite WAL needs file locking and shared memory on the
  workspace bind mount. Not tested yet, because Docker is deferred. If it
  misbehaves, move `db/` to a named volume.
