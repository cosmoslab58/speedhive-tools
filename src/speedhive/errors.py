"""Errors raised by speedhive-tools.

``UnexpectedStatus`` is the generated client's own class (raised when
``raise_on_unexpected_status`` is on), re-exported so ``except
speedhive.UnexpectedStatus`` actually matches what is raised.
"""

from speedhive.generated.errors import UnexpectedStatus


class SpeedhiveError(Exception):
    """Base class for errors raised by the speedhive-tools wrapper."""


class SpeedhiveHTTPError(SpeedhiveError):
    """The API answered with an HTTP error status (4xx/5xx after retries)."""

    def __init__(self, status_code: int, content: bytes, url: str = ""):
        self.status_code = status_code
        self.content = content
        self.url = url
        snippet = (content or b"")[:300].decode(errors="replace")
        where = f" for {url}" if url else ""
        super().__init__(f"Speedhive API returned HTTP {status_code}{where}: {snippet}")


class SpeedhiveResponseError(SpeedhiveError):
    """The API answered 2xx but the body is not the JSON we asked for."""

    def __init__(self, message: str, content: bytes = b""):
        self.content = content
        super().__init__(message)


__all__ = ["SpeedhiveError", "SpeedhiveHTTPError", "SpeedhiveResponseError", "UnexpectedStatus"]
