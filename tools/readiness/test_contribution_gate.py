"""Negative witnesses for mandatory CI aggregation."""

import pytest

from tools.readiness.contribution_gate import evaluate


@pytest.mark.parametrize(
    ("scope", "outcomes"),
    [
        ("docs", dict(metadata="success", runtime="skipped", chromium="skipped", webkit="skipped")),
        ("ui", dict(metadata="success", runtime="skipped", chromium="success", webkit="success")),
        ("runtime", dict(metadata="success", runtime="success", chromium="success", webkit="success")),
    ],
)
def test_only_expected_results_pass(scope, outcomes):
    assert evaluate(scope, outcomes)
    for name, value in outcomes.items():
        for wrong in {"failure", "cancelled", "missing", "success", "skipped"} - {value}:
            assert not evaluate(scope, {**outcomes, name: wrong})
    assert not evaluate(scope, {key: value for key, value in outcomes.items() if key != "metadata"})
    assert not evaluate(scope, {**outcomes, "unexpected": "success"})


def test_unknown_scope_fails():
    assert not evaluate("unknown", dict(metadata="success", runtime="success", chromium="success", webkit="success"))
