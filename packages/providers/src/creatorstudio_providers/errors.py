"""Provider errors. Messages never contain API keys or request URLs with secrets."""


class ProviderError(Exception):
    """Base class for every provider failure."""


class ProviderDisabledError(ProviderError):
    """The call would leave this machine and external providers are not allowed."""


class ProviderNotConfiguredError(ProviderError):
    """A required setting (such as an API key) is missing."""


class QuotaExceededError(ProviderError):
    """The call would exceed the provider's daily quota."""


class ProviderRequestError(ProviderError):
    """The provider rejected the request or could not be reached."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class StructuredOutputError(ProviderError):
    """The model did not return valid structured output after all attempts."""
