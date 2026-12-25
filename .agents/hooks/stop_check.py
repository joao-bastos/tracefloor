"""Antigravity Stop hook: do not end the turn while `make check` is red.

Mirrors `.claude/hooks/stop_check.py` using Antigravity's hooks.json Stop contract:
- skips when terminationReason is not NO_TOOL_CALL (e.g. user cancel, error, limit);
- skips when the working copy matches the last green check;
- runs `make check` in the active git checkout (including worktrees);
- blocks with `{"decision": "continue", "reason": ...}` on failure, up to MAX_FAILURES
  consecutive attempts, then releases the agent.

Runs on the system python3 (3.9+ on macOS) with the standard library only.
"""

import hashlib
import json
import subprocess
import sys

MAX_FAILURES = 3
OUTPUT_TAIL = 4000


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, check=True).stdout


def fingerprint(root):
    digest = hashlib.sha256()
    digest.update(git(root, "rev-parse", "HEAD"))
    digest.update(git(root, "diff", "HEAD", "--binary"))
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "-z")
    for name in sorted(untracked.split(b"\0")):
        if not name:
            continue
        digest.update(name)
        try:
            with open(root.encode() + b"/" + name, "rb") as file:
                digest.update(file.read())
        except OSError:
            pass
    return digest.hexdigest()


def load(path):
    try:
        with open(path) as file:
            return json.load(file)
    except (OSError, ValueError):
        return {}


def save(path, state):
    with open(path, "w") as file:
        json.dump(state, file)


def evaluate_stop(event):
    reason = event.get("terminationReason")
    if reason and reason != "NO_TOOL_CALL":
        return {}

    cwd = event.get("cwd") or "."
    try:
        root = git(cwd, "rev-parse", "--show-toplevel").decode().strip()
        state_path = (
            git(
                root,
                "rev-parse",
                "--path-format=absolute",
                "--git-path",
                "tracefloor-stop-check.json",
            )
            .decode()
            .strip()
        )
        current = fingerprint(root)
    except (subprocess.CalledProcessError, OSError):
        return {}

    state = load(state_path)
    if current == state.get("green"):
        return {}
    if current == state.get("released"):
        return {}

    try:
        result = subprocess.run(
            ["make", "check"], cwd=root, capture_output=True, text=True, timeout=280
        )
    except subprocess.TimeoutExpired:
        return {}

    if result.returncode == 0:
        save(state_path, {"green": current})
        return {}

    failures = state.get("failures", 0) + 1 if event.get("continuationActive") else 1
    if failures >= MAX_FAILURES:
        save(state_path, {"released": current, "failures": failures})
        return {}

    save(state_path, {"failures": failures})
    output = (result.stdout + result.stderr)[-OUTPUT_TAIL:]
    return {
        "decision": "continue",
        "reason": f"`make check` failed (attempt {failures} of {MAX_FAILURES}). "
        f"Fix it before you finish. End of its output:\n\n{output}",
    }


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        print("{}")
        return
    print(json.dumps(evaluate_stop(event)))


if __name__ == "__main__":
    main()
