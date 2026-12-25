import json
import os
import subprocess
import sys

import anyio


class TestEntryPoint:
    command = (sys.executable, '-m', 'rygentic_usagetool.main', 'aggregate', '--list')

    async def test_the_command_prints_one_json_document(self) -> None:
        completed = await anyio.run_process(self.command, check=False)

        assert completed.returncode == 0
        assert json.loads(completed.stdout)

    async def test_a_closed_pipe_leaves_no_traceback(self) -> None:
        reading_end, writing_end = os.pipe()
        os.close(reading_end)

        completed = await anyio.run_process(
            self.command, stdout=writing_end, stderr=subprocess.PIPE, check=False
        )
        os.close(writing_end)

        assert completed.returncode == 1
        assert completed.stderr == b''
