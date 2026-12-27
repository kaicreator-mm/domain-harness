"""Internal workflow error type (plain JS ``Error`` analogue: name='Error', message=code, no fields)."""


class _ExternalError(Exception):
    """Public workflow error carrying only a stable error code as its message."""

    name = "Error"

    def __init__(self, code: str) -> None:
        super().__init__(code)


def _error(code: str) -> _ExternalError:
    return _ExternalError(code)
