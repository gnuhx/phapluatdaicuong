"""Errors every layer may raise or catch. Messages are Vietnamese: they reach the user."""


class MissingConfig(RuntimeError):
    """A required .env value is not set."""


class DocumentError(Exception):
    """Lookup failed. The message is Vietnamese and safe to show to the model."""


class GeocodeError(Exception):
    """The place search refused or failed (bad key, quota, network). Vietnamese message."""
