"""Fail-closed evaluation of explicitly declared Contribution job outcomes."""

SCOPES = {
    "docs": {"metadata"},
    "ui": {"metadata", "chromium", "webkit"},
    "runtime": {"metadata", "runtime", "chromium", "webkit"},
}
JOBS = frozenset().union(*SCOPES.values())


def evaluate(scope, outcomes):
    """Accept only successful required jobs and explicitly inapplicable skips."""
    required = SCOPES.get(scope)
    if required is None or set(outcomes) != JOBS:
        return False
    return all(
        outcomes[name] == ("success" if name in required else "skipped")
        for name in JOBS
    )
