"""Tests for the Harness v2.0 guardrails (.agents/hooks/guard_command.py and stop_check.py).

Each guardrail is proved by attempting the forbidden action and checking that the hook blocks or
prompts as specified in AGENTS.md and AD-025.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = _load_module("guard_command", ".agents/hooks/guard_command.py")
stop_hook = _load_module("antigravity_stop_check", ".agents/hooks/stop_check.py")


def _init_repo(tmp_path: Path, branch: str = "feat/demo") -> Path:
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    (tmp_path / "README.md").write_text("hello\n")
    subprocess.run(["git", "add", "README.md"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)
    if branch != "main":
        subprocess.run(
            ["git", "checkout", "-b", branch], cwd=tmp_path, check=True, capture_output=True
        )
    return tmp_path


def test_denies_force_push_and_push_to_main(tmp_path: Path):
    repo = _init_repo(tmp_path, branch="feat/demo")
    assert guard.evaluate_command("git push --force origin feat/demo", str(repo))[0] == "deny"
    assert guard.evaluate_command("git push -f origin feat/demo", str(repo))[0] == "deny"
    assert guard.evaluate_command("git push --force-with-lease", str(repo))[0] == "deny"
    assert guard.evaluate_command("git push origin main", str(repo))[0] == "deny"
    assert guard.evaluate_command("git push origin HEAD:main", str(repo))[0] == "deny"

    subprocess.run(["git", "checkout", "main"], cwd=repo, check=True, capture_output=True)
    assert guard.evaluate_command("git push", str(repo))[0] == "deny"


def test_asks_on_cloud_deploy_and_destructive_supabase(tmp_path: Path):
    repo = _init_repo(tmp_path)
    for cmd in (
        "vercel deploy",
        "npx vercel --prod",
        "supabase link --project-ref abc",
        "supabase db push",
        "supabase db reset",
        "supabase migration up --remote",
        "supabase migration list --linked",
    ):
        decision, _ = guard.evaluate_command(cmd, str(repo))
        assert decision == "ask", f"expected ask for {cmd}"

    # Local migration up is allowed without asking.
    assert guard.evaluate_command("supabase migration up", str(repo))[0] == "allow"


def _fake_gh_runner(pr_payload: dict):
    real_run = guard.run_cmd

    def runner(args, cwd):
        if args[:3] == ["gh", "pr", "view"]:
            return SimpleNamespace(returncode=0, stdout=json.dumps(pr_payload), stderr="")
        return real_run(args, cwd)

    return runner


def test_merge_gate_blocks_dirty_tree_pending_or_red_ci_and_admin(tmp_path: Path, monkeypatch):
    repo = _init_repo(tmp_path, branch="feat/demo")

    # --admin bypass is always refused.
    assert guard.evaluate_command("gh pr merge --squash --admin", str(repo))[0] == "deny"

    # Dirty tree is refused.
    (repo / "dirty.txt").write_text("uncommitted\n")
    assert guard.evaluate_command("gh pr merge --squash", str(repo))[0] == "deny"
    (repo / "dirty.txt").unlink()

    # Pending CI check is refused.
    monkeypatch.setattr(
        guard,
        "run_cmd",
        _fake_gh_runner(
            {
                "number": 10,
                "state": "OPEN",
                "headRefName": "feat/demo",
                "baseRefName": "main",
                "statusCheckRollup": [
                    {"name": "verify", "status": "IN_PROGRESS", "conclusion": ""}
                ],
                "files": [{"path": "docs/harness.md"}],
            }
        ),
    )
    decision, reason = guard.evaluate_command("gh pr merge --squash", str(repo))
    assert decision == "deny"
    assert "in_progress" in reason

    # Failed CI check is refused.
    monkeypatch.setattr(
        guard,
        "run_cmd",
        _fake_gh_runner(
            {
                "number": 10,
                "state": "OPEN",
                "headRefName": "feat/demo",
                "baseRefName": "main",
                "statusCheckRollup": [
                    {"name": "verify", "status": "COMPLETED", "conclusion": "FAILURE"}
                ],
                "files": [{"path": "docs/harness.md"}],
            }
        ),
    )
    decision, reason = guard.evaluate_command("gh pr merge --squash", str(repo))
    assert decision == "deny"
    assert "failure" in reason


def test_merge_gate_requires_review_and_fix_pass_for_feature_prs(tmp_path: Path, monkeypatch):
    repo = _init_repo(tmp_path, branch="feat/mes-simulator")
    plan = repo / ".specs" / "features" / "mes-simulator" / "plan.md"
    plan.parent.mkdir(parents=True)
    plan.write_text(
        '# MES\n\n**Approved**: 2026-12-24 - user: "Aprovo"\n'
        "**Review**: <pending>\n**Fix pass**: <pending>\n"
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-m", "feat: slice 1"], cwd=repo, check=True, capture_output=True
    )

    pr_payload = {
        "number": 11,
        "state": "OPEN",
        "headRefName": "feat/mes-simulator",
        "baseRefName": "main",
        "statusCheckRollup": [{"name": "verify", "status": "COMPLETED", "conclusion": "SUCCESS"}],
        "files": [
            {"path": "sim/engine.py"},
            {"path": ".specs/features/mes-simulator/plan.md"},
        ],
    }
    monkeypatch.setattr(guard, "run_cmd", _fake_gh_runner(pr_payload))

    # Missing Review and Fix pass -> denied.
    decision, reason = guard.evaluate_command("gh pr merge --squash", str(repo))
    assert decision == "deny"
    assert "Review" in reason and "Fix pass" in reason

    # Record Review and Fix pass -> allowed.
    plan.write_text(
        '# MES\n\n**Approved**: 2026-12-24 - user: "Aprovo"\n'
        "**Review**: sent at abc1234\n**Fix pass**: done - fixed 2 findings\n"
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-m", "docs: record review"], cwd=repo, check=True, capture_output=True
    )

    decision, reason = guard.evaluate_command("gh pr merge --squash", str(repo))
    assert decision == "allow", reason


def test_output_format_for_both_harnesses():
    ag = guard.format_output("antigravity", "deny", "blocked")
    assert ag == {"decision": "deny", "reason": "blocked"}

    cl = guard.format_output("claude", "ask", "confirm")
    assert cl == {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": "confirm",
        }
    }
    assert guard.format_output("antigravity", "allow", "") == {}
    assert guard.format_output("claude", "allow", "") == {}


def test_antigravity_stop_hook_blocks_then_releases_after_three_failures(
    tmp_path: Path, monkeypatch
):
    repo = _init_repo(tmp_path, branch="feat/stop")

    # Non-NO_TOOL_CALL termination is never blocked.
    assert stop_hook.evaluate_stop({"cwd": str(repo), "terminationReason": "USER_CANCELED"}) == {}

    real_run = subprocess.run

    def fake_run(cmd, *args, **kwargs):
        if cmd == ["make", "check"]:
            return SimpleNamespace(returncode=1, stdout="FAIL", stderr="")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(stop_hook.subprocess, "run", fake_run)

    r1 = stop_hook.evaluate_stop(
        {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": False}
    )
    assert r1["decision"] == "continue"
    assert "attempt 1 of 3" in r1["reason"]

    r2 = stop_hook.evaluate_stop(
        {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": True}
    )
    assert r2["decision"] == "continue"
    assert "attempt 2 of 3" in r2["reason"]

    # 3rd consecutive failure releases the agent.
    r3 = stop_hook.evaluate_stop(
        {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": True}
    )
    assert r3 == {}


def test_hooks_json_and_claude_settings_are_valid_json():
    ag_hooks = json.loads((REPO_ROOT / ".agents" / "hooks.json").read_text())
    assert "tracefloor-harness" in ag_hooks
    assert set(ag_hooks["tracefloor-harness"]) == {"SessionStart", "PreToolUse", "Stop"}

    claude_settings = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text())
    assert "PreToolUse" in claude_settings["hooks"]
    assert "Bash(gh pr merge*)" not in claude_settings["permissions"]["ask"]
