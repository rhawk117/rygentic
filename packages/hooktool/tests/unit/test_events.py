import pytest
from rygentic_hooktool.events import (
    ENFORCEMENT_EVENTS,
    EVENT_NAMES,
    EVERY_TOOL_CALL_EVENTS,
    EXIT_2_IGNORED_EVENTS,
    MATCHERLESS_EVENTS,
    PLAIN_TEXT_EVENTS,
    TimeoutDefaults,
)


def event_group_cases() -> pytest.MarkDecorator:
    return pytest.mark.parametrize(
        'events',
        [
            pytest.param(MATCHERLESS_EVENTS, id='matcherless'),
            pytest.param(EVERY_TOOL_CALL_EVENTS, id='every-tool-call'),
            pytest.param(ENFORCEMENT_EVENTS, id='enforcement'),
            pytest.param(PLAIN_TEXT_EVENTS, id='plain-text'),
            pytest.param(EXIT_2_IGNORED_EVENTS, id='exit-2-ignored'),
            pytest.param(frozenset(TimeoutDefaults().lowered), id='lowered-timeouts'),
        ],
    )


@event_group_cases()
def test_every_group_holds_only_real_events(events: frozenset[str]) -> None:
    assert events <= EVENT_NAMES
