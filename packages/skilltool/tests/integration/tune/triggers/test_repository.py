from typing import TYPE_CHECKING

import pytest
from rygentic_skilltool.tune.domain.values import LoopOptions
from rygentic_skilltool.tune.errors import MalformedTriggerSetError
from rygentic_skilltool.tune.triggers.repository import YamlTriggerSetReader

from packages.skilltool.tests.samples import TRIGGERS

if TYPE_CHECKING:
    from packages.skilltool.tests.integration.tune.library_files import LibraryFiles


class TestYamlTriggerSetReader:
    reader = YamlTriggerSetReader()

    def test_every_labeled_request_is_read(self, library_files: LibraryFiles) -> None:
        examples = self.reader.read(library_files.triggers_file, LoopOptions())

        assert [(example.request, example.expected) for example in examples] == [
            (entry.request, frozenset(entry.skills)) for entry in TRIGGERS
        ]

    def test_an_entry_of_the_wrong_shape_is_refused(self, library_files: LibraryFiles) -> None:
        path = library_files.triggers_file
        path.write_text('- request: [not, a, string]\n  skills: []\n', encoding='utf-8')

        with pytest.raises(MalformedTriggerSetError):
            self.reader.read(path, LoopOptions())
