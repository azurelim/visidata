# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Quick reference for VisiData development. For detailed coding patterns, conventions, and best practices, see **[dev/STYLE.md](dev/STYLE.md)**.

`CLAUDE.md` and `AGENTS.md` are complementary: use this file for primary contributor workflow and architecture context, and use `AGENTS.md` for concise agent-oriented repository guidance.

## Important Note About AI Usage

VisiData (created in 2016) is 99% written by humans and is NOT a vibe-coded AI project.  This file is meant to allow AI-assisted development of features and bugfixes.  **All code must be reviewed and approved and tested by a human before being merged into the codebase or submitted as a PR.**

## Repository Structure

```
visidata/
├── visidata/              # Main package
│   ├── *.py              # Core modules (sheet.py, column.py, etc.)
│   ├── features/         # Auto-loaded feature plugins
│   ├── loaders/          # File format loaders
│   ├── apps/             # Standalone applications (vdsql, vgit, galcon)
│   └── experimental/     # Experimental features (load/install with 'import visidata.experimental.foo')
├── tests/                # Golden replay tests (.vd/.vdj/.vdx) + tests/golden/
├── visidata/tests/       # Python unit tests (pytest)
├── docs/                 # User documentation
└── dev/                  # Development utilities and docs
```

## Architecture

Reading a single file will not tell you what a class can do.  Three mechanisms spread
behavior across the whole package:

### 1. The `vd` singleton

`visidata/__init__.py` creates one global `vd = VisiData()` before importing anything
else, then imports core modules in an explicit, order-sensitive list (`core_imports`).
A new core module must be added to that list; `loaders/`, `features/`, and `themes/`
are auto-imported afterwards by `vd.importSubmodules()`.  The import is wrapped in
`vd.importModule()` so that every command and option records which module defined it
(used by the help system).

`vd.finalInit()` runs deferred member initialization registered via `VisiData.init()`.

### 2. `Extensible` -- classes are assembled from many files

`visidata/extensible.py` is the heart of the codebase.  `BaseSheet`, `Column`,
`VisiData`, and friends all inherit `Extensible`, which lets any file graft onto them:

| Decorator | Effect |
|---|---|
| `@Sheet.api` / `@VisiData.api` | attach a method to the class from another file |
| `@Cls.class_api` | same, for classmethods (must be listed *before* `@classmethod`) |
| `@Cls.before` / `@Cls.after` / `@Cls.around` | wrap an existing method (`around` receives the original as arg 2) |
| `@Cls.property` / `.lazy_property` / `.cached_property` | computed attributes; `cached_property` is cleared by `vd.clearCaches()` |
| `Cls.init(name, fn, copy=)` | prepend `self.<name> = fn()` to `__init__`, with `__copy__` support |

**Consequence:** to find a method, grep for its name across the package -- do not open
the class's defining file and expect to find it.  Conversely, when adding behavior,
put it in the topical file (`features/`, `loaders/`) and graft it on; do not edit core
files.

### 3. Commands are execstrings, not functions

```python
Sheet.addCommand('gEnter', 'dive-selected', 'openRows(selectedRows)', 'help')
```

The third argument is Python source compiled and `exec`'d at command time
(`BaseSheet.execCommand2`) with:

- **globals** = `vd.getGlobals()` -- the dict that `vd.addGlobals(...)` writes into
- **locals** = `LazyChainMap(vd, sheet)` -- so bare `cursorRow`, `selectedRows`,
  `options` resolve to sheet/vd attributes

That is why new classes and helpers must be published with `vd.addGlobals(MySheet=MySheet)`
to be reachable from execstrs and from user expressions.

Gotchas that follow from `exec`: a command may call `input*()` only once, and an
execstr must not reference exec-locals inside a list-comprehension filter (breaks on
Python < 3.12) -- extract those into a `@Sheet.api` method.

### 4. Cmdlog and replay

Every executed command is appended to the cmdlog (`visidata/cmdlog.py`) as a row of
`sheet, col, row, longname, input, keystrokes, comment`.  This one mechanism backs
user-facing macros and session save/restore **and** the entire golden test suite --
tests are cmdlogs replayed in `--batch` mode.  Changing command names or their
cursor-context semantics therefore breaks recorded tests and user macros.

### Core classes

- `BaseSheet` -- minimal sheet functionality
- `TableSheet` -- sheet with columns and rows (most common); `Sheet` is an alias kept for
  backward compatibility and used widely internally
- `SequenceSheet` -- TableSheet whose loader derives columns from a header row
- `Column` -> `WritableColumn` -> `AttrColumn` / `ItemColumn` / `SettableColumn`
  (`ColumnItem` is deprecated -- use `ItemColumn`)

Options resolve instance -> class -> global -> default; see [dev/OPTIONS.md](dev/OPTIONS.md).

## Development Workflow

1. Add `.py` file to `visidata/features/` (or `visidata/loaders/` for a new format)
2. Run `vd` and test interactively
3. Iterate and refine
4. Document with docstrings and comments

Loaders define `vd.open_<ext>(p)`; everything else is a feature.  All `.py` files in
`visidata/features/` are **automatically imported** at startup, so each must be
self-contained and cheap to import (startup time is regression-tested at 400ms).

### Running from a checkout

`python3 -m visidata` is the canonical invocation and works from an uninstalled
checkout; test scripts use it via `$VD`.  For interactive work, `make install-dev`
(editable install) puts `vd` on PATH.

### Example Feature Structure

```python
from visidata import vd, BaseSheet, Sheet, Column

# rowdef: description of what a row represents
class MySheet(Sheet):
    'Brief description'
    rowtype = 'items'
    columns = [
        Column('name', getter=lambda c,r: r.attribute),
    ]

    def iterload(self):
        yield from ...

BaseSheet.addCommand('', 'my-command', 'code', 'help')

vd.addMenuItems('''
    Menu > Submenu > Item Name > my-command
''')

vd.addGlobals(MySheet=MySheet)  # keyword args, not dict
```

See `visidata/features/pypkg.py` for a complete worked example.

## Testing

Full details in **[dev/TESTING.md](dev/TESTING.md)**.  There are two systems, and the
golden replay tests -- not pytest -- are the primary suite.

```bash
make test                       # everything: dev/test-all.sh runs all tests/test-*.sh
make check                      # ruff + pyright

dev/test.sh                     # all golden tests, parallel batches (~5s)
dev/test.sh issue655            # ONE golden test (bare name, no path/extension)
dev/test.sh -d foo              # debug: abort on first error, show diffs
dev/test.sh -j 4                # control parallelism
dev/run-tests-individually.sh   # one process per test; use to chase cross-test contamination

pytest visidata/tests/                                    # all unit tests
pytest visidata/tests/test_commands.py                    # one file
pytest visidata/tests/test_commands.py::test_baseCommands # one test
```

Golden tests live in `tests/*.vd*`; each is replayed in batch mode and its output
diffed against `tests/golden/`.  Write new ones as `.vdx` (one command per line).
Generate the golden file with
`$VD --play tests/mytest.vdx --batch --output tests/golden/mytest.tsv` after
`source tests/testenv.sh`, review it, then confirm with `dev/test.sh mytest`.

Filename suffixes control the harness: `-nosave` (no golden comparison; required for
graph/canvas tests since the pixel buffer is empty in batch mode), `-broken` and
`-manual` (skipped), `-perf` (separate runner), `-flaky` (failures non-fatal),
`-311`/`-n311` (Python-version gated).

Use pytest only for pure-function unit tests.  Any VisiData module may also define
`def test_*(vd)` functions, which `test_features.py` auto-discovers.

For bug fixes: write the test first, verify it FAILS, then fix and verify it passes.
Never fetch from the network in a test.

## Make Targets

- `make test` — run all tests
- `make check` — ruff linter and pyright type checker
- `make install-dev` — editable install with dev dependencies
- `make help` — list all targets

## Documentation

For comprehensive development documentation, see the `dev/` directory:

### [dev/STYLE.md](dev/STYLE.md) - Coding Style and Patterns
Use this when writing code, creating features, or defining sheets and columns.
- Naming conventions (camelCaps, under_score, etc.)
- Feature file structure and patterns
- Sheet and Column class patterns
- Command and menu integration
- API decorators
- Error-message rules (lowercase, no trailing period, backticked values)
- 7-bit ASCII rule for comments, docstrings, and help strings
- pyright remedy order for `make check`

### [dev/TESTING.md](dev/TESTING.md) - Test Framework
Use this when adding or debugging tests.
- Golden replay tests vs pytest, and when to use each
- `.vd` / `.vdj` / `.vdx` formats and useful vdx commands
- Batch replay internals and filename-suffix conventions
- Test environment variables (`tests/testenv.sh`)

### [dev/GIT.md](dev/GIT.md) - Version Control Practices
Use this when making commits or preparing pull requests.
- Commit message format and conventions
- Issue tracking in code
- Branch and merge workflow (PRs target `develop`, not `stable`)
- **This fork:** commit to `david`; `develop` only mirrors upstream
- Patch-safe commit marking

### [dev/DOCS.md](dev/DOCS.md) - Documentation Writing
Use this when writing user-facing documentation, help text, or in-app guides.
- VisiData's markdown syntax
- Display attribute syntax (colors, clickable links)
- Option and command reference format
- Technical writing guidelines

### [dev/SECURITY.md](dev/SECURITY.md) - Handling a Security Report
Use this when a vulnerability is reported privately, or a fix must stay embargoed.
- Intake and reporter communication
- `sec/<slug>` branches, never pushed before release
- Drafts under `.meta/security/`, advisory and CVE, release ordering

### [dev/PERFORMANCE.md](dev/PERFORMANCE.md) - Performance Analysis
Use this when investigating or optimizing performance issues.
- Finding reproducible performance issues
- Profiling techniques and tools
- Analyzing profiling results
- Optimization workflow

### [dev/OPTIONS.md](dev/OPTIONS.md) - Options System
Use this when working with options, adding new options, or understanding how configuration resolves.
- Resolution chain (instance → class → global → default)
- How sheets and paths participate in options
- Setting and reading options at different levels

`dev/checklists/` has step-by-step checklists for recurring tasks: `add-command.md`,
`add-aggregator.md`, `feature.md`, `release.md`, `manual-tests.md`.

## Updating Documentation

When making **user-facing changes** (new commands, changed behavior, new options, new/changed loaders, UI changes), check [docs/README.md](docs/README.md) to identify which documentation files need to be updated.
