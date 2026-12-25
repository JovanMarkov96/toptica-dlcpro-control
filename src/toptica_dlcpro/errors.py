class TopticaDLCError(Exception):
    """Base class for all toptica-dlcpro library errors."""


class ConnectionErrorDLC(TopticaDLCError):
    """Raised for connection, open, or close failures."""


class ParameterError(TopticaDLCError):
    """Raised when a device parameter read or write fails."""


class ValidationErrorDLC(TopticaDLCError):
    """Raised when caller input is outside accepted range or format."""
