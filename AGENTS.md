# CreatorStudio AI — Agent Development Instructions

## 1. Project Context

CreatorStudio AI is a local-first, AI-powered YouTube content research, creative intelligence and video production platform.

The primary objective is to accelerate original video production while minimising operating costs.

## 2. Source of Truth

Before implementing any feature, review:

- `README.md`
- `AGENTS.md`
- `docs/architecture/`
- `docs/requirements/`
- `docs/adr/`
- Relevant Trello task and acceptance criteria.

Do not implement functionality outside the assigned task without approval.

## 3. Architecture Standards

- Follow a modular monolith architecture.
- Run the application as local processes (`make dev`); no Docker (ADR-0005).
- Use React and TypeScript for the frontend.
- Use Python and FastAPI for the backend.
- Use LangGraph for agent workflow orchestration.
- Use SQLite, SQLAlchemy and Alembic for persistence.
- Use FFmpeg and Remotion for media processing and composition.
- Keep AI providers interchangeable.
- Separate business logic from infrastructure and provider integrations.
- Do not introduce microservices without approval.

## 4. AI Agent Standards

- Each agent must have a clearly defined responsibility.
- Define structured input and output contracts.
- Validate all AI-generated structured outputs.
- Keep agents independent of direct database operations where practical.
- Let the orchestrator manage workflow state and dependencies.
- Support asynchronous execution, retries and cancellation.
- Support human approval and selective regeneration.
- Store prompts separately from business logic.
- Do not execute untrusted third-party skills without review.

## 5. Coding Standards

### Python

- Use type hints and Pydantic models.
- Follow PEP 8.
- Use Ruff for linting and formatting.
- Use pytest for testing.
- Implement structured logging.
- Avoid hardcoded configurations.
- Use dependency injection where appropriate.

### TypeScript

- Enable strict TypeScript mode.
- Use reusable React components.
- Separate UI components from business logic.
- Avoid unnecessary dependencies.
- Use ESLint and Prettier.
- Handle loading, error and empty states.

## 6. Media Processing Standards

- Store generated media outside the source code.
- Maintain asset identifiers and provenance.
- Support reusable character references.
- Preserve original assets during editing.
- Support individual scene regeneration.
- Execute rendering through background workers.
- Track job progress and failures.
- Support configurable voice-over and background music volumes.

## 7. Security and Privacy

- Never commit credentials or API keys.
- Use environment variables for sensitive configuration.
- Provide `.env.example` without actual secrets.
- Validate uploaded files and external inputs.
- Prevent directory traversal and unsafe command execution.
- Review third-party dependency licences.
- Require approval before transferring sensitive local content to external providers.
- Require explicit approval before publishing videos.

## 8. Cost Management

- Prioritise free and open-source solutions.
- Do not introduce paid services without approval.
- Track external API quotas.
- Cache reusable research and generated assets.
- Avoid unnecessary AI model invocations.
- Support manual asset import when generation providers are unavailable.

## 9. Testing Standards

- Write unit tests for business logic.
- Write integration tests for provider interfaces and APIs.
- Mock external AI services during automated tests.
- Validate database migrations.
- Test failure recovery and job cancellation.
- Verify local startup (`make dev`, `make status`, `make smoke`).
- Do not claim tests passed unless they were executed.

## 10. Development Workflow

For every assigned Trello task:

1. Review requirements and acceptance criteria.
2. Identify affected components and dependencies.
3. Propose an implementation plan.
4. Implement the approved scope.
5. Execute relevant tests.
6. Update technical documentation.
7. Report completed work, test results and outstanding issues.

Do not automatically commit, push, publish or modify unrelated components without approval.

## 11. Definition of Done

A task is complete only when:

- Acceptance criteria are satisfied.
- Relevant tests pass.
- Code follows architecture and coding standards.
- No credentials or sensitive data are exposed.
- Documentation is updated.
- Known limitations are documented.
- The implementation is reviewed and approved.

## 12. Decision Management

Do not make major architectural decisions independently.

Record approved architectural changes as Architecture Decision Records under `docs/adr/`.

Clearly distinguish implemented capabilities from proposed capabilities.

When requirements are ambiguous, request clarification instead of making unsupported assumptions.
