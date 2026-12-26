"""Internal HTTP error type (plain JS ``Error`` analogue: name='Error', message=code, no fields)."""


class _HttpError(Exception):
    """Public HTTP error carrying only a stable error code as its message."""

    name = "Error"

    def __init__(self, code: str) -> None:
        super().__init__(code)
