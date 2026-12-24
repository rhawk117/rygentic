"""What stops an input from being checked."""

from rygentic_core.errors import CannotCheckError


class UnreadableStdinError(CannotCheckError):
    def __init__(self, *, reason: str) -> None:
        self.reason = reason
        super().__init__(f'could not read stdin: {reason}')


class RepeatedStdinError(CannotCheckError):
    def __init__(self) -> None:
        super().__init__('only one of the two documents to compare can come from stdin')
