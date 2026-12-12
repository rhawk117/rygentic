import json
import sys

import anyio


class TestEntryPoint:
    command = (sys.executable, '-m', 'rygentic_prosetool.main', 'scan')

    async def test_text_piped_to_the_command_is_scanned(self) -> None:
        completed = await anyio.run_process(self.command, input=b'A vibrant town.\n', check=False)

        assert completed.returncode == 0
        assert json.loads(completed.stdout)['documents'][0]['rule_counts'] == {'P04': 1}

    async def test_input_that_is_not_text_exits_two(self) -> None:
        completed = await anyio.run_process(self.command, input=b'\xff\xfe', check=False)

        assert completed.returncode == 2
        assert b'could not read stdin' in completed.stderr
