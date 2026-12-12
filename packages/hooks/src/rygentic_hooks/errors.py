"""Failures the hooks command reports without blocking Claude Code."""


class HooksError(Exception):
    pass


class UnexpectedEventError(HooksError):
    def __init__(self, *, expected: str, received: str) -> None:
        self.expected = expected
        self.received = received
        super().__init__(f'expected a {expected} payload, received {received}')
