"""Problems that a service can report. The API translates them into HTTP answers."""


class ServiceError(Exception):
    """The code is for programs. The message is for people, and safe to show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class NotFoundError(ServiceError):
    """Something that the caller asked for does not exist."""


class ConflictError(ServiceError):
    """The request is valid, but not possible in the present state."""


class StartError(ServiceError):
    """The separate process of a backtest could not start."""
