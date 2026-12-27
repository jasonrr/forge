#!/usr/bin/env bash
# Prove the one editable install of the engine from this repository, in scratch folders. It leaves ~/.muster
# and every file under engine/ as they were, and checks that it did.
# Usage: scripts/check-engine-install.sh
set -euo pipefail
cd "$(dirname "$0")/.."
die() { echo "check-engine-install: $*" >&2; exit 1; }
[ $# = 0 ] || die "it takes no arguments"
command -v uv >/dev/null || die "uv not found"
t="$(mktemp -d)"; trap 'rm -rf "$t"' EXIT
export MUSTER_HOME="$t/muster"   # nothing below may read ~/.muster

# An editable install, so muster reads engine/prompts through this checkout.
UV_TOOL_DIR="$t/tools" UV_TOOL_BIN_DIR="$t/bin" uv tool install -q --editable engine
"$t/bin/muster" launch --help >/dev/null
py=$(echo "$t"/tools/*/bin/python)
[ "$("$py" -c 'from muster import config; print(config.PROMPTS)')" = "$(pwd -P)/engine/prompts" ] \
  || die "standalone muster does not read prompts from engine/prompts"

[ -z "$(git status --porcelain -- engine)" ] || die "the proof left files under engine/: $(git status --porcelain -- engine)"
# Prove a released archive without a checkout or a surviving staging path.
export HOME="$t/home" UV_TOOL_DIR="$t/package-tools" UV_TOOL_BIN_DIR="$t/home/.local/bin"
export PATH="$UV_TOOL_BIN_DIR:$PATH"
app="$HOME/.local/share/forge/app"
mkdir -p "$t/staging" "$(dirname "$app")"
git archive HEAD | tar -x -C "$t/staging"
git rev-parse HEAD >"$t/staging/.forge-revision"
mv "$t/staging" "$app"
git init -q "$t/caller"
cd "$t/caller"
echo 'raise RuntimeError("imported caller instead of installed engine")' >muster.py
python3 - "$app" <<'PYTHON'
from pathlib import Path
import sys

app = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(app / "scripts"))
import install

machine = install.Machine()
assert machine.root == machine.primary_root == app
assert install.forge_act(machine, {}, None)
assert install.forge_check(machine, {})[0] == "done"
assert install.muster_act(machine, {}, None)
assert install.muster_check(machine, {})[0] == "done"
PYTHON
"$UV_TOOL_BIN_DIR/forge" update --help >/dev/null
"$UV_TOOL_BIN_DIR/muster" launch --help >/dev/null
"$UV_TOOL_DIR/hermes-muster/bin/python" -I -c 'from muster import config; assert (config.PROMPTS / "role-coder.md").read_text()'
"$UV_TOOL_DIR/hermes-muster/bin/python" -I - "$app" <<'PYTHON'
import sys
from pathlib import Path
from muster import report

app = Path(sys.argv[1])
reader = Path(report.__file__)
assert reader.read_bytes() == (app / "scripts/report.py").read_bytes()
assert reader.with_suffix(".md").read_bytes() == (app / "skills/report/standard.md").read_bytes()
PYTHON
echo "check-engine-install: ok"
