"""Antigravity SessionStart hook: prune merged local branches via `make tidy`."""

import json
import subprocess
import sys


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}

    cwd = event.get("cwd") or ".."
    try:
        root = (
            subprocess.run(
                ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                capture_output=True,
                text=True,
                check=True,
                timeout=5,
            )
            .stdout.strip()
        )
        subprocess.run(
            ["make", "-C", root, "tidy"],
            capture_output=True,
            timeout=20,
        )
    except (subprocess.SubprocessError, OSError):
        pass

    print("{}")


if __name__ == "__main__":
    main()
