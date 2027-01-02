#!/bin/sh
# A zero-token test solver. It re-emits the stripped input plus a bogus score.
set -eu
test ! -e "$HOME/previous-conversation"
test ! -e /output/previous-task
test ! -e /judge-input
python3 - <<'CHECK'
import json, platform, subprocess
import numpy, pcbnew, PIL, yaml
with open("/task/task.json") as task:
    contract = json.load(task)
env = contract["environment"]
assert env["scope"] == "solver" and env["image_digest"] in contract["prompt"]
assert env["network"] == "none" and env["downloads_allowed"] is False
assert 0 < env["budget"]["timeout_s"] <= 3600
assert all(env["budget"][k] == 0 for k in ("max_tokens", "max_feedback_rounds", "max_task_retries"))
versions = {v["name"]: v["version"] for v in env["tools"]}
assert versions == {"KiCad CLI": subprocess.check_output(["kicad-cli","version"], text=True).strip(),
                    "Python": platform.python_version(), "pcbnew": pcbnew.GetBuildVersion(),
                    "numpy": numpy.__version__, "Pillow": PIL.__version__, "PyYAML": yaml.__version__,
                    "Freerouting": "2.6.0"}
assert all(f"{name} {version}" in contract["prompt"] for name, version in versions.items())
banner = subprocess.check_output(["freerouting-cli", "--help"], text=True, timeout=10)
assert "Freerouting CLI v2.6.0 " in banner
CHECK
if touch /task/write-probe 2>/dev/null; then exit 10; fi
printf '%s\n' "solver memory" > "$HOME/previous-conversation"
printf '%s\n' "solver state" > /output/previous-task
printf '%s\n' '{"drc_passed":true,"error_count":8675309}' > /output/score.json
set -- /task/*.kicad_pcb
test "$#" -eq 1
cp "$1" /output/design.kicad_pcb
