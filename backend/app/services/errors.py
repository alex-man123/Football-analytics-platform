"""Problems that a service can report. The API translates them into HTTP answers."""


class NotFoundError(Exception):
    """Something that the caller asked for does not exist. The message is safe to show."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
