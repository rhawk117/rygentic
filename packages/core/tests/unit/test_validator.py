import pytest
from rygentic_core.errors import UnreadableReportError
from rygentic_core.findings import error, warning
from rygentic_core.validator import parse_report


class TestParseReport:
    skill_section = (
        b'{"errors": [{"path": "name", "message": "bad name", "code": null},'
        b' {"path": "", "message": "empty path"}, {"message": "no path"}],'
        b' "warnings": [{"path": "d", "message": "no description"}]}'
    )
    manifest_section = (
        b'{"errors": [{"path": "version", "message": "bad version"}], "warnings": []}'
    )

    def encode_report(self, *, manifest: bytes = b'null', contents: bytes = b'[]') -> bytes:
        return b'{"success": false, "manifest": %b, "contents": %b}' % (manifest, contents)

    def test_a_finding_is_prefixed_with_its_path_only_when_it_has_one(self) -> None:
        output = self.encode_report(contents=b'[%b]' % self.skill_section)

        assert parse_report(output) == [
            error('name: bad name'),
            error('empty path'),
            error('no path'),
            warning('d: no description'),
        ]

    def test_manifest_findings_are_left_out_on_request(self) -> None:
        output = self.encode_report(manifest=self.manifest_section)

        assert parse_report(output) == [error('version: bad version')]
        assert parse_report(output, include_manifest=False) == []

    def test_output_that_is_not_json_cannot_be_read(self) -> None:
        with pytest.raises(UnreadableReportError, match='no JSON report'):
            parse_report('Error: something broke')
