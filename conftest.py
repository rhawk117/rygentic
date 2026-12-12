import os
import tomllib
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import pytest
from hypothesis import settings


def configure_hypothesis() -> None:
    settings.register_profile('dev', max_examples=50, print_blob=True)
    settings.register_profile('ci', parent=settings.get_profile('ci'), max_examples=300)
    settings.register_profile('thorough', parent=settings.get_profile('ci'), max_examples=1000)

    default_profile = 'ci' if os.getenv('CI') == 'true' else 'dev'
    hypothesis_profile = os.getenv('HYPOTHESIS_PROFILE', default_profile)
    settings.load_profile(hypothesis_profile)


configure_hypothesis()


TIER_NAMES = frozenset({'unit', 'integration', 'smoke'})


def get_package_test_parts(root: Path, path: Path) -> tuple[str, ...]:
    packages = root.joinpath('packages')
    if not path.is_relative_to(packages):
        return ()

    _, directory, *parts = path.relative_to(packages).parts
    return tuple(parts) if directory == 'tests' else ()


def has_tier_directory(parts: tuple[str, ...]) -> bool:
    return len(parts) > 1 and parts[0] in TIER_NAMES


def is_test_module(config: pytest.Config, file_path: Path) -> bool:
    return file_path.suffix == '.py' and any(
        fnmatch(file_path.name, pattern) for pattern in config.getini('python_files')
    )


def pytest_collect_file(file_path: Path, parent: pytest.Collector) -> None:
    if not is_test_module(parent.config, file_path):
        return

    parts = get_package_test_parts(parent.config.rootpath, file_path)
    if not parts or has_tier_directory(parts):
        return

    tiers = ', '.join(sorted(TIER_NAMES))
    message = (
        f'{file_path} is not under packages/<package>/tests/<tier>/, '
        f'where the tier is one of the directories {tiers}'
    )
    raise pytest.UsageError(message)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        parts = get_package_test_parts(config.rootpath, item.path)
        if has_tier_directory(parts):
            item.add_marker(parts[0])


@pytest.fixture
def anyio_backend() -> str:
    return 'asyncio'


@pytest.fixture
def isolated_workdir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path.joinpath('home')
    home.mkdir()

    isolated_environment: dict[str, str] = dict.fromkeys(('HOME', 'USERPROFILE'), str(home))
    isolated_environment.update({
        'XDG_CONFIG_HOME': str(home.joinpath('.config')),
        'XDG_CACHE_HOME': str(home.joinpath('.cache')),
        'XDG_DATA_HOME': str(home.joinpath('.local', 'share')),
    })

    for env_var, value in isolated_environment.items():
        monkeypatch.setenv(env_var, value)

    return home


@pytest.fixture
def repository_root() -> Path:
    return Path(__file__).parent.resolve()


@pytest.fixture
def pyproject_file(repository_root: Path) -> dict[str, Any]:
    contents = repository_root.joinpath('pyproject.toml').read_text('utf-8')
    return tomllib.loads(contents)
