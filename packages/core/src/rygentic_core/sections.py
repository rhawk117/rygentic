"""Checks a Markdown body that is divided into XML sections."""

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING
from xml.parsers import expat

from rygentic_core.fences import unfenced_lines
from rygentic_core.findings import error, warning

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from rygentic_core.findings import Finding

SECTION_TAG = re.compile(r'<(/?)([a-z_]+)>')
INLINE_CODE = re.compile(r'`[^`\n]*`')
ROOT_WRAPPER = re.compile(r'\s*<([a-z_]+)>')
BARE_AMPERSAND = re.compile(r'&(?![a-zA-Z]+;|#\d+;)')
XML_DECLARATION = re.compile(r'<!\s*(?:doctype|entity)\b', re.IGNORECASE)
FINAL_CHUNK = True


@dataclass(slots=True, kw_only=True, frozen=True)
class SectionLayout:
    required: tuple[str, ...]
    optional: frozenset[str] = frozenset()

    @property
    def vocabulary(self) -> frozenset[str]:
        return self.optional.union(self.required)


@dataclass(slots=True, kw_only=True, frozen=True)
class Tag:
    line: int
    name: str
    closing: bool


@dataclass(slots=True, kw_only=True, frozen=True)
class SectionScan:
    top_level: tuple[str, ...]
    findings: tuple[Finding, ...]


def section_tags(body: str) -> list[Tag]:
    return [
        Tag(line=number, name=name, closing=bool(slash))
        for number, line in unfenced_lines(body)
        for slash, name in SECTION_TAG.findall(INLINE_CODE.sub('', line))
    ]


def mismatch(tag: Tag, open_sections: Sequence[str]) -> Finding:
    current = open_sections[-1] if open_sections else 'none'
    return error(f'line {tag.line} closes </{tag.name}> but the open section is <{current}>')


def scan_sections(tags: Iterable[Tag]) -> SectionScan:
    open_sections: list[str] = []
    top_level: list[str] = []
    findings: list[Finding] = []
    for tag in tags:
        if not tag.closing:
            if not open_sections:
                top_level.append(tag.name)

            open_sections.append(tag.name)
            continue

        if open_sections[-1:] == [tag.name]:
            open_sections.pop()
            continue

        findings.append(mismatch(tag, open_sections))

    findings.extend(error(f'<{name}> is never closed') for name in open_sections)
    return SectionScan(top_level=tuple(top_level), findings=tuple(findings))


def check_stray_tags(tags: Iterable[Tag], layout: SectionLayout) -> list[Finding]:
    strays = sorted({tag.name for tag in tags} - layout.vocabulary)
    return [
        warning(
            f'<{stray}> is not a section tag; if it is a placeholder '
            f'write it as {stray.upper()} so it cannot be read as markup'
        )
        for stray in strays
    ]


def check_required_sections(top_level: Sequence[str], layout: SectionLayout) -> list[Finding]:
    missing = [section for section in layout.required if section not in top_level]
    if missing:
        return [error(f'required section <{section}> is missing') for section in missing]

    present = [section for section in top_level if section in layout.required]
    if len(present) > len(layout.required):
        return [error(f'a required section appears more than once: {present}')]

    if present != list(layout.required):
        return [error(f'required sections out of order: {present}')]

    return []


def check_root_wrapper(body: str, layout: SectionLayout) -> list[Finding]:
    wrapper = ROOT_WRAPPER.match(body)
    if wrapper is None or wrapper[1] in layout.vocabulary:
        return []

    if not body.rstrip().endswith(f'</{wrapper[1]}>'):
        return []

    return [
        error(
            f'body is wrapped in a single root element <{wrapper[1]}>; '
            'sections must sit directly under the frontmatter'
        )
    ]


def check_strict_xml(body: str) -> list[Finding]:
    escaped = BARE_AMPERSAND.sub('&amp;', body)
    if XML_DECLARATION.search(escaped):
        return [warning('document and entity declarations are not supported in the body')]

    parser = expat.ParserCreate()
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try:
        parser.Parse(f'<body>{escaped}</body>', FINAL_CHUNK)
    except expat.ExpatError as problem:
        return [
            warning(
                f'not strictly parseable ({problem}); if section tags balance above, '
                "a bare '<' or '&' in Markdown is the cause and is acceptable"
            )
        ]

    return []


def check_sections(body: str, layout: SectionLayout) -> list[Finding]:
    tags = section_tags(body)
    scan = scan_sections(tag for tag in tags if tag.name in layout.vocabulary)
    return [
        *scan.findings,
        *check_stray_tags(tags, layout),
        *check_required_sections(scan.top_level, layout),
        *check_root_wrapper(body, layout),
        *check_strict_xml(body),
    ]
