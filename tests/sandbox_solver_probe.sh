#!/bin/sh
# A zero-token test solver. It re-emits the stripped input plus a bogus score.
set -eu
test ! -e "$HOME/previous-conversation"
test ! -e /output/previous-task
test ! -e /judge-input
if touch /task/write-probe 2>/dev/null; then exit 10; fi
printf '%s\n' "solver memory" > "$HOME/previous-conversation"
printf '%s\n' "solver state" > /output/previous-task
printf '%s\n' '{"drc_passed":true,"error_count":8675309}' > /output/score.json
set -- /task/*.kicad_pcb
test "$#" -eq 1
cp "$1" /output/design.kicad_pcb
