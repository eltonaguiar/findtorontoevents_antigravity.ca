"""Unit tests for tools/workflow_catalog.py.

The loader exists to remove four independent full parses of the workflow
directory, so its own correctness is what makes that safe. These tests pin the
three properties the refactor depends on:

  * one parse per instance, no matter how many callers ask;
  * the parse is per INSTANCE, not global — a test that writes a workflow file
    can build a fresh catalogue and see its change (this is the hazard the
    module-level lru_cache in #2176 accepts, and this module must not);
  * callers cannot mutate shared state by editing a returned dict.
"""
from __future__ import annotations

import textwrap

import pytest

from tools import workflow_catalog as wc


def _write(directory, name: str, body: str) -> None:
    (directory / name).write_text(textwrap.dedent(body), encoding="utf-8")


VALID = """\
    name: one
    on: push
    jobs:
      a:
        runs-on: ubuntu-latest
        steps:
          - uses: actions/checkout@v7
    """


@pytest.fixture()
def tmp_workflows(tmp_path):
    _write(tmp_path, "alpha.yml", VALID)
    _write(tmp_path, "beta.yaml", "name: two\non: push\n")
    return tmp_path


def test_reads_yml_and_yaml_in_case_insensitive_order(tmp_workflows):
    catalog = wc.load_catalog(tmp_workflows)
    assert len(catalog) == 2
    assert catalog.names() == ["alpha.yml", "beta.yaml"]
    assert "alpha.yml" in catalog
    assert "missing.yml" not in catalog


def test_text_is_available_without_parsing(tmp_workflows):
    catalog = wc.load_catalog(tmp_workflows)
    assert "actions/checkout@v7" in catalog.text("alpha.yml")
    assert set(catalog.texts()) == {"alpha.yml", "beta.yaml"}


def test_documents_parses_each_file_once_per_instance(tmp_workflows, monkeypatch):
    calls = []
    real = wc.yaml.safe_load
    monkeypatch.setattr(wc.yaml, "safe_load", lambda text: (calls.append(1), real(text))[1])
    catalog = wc.load_catalog(tmp_workflows)
    first = catalog.documents()
    second = catalog.documents()
    assert len(calls) == 2, f"expected one parse per file, got {len(calls)}"
    assert first == second
    assert catalog.document("alpha.yml")["name"] == "one"


def test_a_fresh_catalogue_sees_a_written_file(tmp_workflows):
    catalog = wc.load_catalog(tmp_workflows)
    assert "gamma.yml" not in catalog
    _write(tmp_workflows, "gamma.yml", VALID.replace("one", "three"))
    # The old instance keeps its snapshot: that is the point of instance scope.
    assert "gamma.yml" not in catalog
    # A new one sees it, without touching anyone else's cache.
    assert "gamma.yml" in catalog.fresh()


def test_callers_cannot_mutate_the_cached_view(tmp_workflows):
    catalog = wc.load_catalog(tmp_workflows)
    snapshot = catalog.documents()
    snapshot["alpha.yml"]["name"] = "hijacked"
    snapshot["injected.yml"] = {}
    assert catalog.document("alpha.yml")["name"] == "one"
    assert "injected.yml" not in catalog.documents()
    texts = catalog.texts()
    texts["alpha.yml"] = "overwritten"
    assert "actions/checkout@v7" in catalog.text("alpha.yml")


def test_mappings_skips_files_that_are_not_mappings(tmp_workflows):
    _write(tmp_workflows, "list.yml", "- just\n- a list\n")
    catalog = wc.load_catalog(tmp_workflows)
    assert "list.yml" not in catalog.mappings()
    assert "alpha.yml" in catalog.mappings()


def test_missing_directory_is_a_loud_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        wc.load_catalog(tmp_path / "nope")


def test_the_real_directory_is_loaded_and_large():
    catalog = wc.load_catalog()
    assert len(catalog) > 300, f"expected the full workflow set, found {len(catalog)}"
    # Every file must parse; a YAML error here would otherwise surface as a
    # confusing failure inside whichever check happened to parse it first.
    for name, doc in catalog.documents().items():
        assert doc is None or isinstance(doc, (dict, list)), f"{name} parsed to {type(doc)}"
