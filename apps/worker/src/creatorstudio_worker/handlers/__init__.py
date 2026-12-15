"""Job handlers, registered by job type."""

from creatorstudio_worker.handlers.base import JobHandler
from creatorstudio_worker.handlers.render_sample import RenderSampleHandler


def default_handlers() -> dict[str, JobHandler]:
    handlers: list[JobHandler] = [RenderSampleHandler()]
    return {h.job_type: h for h in handlers}
