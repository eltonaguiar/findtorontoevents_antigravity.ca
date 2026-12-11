"""workflow_catalog.py — parse every GitHub workflow once per process.

Why this exists
---------------
Four test modules independently glob `.github/workflows` and `yaml.safe_load`
every file: test_action_pin_baseline, test_concurrency_queue_policy,
test_workflow_git_pull_timeout and test_workflow_lint_gate. Measured on
2026-12-11, one full parse is ~1.0 s on this repo (~425 files), so those four
modules paid it four times in every pytest process — and
test_concurrency_queue_policy paid it once more per shared concurrency group,
because it re-read the catalogue inside its loop.

That is pure, repeated waste. PR #2176 cached the parse for one module with
`functools.lru_cache`; this module replaces that per-module trick with one
explicit object the whole test session can share.

Design: an explicit cache OBJECT, not module-global state
--------------------------------------------------------
Mercury's review warned that a process-global cache can hide a fixture edit,
and that warning is right. So:

  * the catalogue is an instance, created once by the `workflow_catalog`
    fixture in tests/conftest.py and handed to tests that need it;
  * `texts()` is read from disk at construction; `documents()` parses lazily,
    on first use, and never again for that instance;
  * anything that needs to see a changed tree builds a NEW catalogue
    (`load_catalog()` / `catalog.fresh()` / `WorkflowCatalog.from_directory(tmp)`)
    instead of clearing someone else's cache;
  * returned dicts are copies, so a test that mutates what it got cannot change
    what the next test sees.

Nothing here is imported by production code; it exists for the test suite. It is
kept under tools/ rather than tests/ so the measuring and shard tooling can use
the same discovery rules.

Usage
-----
    from tools.workflow_catalog import load_catalog

    catalog = load_catalog()
    for name in catalog.names():
        doc = catalog.document(name)          # parsed YAML, or None
        text = catalog.text(name)             # raw text, for line-level checks
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_DIR = REPO_ROOT / ".github" / "workflows"


class WorkflowCatalog:
    """One workflow directory, read once.

    `names()` / `texts()` / `text(name)` are served from memory. `documents()`
    parses every file exactly once on first call and caches the result for the
    lifetime of this instance.
    """

    def __init__(self, directory: Path, paths: Sequence[Path]) -> None:
        self.directory = Path(directory)
        self._paths: Dict[str, Path] = {}
        self._text: Dict[str, str] = {}
        for path in paths:
            self._paths[path.name] = path
            self._text[path.name] = path.read_text(encoding="utf-8", errors="replace")
        self._documents: Optional[Dict[str, object]] = None

    # -- construction ------------------------------------------------------ #

    @classmethod
    def from_directory(cls, directory: Path | str | None = None) -> "WorkflowCatalog":
        """Read `directory` (default: .github/workflows) fresh from disk."""
        base = Path(directory) if directory is not None else WORKFLOW_DIR
        if not base.exists():
            raise FileNotFoundError(f"no workflow directory at {base}")
        paths = sorted(
            list(base.glob("*.yml")) + list(base.glob("*.yaml")),
            key=lambda p: p.name.lower(),
        )
        return cls(base, paths)

    def fresh(self) -> "WorkflowCatalog":
        """A new catalogue over the same directory, re-read from disk.

        This is the escape hatch for a test that writes a workflow file: build
        a fresh catalogue rather than clearing a shared cache and hoping no
        other test is mid-assertion.
        """
        return WorkflowCatalog.from_directory(self.directory)

    # -- read access ------------------------------------------------------- #

    def __len__(self) -> int:
        return len(self._paths)

    def __iter__(self) -> Iterator[str]:
        return iter(self.names())

    def __contains__(self, name: object) -> bool:
        return name in self._paths

    def names(self) -> List[str]:
        """File names in case-insensitive sort order (the order every caller used)."""
        return list(self._paths)

    def path(self, name: str) -> Path:
        return self._paths[name]

    def text(self, name: str) -> str:
        return self._text[name]

    def texts(self) -> Dict[str, str]:
        """All file texts, as a copy — mutating the result cannot poison the cache."""
        return dict(self._text)

    def _ensure_parsed(self) -> Dict[str, object]:
        if self._documents is None:
            parsed: Dict[str, object] = {}
            for name, text in self._text.items():
                parsed[name] = yaml.safe_load(text)
            self._documents = parsed
        return self._documents

    def document(self, name: str) -> object:
        """Parsed YAML for one file (None when PyYAML returns None).

        Deep-copied: a shallow copy would still hand out the cached nested
        dicts, and one test mutating what it received would change what the next
        test sees. The unit test for this caught exactly that on 2026-12-11.
        """
        return copy.deepcopy(self._ensure_parsed()[name])

    def documents(self) -> Dict[str, object]:
        """Parsed YAML for every file, parsed once per instance and deep-copied out."""
        return copy.deepcopy(self._ensure_parsed())

    def mappings(self) -> Dict[str, dict]:
        """Only the files that parse to a mapping — what most checks iterate."""
        return {name: doc for name, doc in self.documents().items() if isinstance(doc, dict)}


def load_catalog(directory: Path | str | None = None) -> WorkflowCatalog:
    """Convenience constructor used by the `workflow_catalog` fixture."""
    return WorkflowCatalog.from_directory(directory)
