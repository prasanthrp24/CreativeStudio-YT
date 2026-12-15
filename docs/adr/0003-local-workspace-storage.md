# ADR-0003: Local workspace storage

- Status: Accepted. Container and bind-mount parts superseded by [ADR-0005](0005-local-runtime.md):
  the workspace is a normal folder, `CS_WORKSPACE_DIR` (default `~/CreatorStudio/workspace`)
- Date: 2026-12-14
- Task: CS-002

## Context

Projects, generated media and runtime state must persist across container
restarts and stay out of the source tree (AGENTS.md §6, ADD §7). The repository
currently sits inside iCloud Drive; storing gigabytes of media there would sync
it to iCloud and slow down Docker file access.

## Decision

- One host folder is bind-mounted into the API and worker at `/workspace`.
- Host location: `CS_HOST_WORKSPACE_DIR`, default `$HOME/CreatorStudio/workspace`
  (outside iCloud Drive). Compose creates it if missing.
- Inside containers the path is always `CS_WORKSPACE_DIR=/workspace`.
- Layout, created by the API and worker on startup:
  `projects/`, `assets/`, `exports/`, `cache/`, `db/` (reserved for SQLite),
  `logs/`, `.runtime/` (heartbeats and probes).
- A bind mount (not a named Docker volume) so the files are visible in Finder
  and easy to back up.
- `/health` reports whether the workspace is writable and returns 503 if not.

## Consequences

- Deleting containers or images never deletes workspace data. Removing the host
  folder does.
- Bind mounts through the Colima VM are slower than named volumes. Acceptable for
  media files; revisit if SQLite performance on the mount is poor.
- Backups of the workspace are the user's responsibility for now (ADD §10 asks
  for tested backup and restore in a later task).
