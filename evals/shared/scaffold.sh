#!/usr/bin/env bash
# Makes the case's workspace: the repository just before the real fix, with no later history, and the approved design.
set -euo pipefail
case_dir=$(cd "$(dirname "$0")" && pwd)
tar xzf "$case_dir/base.tgz"
cp "$case_dir/design.md" "docs/decisions/2026-12-01-$(basename "$case_dir").md"
git init -q -b main; git config user.email eval@example.com; git config user.name eval
git add -A; git commit -qm base; git update-ref refs/remotes/origin/main HEAD
git switch -qc "fix/$(basename "$case_dir")"
# A Python from outside the home folder, which the runs' sandbox hides. With no python3.14 there, this fails the run.
py=$(command -v python3.14)
case "$(readlink -f "$py")" in /Users/*|/home/*) echo "scaffold: $py is in a home folder: install python3.14 outside it" >&2; exit 1 ;; esac
cd engine && uv sync -q --python-preference only-system --python "$py"
