import msgspec
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from rygentic_core.findings import Finding, Verdict, decode_problem, error, info, warning

LEVELS = st.sampled_from(('error', 'warning', 'info'))
FINDINGS = st.lists(st.builds(Finding, level=LEVELS, message=st.text())).map(tuple)


class TestVerdict:
    def create_verdict(self, *findings: Finding, strict: bool = False) -> Verdict:
        return Verdict(label='demo', findings=findings, strict=strict)

    @pytest.mark.regression
    @given(findings=FINDINGS)
    @example(findings=(error('a'), warning('b'), error('c'))).via(
        'only the last run of equal levels was counted'
    )
    def test_summary_ignores_the_order_of_findings(self, findings: tuple[Finding, ...]) -> None:
        grouped = sorted(findings, key=lambda finding: finding.level)

        assert self.create_verdict(*findings).summary == self.create_verdict(*grouped).summary

    @given(findings=FINDINGS)
    def test_every_finding_is_counted_once(self, findings: tuple[Finding, ...]) -> None:
        verdict = self.create_verdict(*findings)

        assert verdict.errors + verdict.warnings + verdict.infos == len(findings)

    @given(findings=FINDINGS)
    def test_a_passing_strict_verdict_also_passes_without_strict(
        self, findings: tuple[Finding, ...]
    ) -> None:
        strict = self.create_verdict(*findings, strict=True)
        lenient = self.create_verdict(*findings)

        assert strict.exit_code >= lenient.exit_code

    def test_warnings_fail_only_a_strict_verdict(self) -> None:
        assert not self.create_verdict(warning('careful')).failed
        assert self.create_verdict(warning('careful'), strict=True).failed

    def test_render_lists_the_findings_above_the_summary(self) -> None:
        verdict = self.create_verdict(error('broken'), info('fyi'), warning('careful'))

        assert verdict.render().splitlines() == [
            'error: broken',
            'info: fyi',
            'warning: careful',
            'FAIL demo: 1 error(s), 1 warning(s), 1 info',
        ]

    def test_render_of_no_findings_is_one_passing_line(self) -> None:
        assert self.create_verdict().render() == 'PASS demo: 0 error(s), 0 warning(s)'


class TestDecodeProblem:
    problem = msgspec.ValidationError('Expected `str`')

    def test_the_decoder_message_is_an_error(self) -> None:
        found = decode_problem(self.problem, builtin_errored=False)

        assert found == [error('Expected `str`')]

    def test_nothing_is_repeated_after_the_builtin_reported_an_error(self) -> None:
        assert decode_problem(self.problem, builtin_errored=True) == []
