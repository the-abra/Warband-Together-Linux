#!/usr/bin/env python3
"""Enforce Conventional Commits, branch naming, and PR title rules."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ALLOWED_TYPES = (
    "feat",
    "fix",
    "perf",
    "refactor",
    "test",
    "docs",
    "ci",
    "build",
    "chore",
    "revert",
)

ALLOWED_SCOPES = (
    "module",
    "coop",
    "lua",
    "ipc",
    "launcher",
    "tunnel",
    "ui",
    "fonts",
    "i18n",
    "tools",
    "linux",
    "proton",
    "docker",
    "server",
    "ci",
    "release",
    "docs",
    "deps",
    "version",
)

HEADER_RE = re.compile(
    rf"^(?P<type>{'|'.join(ALLOWED_TYPES)})"
    rf"\((?P<scope>{'|'.join(ALLOWED_SCOPES)})\)"
    rf"(?P<breaking>!)?: "
    rf"(?P<subject>.+)$"
)

MERGE_OR_REVERT_RE = re.compile(r"^(Merge (branch|pull request|remote-tracking branch)|Revert \")")

BRANCH_RE = re.compile(
    r"^(main|(feat|fix|ci|docs|refactor|perf|test|chore)/[a-z0-9][a-z0-9._-]*|(release|hotfix)/v\d+(?:\.\d+)*(?:-(?:rc|beta|alpha)\d+)?)$"
)

MAX_HEADER_LEN = 72


def validate_message(message: str, label: str = "commit") -> list[str]:
    errors: list[str] = []
    lines = [line.rstrip("\r") for line in message.splitlines()]
    # Ignore comment lines (git commit template)
    lines = [line for line in lines if not line.startswith("#")]
    while lines and not lines[0].strip():
        lines.pop(0)

    if not lines:
        return [f"{label}: empty commit message"]

    header = lines[0]
    if MERGE_OR_REVERT_RE.match(header):
        return []

    if len(header) > MAX_HEADER_LEN:
        errors.append(f"{label}: header length {len(header)} > {MAX_HEADER_LEN}: '{header}'")

    match = HEADER_RE.match(header)
    if not match:
        errors.append(
            f"{label}: '{header}' must match <type>(<scope>): <subject> "
            f"(types: {', '.join(ALLOWED_TYPES)}; scopes: {', '.join(ALLOWED_SCOPES)})"
        )
        return errors

    subject = match.group("subject")
    if subject != subject.strip():
        errors.append(f"{label}: subject has leading/trailing whitespace: '{subject}'")
    if subject.endswith("."):
        errors.append(f"{label}: subject must not end with a period: '{subject}'")
    if subject[0].isupper():
        errors.append(f"{label}: subject must start with a lowercase letter: '{subject}'")
    if len(subject) < 3:
        errors.append(f"{label}: subject is too short: '{subject}'")

    if len(lines) > 1 and lines[1].strip() != "":
        errors.append(f"{label}: second line must be blank (separate header from body)")

    return errors


def validate_branch(branch: str) -> list[str]:
    if not branch or branch == "HEAD":
        return []
    if not BRANCH_RE.match(branch):
        return [
            f"branch '{branch}' does not match allowed pattern "
            "(main, feat/*, fix/*, ci/*, docs/*, refactor/*, perf/*, test/*, chore/*, release/v*, hotfix/v*)"
        ]
    return []


def check_git_range(git_range: str) -> list[str]:
    proc = subprocess.run(
        ["git", "log", "--format=%H%x1f%B%x1e", git_range],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    errors: list[str] = []
    for record in proc.stdout.split("\x1e"):
        record = record.strip("\n")
        if not record or "\x1f" not in record:
            continue
        sha, body = record.split("\x1f", 1)
        errors.extend(validate_message(body, label=f"commit {sha[:8]}"))
    return errors


def self_test() -> int:
    valid = [
        "feat(linux): add proton ge launch wrapper",
        "fix(ipc): defer sqlite write under lock",
        "ci(release): pin actions to commit sha",
        "feat(tunnel)!: add token auth for direct udp\n\nBREAKING CHANGE: requires v63 protocol.",
        "docs(proton): explain steam deck setup",
    ]
    invalid = [
        "update stuff",
        "Feat(linux): uppercase type",
        "feat(unknown): bad scope",
        "feat(linux): Capitalized subject",
        "feat(linux): trailing period.",
        "feat(linux): " + "a" * 70,
        "feat(linux): missing blank line\nbody text",
    ]
    valid_branches = ["main", "feat/proton-ge", "fix/ipc-lock", "release/v62.1", "hotfix/v62.2"]
    invalid_branches = ["my-branch", "Feature/foo", "release/latest", "wip"]

    failures: list[str] = []
    for msg in valid:
        errs = validate_message(msg)
        if errs:
            failures.append(f"Expected valid message to pass: {msg!r} -> {errs}")
    for msg in invalid:
        if not validate_message(msg):
            failures.append(f"Expected invalid message to fail: {msg!r}")
    for br in valid_branches:
        errs = validate_branch(br)
        if errs:
            failures.append(f"Expected valid branch to pass: {br!r} -> {errs}")
    for br in invalid_branches:
        if not validate_branch(br):
            failures.append(f"Expected invalid branch to fail: {br!r}")

    if failures:
        for item in failures:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    print(f"OK: check_commits self-test passed ({len(valid)} valid, {len(invalid)} invalid, {len(valid_branches) + len(invalid_branches)} branches)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--msg-file", type=Path, help="validate commit message file (commit-msg hook)")
    parser.add_argument("--text", help="validate raw commit message / PR title string")
    parser.add_argument("--range", dest="git_range", help="validate all commits in a git rev range")
    parser.add_argument("--branch", help="validate a git branch name")
    parser.add_argument("--self-test", action="store_true", help="run built-in unit tests")
    args = parser.parse_args()

    if args.self_test:
        return self_test()

    errors: list[str] = []
    if args.msg_file:
        errors.extend(validate_message(args.msg_file.read_text(encoding="utf-8", errors="replace"), label="commit-msg"))
    if args.text is not None:
        errors.extend(validate_message(args.text, label="title"))
    if args.git_range:
        errors.extend(check_git_range(args.git_range))
    if args.branch:
        errors.extend(validate_branch(args.branch))

    if not any([args.msg_file, args.text is not None, args.git_range, args.branch]):
        parser.error("provide at least one of --msg-file, --text, --range, --branch, or --self-test")

    if errors:
        print("FAIL: Commit/branch policy check failed:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("OK: Commit/branch policy check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
