from contextlib import suppress

import msgspec
import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_skilltool.tune.errors import MalformedAnswerError
from rygentic_skilltool.tune.store import StateCodec, decode_answer

from packages.skilltool.tests.stored_values import (
    INT64,
    SAMPLE_ANSWERS,
    SAMPLE_STATES,
    SampleAnswer,
    SampleState,
    truncated_answers,
)


@given(state=SAMPLE_STATES)
def test_a_decoded_state_equals_the_encoded_one(state: SampleState) -> None:
    codec = StateCodec(state_type=SampleState)

    assert codec.decode(codec.encode(state)) == state


class TestDecodeAnswer:
    packet_id = 'packet-7'
    json_scalars = st.none() | st.booleans() | INT64 | st.text()
    not_booleans = st.none() | INT64 | st.text() | st.lists(INT64)
    other_shapes = st.one_of(
        st.recursive(json_scalars, st.lists, max_leaves=8),
        st.builds(dict, approved=not_booleans, reason=st.text()),
        st.builds(dict, reason=st.text()),
    )

    def decode(self, data: bytes) -> SampleAnswer:
        return decode_answer(self.packet_id, data, SampleAnswer)

    @given(answer=SAMPLE_ANSWERS)
    def test_a_matching_answer_is_decoded(self, answer: SampleAnswer) -> None:
        assert self.decode(msgspec.json.encode(answer)) == answer

    @given(data=other_shapes.map(msgspec.json.encode) | truncated_answers())
    def test_any_other_shape_is_refused_with_the_packet_id(self, data: bytes) -> None:
        with pytest.raises(MalformedAnswerError, match=self.packet_id):
            self.decode(data)

    @given(data=st.binary())
    def test_arbitrary_bytes_never_raise_another_error(self, data: bytes) -> None:
        with suppress(MalformedAnswerError):
            assert isinstance(self.decode(data), SampleAnswer)
