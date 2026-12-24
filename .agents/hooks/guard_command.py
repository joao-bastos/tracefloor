"""PreToolUse command guardrail shared by Antigravity and Claude Code.

Enforces the hard rules from AGENTS.md and AD-025:
- Refuses force pushes and direct pushes to `main` (deny).
- Prompts João on cloud/deploy/destructive Supabase commands (ask).
- Gates `gh pr merge` programmatically: requires a clean worktree on a non-main branch,
  no `--admin` bypass, an open PR targeting `main` with all CI checks green (including
  `verify`), and—when the PR changes application code alongside an approved feature plan—
  both `**Review**:` and `**Fix pass**:` filled in.

Runs on the system python3 (3.9+ on macOS) with the standard library only.
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys

SEGMENT_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")

APP_PREFIXES = ("sim/", "ai/", "api/", "web/", "supabase/")

CLOUD_ASK_PATTERNS = (
    (re.compile(r"(^|\s)(?:npx\s+)?vercel(\s|$)"), "Vercel commands require João's confirmation."),
    (
        re.compile(r"(^|\s)supabase\s+(?:link|db\s+push|db\s+reset|migration\s+repair)(\s|$)"),
        "Destructive or cloud Supabase commands require João's confirmation.",
    ),
    (
        re.compile(r"(^|\s)supabase\b[^\n]*\s(?:--remote|--linked)(\s|$)"),
        "Remote or linked Supabase commands require João's confirmation.",
    ),
)

FORCE_PUSH_RE = re.compile(r"\bgit\b[^\n]*\bpush\b[^\n]*(?:\s--force(?:-with-lease)?\b|\s-f\b)")
PUSH_TO_MAIN_RE = re.compile(
    r"\bgit\b[^\n]*\bpush\b[^\n]*(?:\s(?:HEAD:)?main\b|\srefs/heads/main\b)"
)
GIT_PUSH_RE = re.compile(r"^\s*git\b[^\n]*\bpush\b")
GH_PR_MERGE_RE = re.compile(r"^\s*gh\s+pr\s+merge\b")


def run_cmd(args, cwd):
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=20)


def current_branch(cwd):
    res = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd)
    if res.returncode != 0:
        return None
    return res.stdout.strip()


def git_root(cwd):
    res = run_cmd(["git", "rev-parse", "--show-toplevel"], cwd)
    if res.returncode != 0:
        return None
    return res.stdout.strip()


def extract_pr_ref(segment):
    """Extract an optional PR number or URL argument from `gh pr merge ...`."""
    try:
        tokens = shlex.split(segment)
    except ValueError:
        return None
    # Expect: gh pr merge [args...]
    idx = 0
    while idx < len(tokens) and tokens[idx] != "merge":
        idx += 1
    skip_next = False
    value_flags = {"-b", "--body", "-F", "--body-file", "-t", "--subject", "-R", "--repo"}
    for tok in tokens[idx + 1 :]:
        if skip_next:
            skip_next = False
            continue
        if tok in value_flags:
            skip_next = True
            continue
        if tok.startswith("-"):
            continue
        return tok
    return None


def _check_ci_rollup(rollup):
    if not rollup:
        return "No CI checks found on the PR yet; wait for `CI / verify` to finish."
    has_verify = False
    problems = []
    for item in rollup:
        name = item.get("name") or item.get("context") or "unknown"
        if "verify" in name.lower():
            has_verify = True
        status = (item.get("status") or "").upper()
        conclusion = (item.get("conclusion") or "").upper()
        state = (item.get("state") or "").upper()
        if status and status != "COMPLETED":
            problems.append(f"{name} is still {status.lower()}")
        elif conclusion and conclusion != "SUCCESS":
            problems.append(f"{name} ended with {conclusion.lower()}")
        elif not status and state and state != "SUCCESS":
            problems.append(f"{name} is {state.lower()}")
    if not has_verify:
        problems.append("required check `verify` was not found in PR checks")
    if problems:
        return "CI gate failed: " + "; ".join(problems) + "."
    return None


def _check_feature_review(root, changed_files):
    touches_app = any(path.startswith(APP_PREFIXES) for path in changed_files)
    if not touches_app:
        return None
    plans = [
        path
        for path in changed_files
        if path.startswith(".specs/features/") and path.endswith("/plan.md")
    ]
    for rel_path in plans:
        full_path = os.path.join(root, rel_path)
        if not os.path.isfile(full_path):
            continue
        try:
            with open(full_path, encoding="utf-8") as fh:
                content = fh.read()
        except OSError:
            continue
        approved = re.search(r"^\*\*Approved\*\*:\s*(.+)$", content, re.MULTILINE)
        if not approved or "<" in approved.group(1):
            continue
        review = re.search(r"^\*\*Review\*\*:\s*(.+)$", content, re.MULTILINE)
        fix_pass = re.search(r"^\*\*Fix pass\*\*:\s*(.+)$", content, re.MULTILINE)
        missing = []
        if not review or "sent at" not in review.group(1) or "<" in review.group(1):
            missing.append("`**Review**: sent at <hash>`")
        if not fix_pass or "done" not in fix_pass.group(1).lower() or "<" in fix_pass.group(1):
            missing.append("`**Fix pass**: done`")
        if missing:
            return (
                f"Feature review gate failed for `{rel_path}`: missing "
                + " and ".join(missing)
                + ". Run the fresh-subagent review and fix pass before merging."
            )
    return None


def check_merge_gate(cwd, segment):
    """Return None if `gh pr merge` may proceed, or a denial reason string."""
    if re.search(r"(^|\s)--admin(\s|$)", segment):
        return "Refusing `gh pr merge --admin`: never bypass repository protection."

    root = git_root(cwd)
    if not root:
        return "Merge gate failed: not inside a git repository."

    branch = current_branch(root)
    if branch in (None, "main", "HEAD"):
        return f"Merge gate failed: current branch is `{branch}`; merge from the feature worktree."

    status = run_cmd(["git", "status", "--porcelain"], root)
    if status.returncode != 0 or status.stdout.strip():
        return "Merge gate failed: working tree has uncommitted changes. Commit or clean first."

    pr_ref = extract_pr_ref(segment)
    gh_args = ["gh", "pr", "view"]
    if pr_ref:
        gh_args.append(pr_ref)
    gh_args.extend(["--json", "number,state,headRefName,baseRefName,statusCheckRollup,files"])
    res = run_cmd(gh_args, root)
    if res.returncode != 0:
        err = (res.stderr or res.stdout).strip()
        return f"Merge gate failed: could not inspect PR via `gh pr view` ({err})."

    try:
        pr = json.loads(res.stdout)
    except ValueError:
        return "Merge gate failed: invalid JSON from `gh pr view`."

    if pr.get("state") != "OPEN":
        return f"Merge gate failed: PR #{pr.get('number')} is `{pr.get('state')}`, not OPEN."
    if pr.get("baseRefName") != "main":
        return f"Merge gate failed: PR base is `{pr.get('baseRefName')}`, expected `main`."

    ci_error = _check_ci_rollup(pr.get("statusCheckRollup") or [])
    if ci_error:
        return ci_error

    changed_files = [f.get("path", "") for f in (pr.get("files") or []) if f.get("path")]
    review_error = _check_feature_review(root, changed_files)
    if review_error:
        return review_error

    return None


def _effective_dir_from_git(segment, cwd):
    try:
        tokens = shlex.split(segment)
    except ValueError:
        return cwd
    for idx, tok in enumerate(tokens[:-1]):
        if tok == "-C":
            candidate = tokens[idx + 1]
            return candidate if os.path.isabs(candidate) else os.path.normpath(os.path.join(cwd, candidate))
    return cwd


def _next_cwd(segment, cwd):
    try:
        tokens = shlex.split(segment)
    except ValueError:
        return cwd
    if len(tokens) >= 2 and tokens[0] == "cd":
        target = os.path.expanduser(tokens[1])
        return target if os.path.isabs(target) else os.path.normpath(os.path.join(cwd, target))
    return cwd


def evaluate_command(command, cwd):
    """Return `(decision, reason)` where decision is `'allow'`, `'ask'`, or `'deny'`."""
    if not command or not command.strip():
        return ("allow", "")

    if FORCE_PUSH_RE.search(command):
        return ("deny", "Force push is forbidden by AGENTS.md and AD-017.")

    if PUSH_TO_MAIN_RE.search(command):
        return ("deny", "Direct push to `main` is forbidden; use a feature branch and PR.")

    segments = [seg.strip() for seg in SEGMENT_SPLIT_RE.split(command) if seg.strip()]

    active_cwd = cwd
    for seg in segments:
        if GIT_PUSH_RE.search(seg):
            push_cwd = _effective_dir_from_git(seg, active_cwd)
            branch = current_branch(push_cwd)
            if branch == "main":
                return (
                    "deny",
                    "Current branch is `main`; pushing directly from `main` is forbidden.",
                )
        active_cwd = _next_cwd(seg, active_cwd)

    for pattern, reason in CLOUD_ASK_PATTERNS:
        if pattern.search(command):
            return ("ask", reason)

    active_cwd = cwd
    for seg in segments:
        if GH_PR_MERGE_RE.search(seg):
            denial = check_merge_gate(active_cwd, seg)
            if denial:
                return ("deny", denial)
        active_cwd = _next_cwd(seg, active_cwd)

    return ("allow", "")


def extract_command(event, harness):
    if harness == "antigravity":
        args = (event.get("toolCall") or {}).get("args") or {}
        return args.get("CommandLine") or args.get("command") or ""
    tool_input = event.get("tool_input") or {}
    return tool_input.get("command") or ""


def format_output(harness, decision, reason):
    if decision == "allow":
        return {}
    if harness == "antigravity":
        return {"decision": decision, "reason": reason}
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--harness", choices=("antigravity", "claude"), default="antigravity")
    ns = parser.parse_args()

    try:
        event = json.load(sys.stdin)
    except ValueError:
        print("{}")
        return

    cwd = event.get("cwd") or "."
    command = extract_command(event, ns.harness)
    decision, reason = evaluate_command(command, cwd)
    print(json.dumps(format_output(ns.harness, decision, reason)))


if __name__ == "__main__":
    main()
