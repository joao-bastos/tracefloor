"""Stop hook: the agent may not end its turn while `make check` is red.

Claude Code runs this when the agent tries to finish. It reads the hook input on stdin, and:

- does nothing when the working copy is the same as at the last green check;
- otherwise runs `make check` in the checkout the agent is working in (a worktree too);
- when the check fails, blocks the stop and hands the error to the agent;
- after MAX_FAILURES blocked stops in a row, lets the agent stop and warns the user, and keeps
  warning without blocking until the code changes.

Runs on the system python3, so it uses only the standard library.
"""

import hashlib
import json
import subprocess
import sys

MAX_FAILURES = 3
OUTPUT_TAIL = 4000  # characters of `make check` output handed back to the agent


def git(root, *args):
    return subprocess.run(["git", "-C", root, *args], capture_output=True, check=True).stdout


def fingerprint(root):
    """A hash of what `make check` would see: the commit, the changes, the new files."""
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


def main():
    event = json.load(sys.stdin)
    cwd = event.get("cwd") or "."
    try:
        root = git(cwd, "rev-parse", "--show-toplevel").decode().strip()
        # Kept per worktree, inside .git, so it is never committed.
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
        return  # not a git checkout: nothing to check

    state = load(state_path)
    if current == state.get("green"):
        return
    if current == state.get("released"):
        warn(state.get("failures", MAX_FAILURES))
        return

    try:
        result = subprocess.run(
            ["make", "check"], cwd=root, capture_output=True, text=True, timeout=280
        )
    except subprocess.TimeoutExpired:
        print(json.dumps({"systemMessage": "make check took over 280 s; the stop hook gave up."}))
        return
    if result.returncode == 0:
        save(state_path, {"green": current})
        return

    # stop_hook_active is true when this stop follows one this hook blocked: same attempt chain.
    failures = state.get("failures", 0) + 1 if event.get("stop_hook_active") else 1
    if failures >= MAX_FAILURES:
        save(state_path, {"released": current, "failures": failures})
        warn(failures)
        return

    save(state_path, {"failures": failures})
    output = (result.stdout + result.stderr)[-OUTPUT_TAIL:]
    print(
        json.dumps(
            {
                "decision": "block",
                "reason": f"`make check` failed (attempt {failures} of {MAX_FAILURES}). "
                f"Fix it before you finish. End of its output:\n\n{output}",
            }
        )
    )


def warn(failures):
    print(
        json.dumps(
            {
                "systemMessage": f"make check is still red after {failures} attempts. "
                "The agent stopped without fixing it; read its last message.",
            }
        )
    )


if __name__ == "__main__":
    main()
