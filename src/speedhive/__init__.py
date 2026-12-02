"""Speedhive – MyLaps Event Results API client and tooling."""

from speedhive.client import Client, AuthenticatedClient, BaseClient
from speedhive.wrapper import SpeedhiveClient
from speedhive.core import File, Response, UNSET, Unset
from speedhive.errors import (
    SpeedhiveError,
    SpeedhiveHTTPError,
    SpeedhiveResponseError,
    UnexpectedStatus,
)

try:
    from importlib.metadata import PackageNotFoundError, version as _version

    __version__ = _version("speedhive-tools")
except PackageNotFoundError:  # running from a source tree without an install
    __version__ = "0+unknown"

__all__ = [
    "AuthenticatedClient",
    "BaseClient",
    "Client",
    "File",
    "Response",
    "SpeedhiveClient",
    "SpeedhiveError",
    "SpeedhiveHTTPError",
    "SpeedhiveResponseError",
    "UNSET",
    "UnexpectedStatus",
    "Unset",
    "__version__",
]
