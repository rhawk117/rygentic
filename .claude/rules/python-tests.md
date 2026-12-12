---
paths:
  - '**/tests/**/*.py'
  - '**/test_*.py'
  - '**/conftest.py'
---

# Python tests

These rules add to the Python rules, which still apply in full.

## Shape

- Test behavior, not the current code. Arrangement lives in fixtures, never in the test body, so the code under test can change without rewriting the test.
- Fixtures are module-level functions, never methods on a test class. Pytest 10 removes class-scoped and wider fixtures written as `self` methods, so no fixture is built on that form. A fixture lives in the test module that uses it, and in the nearest `conftest.py` when several modules do.
- A fixture's name says what it provides, so one module can hold several (`format_handler` and `diagnose_handler`, not two fixtures named `handler`). When a module holds so many that it is unclear which tests use which, split it as described under Tiers.
- A value that only the tests of one class read sits as an immutable class attribute; one that a fixture reads is a module-level constant. The situation computed from it (collaborators, a harness) is a fixture. Parametrize cases live in cases functions (see Scenarios).
- Bundle collaborators into a frozen dataclass fixture. Use `@pytest.mark.usefixtures` for fixtures the body never references.
- Fake repositories over mocks. `monkeypatch` is a last resort for process state the code reads directly; inject the value instead, since `monkeypatch.chdir()` means the code should take a root path.
- No side effects, no races, no inline imports of the code under test.
- Builders, harnesses, suites and fakes are helper files in the narrowest directory of the package's `tests/` that covers every test using them. A `conftest.py` holds fixtures only.

## Tiers

- Each package owns its tests, in `packages/<package>/tests/<marker>/`, where the marker is `unit`, `integration` or `smoke`. There is no root `tests/`.
- Below the marker directory, the layout mirrors the package source: `src/<package>/main.py` is tested by `tests/unit/test_main.py`. When that file gets too big, it becomes a directory named after the module, `tests/unit/main/test_*.py`. Never group by module above the marker (`tests/main/unit/`).
- The marker directory sets the tier. The root `conftest.py` marks each test from it, and a test module outside a marker directory fails collection. Never write a tier mark by hand.
- `unit` tests use fakes and memory. `integration` tests touch SQLite (file or in-memory), real git, a child process or the filesystem. `smoke` tests run an entry-point concept through real resources (`open_state`).

## Helpers

- A repeated act-and-assert becomes a helper method on the class, named for the outcome it proves, so each test body reads as one scenario and one expectation.
- A helper takes the scenario and the harness as arguments; building collaborators stays in fixtures or in a module-level factory the fixtures share.
- A helper that only acts is named for what it returns and leaves the assert to the test (`find_storage_issue` below).

```python
@dataclass(slots=True, kw_only=True, frozen=True)
class UploadHarness:
    storage: MemoryUploadStorage
    service: UploadService


def create_harness(storage: MemoryUploadStorage) -> UploadHarness:
    return UploadHarness(storage=storage, service=UploadService(storage=storage))


def invalid_upload_cases() -> pytest.MarkDecorator:
    empty = Upload(filename='blank.png', size=0)
    oversized = Upload(filename='scan.png', size=20_000_000)
    return pytest.mark.parametrize(
        'upload',
        [pytest.param(empty, id='empty'), pytest.param(oversized, id='oversized')],
    )


PHOTO = Upload(filename='photo.png', size=2_048)


@pytest.fixture
def harness() -> UploadHarness:
    return create_harness(MemoryUploadStorage())


@pytest.fixture
def stocked_harness() -> UploadHarness:
    stocked = MemoryUploadStorage(uploads={PHOTO.filename: PHOTO})
    return create_harness(stocked)


class TestStoreUpload:
    def assert_rejected_without_change(self, harness: UploadHarness, upload: Upload) -> None:
        stored_before = len(harness.storage)
        with pytest.raises(VaultError):
            harness.service.store(upload)
        assert len(harness.storage) == stored_before

    @invalid_upload_cases()
    def test_invalid_upload_is_rejected(self, harness: UploadHarness, upload: Upload) -> None:
        self.assert_rejected_without_change(harness, upload)

    def test_duplicate_upload_is_rejected(self, stocked_harness: UploadHarness) -> None:
        self.assert_rejected_without_change(stocked_harness, PHOTO)
```

## Scenarios

- Test classes never inherit from each other, with one exception: a suite. To run the same tests over several inputs, parametrize over scenarios.
- A contract that several tiers or implementations share is one suite class in a helper file. Its name does not start with `Test`, so pytest does not collect it, and it nests the `Test*` groups. Each tier module holds a bare subclass of the suite. Each tier `conftest.py` defines only the suite's fixtures (`harness`, plus `open_harness` when the suite holds a property, see "Hypothesis first"), and every other fixture is defined once, in `tests/conftest.py`. Any other inheritance between test classes stays banned.
- Every parametrize set lives in a module-level `<subject>_<kind>_cases()` function that builds its cases and returns the `pytest.mark.parametrize` decorator. When the cases derive from options the class holds, the function takes them as an argument (`@upload_policy_size_boundary_cases(options)`), so the coupling is visible.
- A case with more than one value is a Scenario class: a frozen dataclass with a `name`, the case's inputs and expected outcome, a `marks` tuple, and a `param` property returning `pytest.param(self, id=self.name, marks=self.marks)`. A single-value case stays a plain `pytest.param`.
- Annotate `param` as `ParameterSet`, imported from `_pytest.mark` under `TYPE_CHECKING`; pytest exposes no public name for it.

```python
@dataclass(slots=True, kw_only=True, frozen=True)
class SizeBoundary:
    name: str
    upload: Upload
    issue_type: type[object]
    marks: tuple[pytest.MarkDecorator, ...] = ()

    @property
    def param(self) -> ParameterSet:
        return pytest.param(self, id=self.name, marks=self.marks)


def upload_policy_size_boundary_cases(options: UploadOptions) -> pytest.MarkDecorator:
    empty = SizeBoundary(
        name='empty',
        upload=Upload(filename='blank.png', size=0),
        issue_type=EmptyUploadError,
    )
    at_limit = SizeBoundary(
        name='at-limit',
        upload=Upload(filename='scan.png', size=options.max_bytes),
        issue_type=NoneType,
    )
    one_over_limit = SizeBoundary(
        name='one-over-limit',
        upload=Upload(filename='scan.png', size=options.max_bytes + 1),
        issue_type=UploadTooLargeError,
    )
    return pytest.mark.parametrize('boundary', [empty.param, at_limit.param, one_over_limit.param])
```

## Hypothesis first

- Start from a property. Ask what holds for every valid input (a round trip, an invariant, an ordering, agreement with a simpler model, "always rejected") and write it with `@given`. Use `pytest.param` only for the two cases below, and a single hand-picked input only when the test drives a slow or external resource.
- Strategies sit as class attributes beside the test, or at module level when several tests share them, built from the domain types with `st.builds`. Build valid values with `map` and `builds` before reaching for `filter` or `assume`.
- Several `pytest.param` cases with the same assertion and no named boundary are one property: replace them with a strategy.
- A claim about every member of a named finite set (a production collection such as `DECLARATIONS`) uses a cases function with one `pytest.param(member, id=member.name)` per member. `@given` stays for open input spaces.
- Cases functions for named boundaries a reader should see by name (`empty`, `at-limit`, `one-over-limit`), never for sampling an input space by hand.
- `@given` tests take no function-scoped fixtures: Hypothesis reuses them across examples and fails its `function_scoped_fixture` health check. Build per-example state in a helper method instead.
- `@given` is allowed in every tier, suites included. An integration property opens a fresh backend per example, from `tmp_path_factory` or a helper context manager.
- A property inside a suite takes a session-scoped `open_harness` fixture. Each tier `conftest.py` defines it beside `harness`, which is built from it. The test carries `@settings(suppress_health_check=[HealthCheck.differing_executors])` on that test alone, because the same method runs once per tier.
- No other test sets `settings` or `max_examples`. The root profiles stay.

```python
class TestUploadPolicy:
    options = UploadOptions(max_bytes=100)
    allowed_uploads = st.builds(
        Upload,
        filename=st.sampled_from(('photo.png', 'scan.jpg')),
        size=st.integers(min_value=1, max_value=100),
    )
    oversized_uploads = st.builds(
        Upload,
        filename=st.just('scan.png'),
        size=st.integers(min_value=101),
    )

    def find_storage_issue(self, upload: Upload) -> VaultError | None:
        return UploadPolicy(upload=upload, options=self.options).get_storage_issues()

    @pytest.mark.regression
    @given(upload=allowed_uploads)
    @example(upload=Upload(filename='scan.PNG', size=50)).via('upper-case suffix was rejected')
    def test_allowed_upload_has_no_issue(self, upload: Upload) -> None:
        assert not self.find_storage_issue(upload)

    @given(upload=oversized_uploads)
    def test_upload_over_the_limit_is_too_large(self, upload: Upload) -> None:
        assert isinstance(self.find_storage_issue(upload), UploadTooLargeError)

    @upload_policy_size_boundary_cases(options)
    def test_size_boundary(self, boundary: SizeBoundary) -> None:
        assert type(self.find_storage_issue(boundary.upload)) is boundary.issue_type
```

## Regressions

- `@pytest.mark.regression` means one thing: this behavior was broken once and has been fixed. Never put it on a test for new behavior, an edge case you thought of, or a bug you only imagined.
- Every bug fix adds one. Run the test against the broken code first and see it fail; a test that passes there does not pin the bug.
- Pin the failing input with `@example(...).via('<what went wrong>')` on the property that covers it, and mark that test. When no property covers it, write the property first.
- When the bug needs a real resource and no property fits, mark a plain test that recreates the condition that triggered it.
- Mark the single test function, never a class, a module or a whole cases function. In a parametrized set, the mark goes on the one case: `pytest.param(..., marks=pytest.mark.regression)`.
- Name the test for the correct behavior, not for the bug. A regression test is never deleted or loosened to make a change pass.

## Markers

- Custom markers are registered and unknown ones fail collection:

```toml
[tool.pytest]
strict_markers = true
markers = [
    'regression: pins a case that once broke',
    'integration: touches a real backend',
]
```

## Functions

- A module-level test function is right only for a pure function tested through its parameters or `@given` alone: no fixtures, no scenarios, no helpers.
- Once a test needs any of those, it moves into a class, as `TestStoreUpload` above does.

```python
@given(upload=st.builds(Upload))
def test_description_starts_with_the_filename(upload: Upload) -> None:
    assert describe_upload(upload).startswith(upload.filename)
```
