"""Guard against the QA snapshot workflow reverting source files.

2026-11-22: the QA Market Validation job rewrote
``tools/audit2_forward_summary.py`` back to its pre-#1048 content (deleting
``merge_gate``) and committed it as
``chore(qa): market validation snapshot [skip ci]``, which re-broke CI
collection on main. The cause was ``git reset --soft FETCH_HEAD`` in its retry
loop: ``--soft`` only moves HEAD, so a depth-1 checkout's stale index is what
``git commit`` publishes -- every file as of when the run started.
"""
import pathlib

WF = (pathlib.Path(__file__).resolve().parent.parent
      / ".github/workflows/qa-market-validation.yml")


def test_qa_workflow_does_not_use_a_soft_reset():
    text = WF.read_text()
    assert "git reset --soft" not in text, (
        "a soft reset keeps the shallow checkout's stale index, so the next "
        "commit silently reverts every file that changed on main since the run "
        "started; use `git reset FETCH_HEAD` (mixed) instead"
    )


def test_qa_workflow_stages_only_its_own_artifact():
    text = WF.read_text()
    assert "git add -A" not in text and "git add ." not in text, (
        "the artifact job must never stage the whole tree"
    )
    # 2026-12-06: the commit step now delegates to safe_commit_push.sh and names
    # the artifact as the helper's pathspec argument instead of writing
    # `git add "$A"` inline. The invariant is unchanged — exactly one path is
    # staged, by name — so assert the invariant rather than the old spelling,
    # which was failing on main and blocking every PR's CI.
    assert "safe_commit_push.sh" in text, (
        "the artifact must be committed through safe_commit_push.sh"
    )
    helper_call = text.split("safe_commit_push.sh", 1)[1]
    assert '"$A"' in helper_call, (
        "safe_commit_push.sh must be given the artifact path explicitly; "
        "staging is only scoped if the artifact is named"
    )
    # The helper stages its pathspec arguments one by one and never the tree.
    helper = (WF.parent.parent / "scripts/safe_commit_push.sh").read_text()
    assert "git add -A" not in helper and "git add ." not in helper, (
        "safe_commit_push.sh must stage only the paths it is given"
    )
