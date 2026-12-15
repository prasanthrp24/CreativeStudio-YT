"""Job handlers, registered by job type."""

from creatorstudio_worker.handlers.base import JobHandler
from creatorstudio_worker.handlers.render_sample import RenderSampleHandler
from creatorstudio_worker.handlers.research import (
    ResearchInsightsHandler,
    ResearchYouTubeHandler,
)


def default_handlers() -> dict[str, JobHandler]:
    handlers: list[JobHandler] = [
        RenderSampleHandler(),
        ResearchYouTubeHandler(),
        ResearchInsightsHandler(),
    ]
    return {h.job_type: h for h in handlers}
