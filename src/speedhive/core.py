"""Shared types: sentinels, file upload, generic response.

Re-exported from the generated client rather than copied: the generated API
functions test ``isinstance(x, Unset)`` and ``x is UNSET`` against their own
objects, so a separate copy of the sentinel would be sent as a real value.
"""

from speedhive.generated.types import UNSET, File, FileTypes, Response, Unset

__all__ = ["UNSET", "File", "FileTypes", "Response", "Unset"]
