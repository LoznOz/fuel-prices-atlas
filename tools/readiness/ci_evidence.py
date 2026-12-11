"""Write a small public development receipt. Never export native fixture state."""

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import subprocess


SHA = re.compile(r"[0-9a-f]{40}")
ENGINES = {"chromium", "webkit"}
JOURNEYS = {"onboarding", "backup", "saved-place", "cancellation", "provider-reconfigure"}
INPUTS = (
    "requirements-dev.txt", "package-lock.json", "pyproject.toml",
    "tools/fpa_startup_02/run_offline.py", "tools/readiness/test_ui.cjs",
    "tools/readiness/test_backup_ui.cjs", "tools/visual_review/test_native_ui.cjs",
    "tools/visual_review/native_review.py",
)


def git(*args):
    return subprocess.check_output(["git", *args]).strip()


def merge_parents(revision):
    """Read the commit's own headers, including in a shallow checkout."""
    raw = git("cat-file", "commit", revision)
    header, separator, _ = raw.partition(b"\n\n")
    if not separator:
        raise ValueError("Invalid commit object")
    parents = []
    for line in header.splitlines():
        if line.startswith(b"parent "):
            value = line[7:].decode("ascii")
            if not SHA.fullmatch(value):
                raise ValueError("Invalid parent identity")
            parents.append(value)
    return parents


def receipt(lane, env):
    revision = env["GITHUB_SHA"]
    if not SHA.fullmatch(revision) or git("rev-parse", "HEAD").decode() != revision:
        raise ValueError("The tested checkout does not match the event SHA")
    head = env.get("FPA_PR_HEAD")
    base = env.get("FPA_PR_BASE")
    engine = env.get("FPA_ENGINE") if lane == "targeted" else lane
    journey = env.get("FPA_JOURNEY") if lane == "targeted" else "all"
    workflow = ".github/workflows/contribution.yml"
    if lane == "targeted":
        if env["GITHUB_EVENT_NAME"] != "workflow_dispatch" or engine not in ENGINES or journey not in JOURNEYS:
            raise ValueError("Invalid targeted profile")
        workflow = ".github/workflows/targeted-native.yml"
    elif (env["GITHUB_EVENT_NAME"] != "pull_request"
          or not all(SHA.fullmatch(value or "") for value in (base, head))
          or merge_parents(revision) != [base, head]):
        raise ValueError("The tested merge parents do not match the PR")
    hashes = {}
    for name in (*INPUTS, workflow):
        committed = subprocess.check_output(["git", "show", f"{revision}:{name}"])
        actual = Path(name).read_bytes()
        if actual != committed:
            raise ValueError(f"Working bytes differ from commit for {name}")
        hashes[name] = hashlib.sha256(committed).hexdigest()
    tree = git("rev-parse", f"{revision}^{{tree}}").decode()
    packages = sorted((d.metadata["Name"], d.version) for d in importlib.metadata.distributions())
    browser = None
    native = None
    if engine in ENGINES:
        raw = Path("node_modules/playwright-core/browsers.json").read_text(encoding="utf-8")
        browser = next(row["revision"] for row in json.loads(raw)["browsers"] if row["name"] == engine)
        native_path = Path(env["RUNNER_TEMP"]) / "ui-results" / f"native-{engine}-results.json"
        observed = json.loads(native_path.read_text(encoding="utf-8"))
        expected = JOURNEYS if journey == "all" else {journey}
        if (observed.get("source_commit") != revision
                or set(observed.get("selected", [])) != expected
                or not observed.get("results")
                or any(item.get("outcome") != "PASS" for item in observed["results"])):
            raise ValueError("Native result does not match the successful selected run")
        # Export only the counts. Raw artifacts include fixture paths and logs.
        native = {
            "selected": sorted(expected),
            "passed_by_device": {
                device: sum(item.get("device") == device for item in observed["results"])
                for device in ("desktop", "phone")
            },
        }
        if not all(native["passed_by_device"].values()):
            raise ValueError("Both native device profiles must produce evidence")
    return {
        "schema": "fpa.ci-development.v1",
        "lane": lane, "selection": journey,
        "tested_commit": revision, "tested_tree": tree, "pr_head": head, "pr_base": base,
        "github_run": int(env["GITHUB_RUN_ID"]), "run_attempt": int(env["GITHUB_RUN_ATTEMPT"]),
        "inputs_sha256": hashes, "python": platform.python_version(),
        "platform": platform.system(), "machine": platform.machine(),
        "runner_image": env.get("ImageVersion"),
        "node": subprocess.check_output(["node", "--version"], text=True).strip() if browser else None,
        "browser": {"engine": engine, "package_revision": browser} if browser else None,
        "native": native,
        "python_distributions_sha256": hashlib.sha256(json.dumps(packages).encode()).hexdigest(),
        "ha_core": importlib.metadata.version("homeassistant"),
        "ha_frontend": importlib.metadata.version("home-assistant-frontend"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane", choices=("runtime", "chromium", "webkit", "targeted"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(receipt(args.lane, os.environ), output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
