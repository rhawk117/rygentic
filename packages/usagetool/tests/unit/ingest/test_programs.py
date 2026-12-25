from dataclasses import dataclass
from pathlib import PurePath
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st
from rygentic_usagetool.ingest.programs import find_file_path, find_program, find_skill

if TYPE_CHECKING:
    from _pytest.mark import ParameterSet

REPOSITORY = PurePath('/work/app')


@dataclass(slots=True, kw_only=True, frozen=True)
class Command:
    name: str
    command: str
    program: str | None
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def command_cases() -> pytest.MarkDecorator:
    commands = (
        Command(name='plain', command='git status', program='git'),
        Command(name='alone', command='ls', program='ls'),
        Command(name='path', command='  /usr/bin/env python', program='env'),
        Command(name='assignments', command='A=1 B="x y" C=$HOME/z make all', program='make'),
        Command(name='braced-variable', command='PATH="${HOME}/bin:$PATH" uv run', program='uv'),
        Command(name='next-line', command='A=1\ngit push', program='git'),
        Command(name='continued', command='A=1 \\\n git push', program='git'),
        Command(name='operator', command='cd;ls', program='cd'),
        Command(name='only-assignment', command='TOKEN=hunter2', program=None),
        Command(name='substitution', command='T=$(cat hunter2) git', program=None),
        Command(name='backticks', command='T=`echo hunter2 x` git', program=None),
        Command(name='quoted-substitution', command='T="$(echo hunter2)" git', program=None),
        Command(name='default-expansion', command='T=${U:-a hunter2 b} git', program=None),
        Command(name='ansi-quote', command="T=$'a\\' hunter2' git", program=None),
        Command(name='array', command='T=(a hunter2) git', program=None),
        Command(name='open-quote', command='T="hunter2 git', program=None),
        Command(name='quoted-program', command='"my tool" run', program=None),
        Command(name='variable-program', command='$TOOL run', program=None),
        Command(name='comment', command='# hunter2', program=None),
        Command(name='redirect', command='2>&1 git', program=None),
        Command(name='empty', command='', program=None),
        Command(name='cd-and', command='cd /work/app && git status', program='git'),
        Command(name='cd-then', command='cd src; make', program='make'),
        Command(name='cd-glued', command='cd src&&make', program='make'),
        Command(name='cd-quoted', command='cd "my hunter2 dir" && git', program='git'),
        Command(name='cd-variable', command='cd $HOME/app && git', program='git'),
        Command(name='cd-repeated', command='cd a && cd b; uv run', program='uv'),
        Command(name='cd-after-assignment', command='A=1 cd a && git', program='git'),
        Command(name='assignment-after-cd', command='cd a && A=1 git', program='git'),
        Command(name='cd-next-line', command='cd a && \\\n git', program='git'),
        Command(name='cd-alone', command='cd /work/app', program='cd'),
        Command(name='cd-trailing-operator', command='cd hunter2;\n', program='cd'),
        Command(name='cd-repeated-alone', command='cd a && cd b', program='cd'),
        Command(name='cd-substitution', command='cd $(echo x; hunter2) && git', program='cd'),
        Command(name='cd-backticks', command='cd `echo x; hunter2` && git', program='cd'),
        Command(name='cd-quoted-substitution', command='cd "$(x; hunter2)" && git', program='cd'),
        Command(name='cd-ansi-quote', command="cd $'a\\'; hunter2' && git", program='cd'),
        Command(name='cd-open-quote', command='cd "a; hunter2', program='cd'),
        Command(name='cd-unquoted-space', command='cd my hunter2 && git', program='cd'),
        Command(name='cd-or', command='cd a || exit', program='cd'),
        Command(name='cd-comment', command='cd # && hunter2', program='cd'),
        Command(name='cd-then-variable', command='cd a && $TOOL', program=None),
    )
    return pytest.mark.parametrize('case', [command.param for command in commands])


class TestFindProgram:
    secrets = st.text(alphabet='abcXYZ019 ;|&()#=/', min_size=1).map('secret-{}'.format)

    @command_cases()
    def test_command_names_its_program(self, case: Command) -> None:
        assert find_program(case.command) == case.program

    @given(secret=secrets, quote=st.sampled_from(('"', "'")))
    def test_quoted_secret_is_never_the_program(self, secret: str, quote: str) -> None:
        command = f'TOKEN={quote}{secret}{quote} git push'

        assert find_program(command) == 'git'

    @given(secret=secrets, quote=st.sampled_from(('"', "'")))
    def test_quoted_directory_is_never_the_program(self, secret: str, quote: str) -> None:
        command = f'cd {quote}{secret}{quote} && git push'

        assert find_program(command) == 'git'

    @given(secret=secrets)
    def test_substituted_directory_leaves_the_program_as_cd(self, secret: str) -> None:
        assert find_program(f'cd $(echo {secret}) && git') == 'cd'

    @given(command=st.text())
    def test_any_command_gives_a_plain_name_or_nothing(self, command: str) -> None:
        program = find_program(command)

        assert program is None or not set(program).intersection(' =/$`\'"')

    @pytest.mark.parametrize(
        'command', [pytest.param(None, id='missing'), pytest.param(['git'], id='list')]
    )
    def test_input_that_is_not_text_has_no_program(self, command: object) -> None:
        assert find_program(command) is None


class TestFindFilePath:
    names = st.from_regex(r'[a-z][a-z0-9_]{0,8}', fullmatch=True)

    @given(parts=st.lists(names, min_size=1, max_size=4))
    def test_file_inside_the_repository_is_relative_to_it(self, parts: list[str]) -> None:
        relative = '/'.join(parts)

        assert find_file_path(f'{REPOSITORY}/{relative}', REPOSITORY) == relative

    @given(parts=st.lists(names, min_size=1, max_size=4), worktree=names)
    def test_file_of_a_worktree_is_relative_to_it(self, parts: list[str], worktree: str) -> None:
        relative = '/'.join(parts)
        file_path = f'{REPOSITORY}/.claude/worktrees/{worktree}/{relative}'

        assert find_file_path(file_path, REPOSITORY) == relative

    @pytest.mark.parametrize(
        'file_path',
        [
            pytest.param('/etc/passwd', id='outside'),
            pytest.param('/work/app-other/a.py', id='sibling-with-prefix'),
            pytest.param('/work/app/../secret.txt', id='climbs-out'),
            pytest.param('/work/app', id='repository-itself'),
            pytest.param('src/a.py', id='relative'),
            pytest.param(None, id='missing'),
            pytest.param('/work/app/.claude/worktrees/agent-1', id='worktree-folder'),
            pytest.param('/work/other/.claude/worktrees/agent-1/a.py', id='outside-worktree'),
        ],
    )
    def test_path_that_names_no_repository_file_is_left_out(self, file_path: object) -> None:
        assert find_file_path(file_path, REPOSITORY) is None

    @pytest.mark.parametrize(
        'file_path',
        [
            pytest.param('/work/app/a\nsecret', id='line-break'),
            pytest.param('/work/app/a\tsecret', id='tab'),
            pytest.param('/work/app/a\x00secret', id='null'),
            pytest.param(f'/work/app/{"a" * 256}', id='long-part'),
            pytest.param(f'/work/app{"/abcdefg" * 127}', id='long-path'),
        ],
    )
    def test_path_that_could_hold_contents_is_left_out(self, file_path: str) -> None:
        assert find_file_path(file_path, REPOSITORY) is None

    def test_longest_part_is_kept(self) -> None:
        assert find_file_path(f'{REPOSITORY}/{"a" * 255}', REPOSITORY) == 'a' * 255


class TestNameBound:
    @pytest.mark.parametrize(
        ('length', 'is_kept'),
        [pytest.param(64, True, id='at-limit'), pytest.param(65, False, id='over-limit')],
    )
    def test_program_and_skill_are_bounded(self, length: int, is_kept: bool) -> None:
        name = 'a' * length
        kept = name if is_kept else None

        assert (find_program(name), find_skill(name)) == (kept, kept)
