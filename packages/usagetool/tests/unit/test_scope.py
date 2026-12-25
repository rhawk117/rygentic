from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.scope import Period

ORIGIN = datetime(2026, 1, 1, tzinfo=UTC)
TEN_YEARS = timedelta(days=3650)


class TestPreviousPeriod:
    offsets = st.timedeltas(min_value=-TEN_YEARS, max_value=TEN_YEARS)
    lengths = st.timedeltas(min_value=timedelta(), max_value=TEN_YEARS)

    @given(offset=offsets, length=lengths)
    def test_it_has_the_same_length_and_ends_where_this_one_starts(
        self, offset: timedelta, length: timedelta
    ) -> None:
        start = ORIGIN + offset
        period = Period(start=start, end=start + length)

        previous = period.previous

        assert previous == Period(start=start - length, end=start)
