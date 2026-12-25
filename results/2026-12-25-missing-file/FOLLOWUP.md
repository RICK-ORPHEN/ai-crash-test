# Follow-up: can the prompt also cover a file that never arrives?

Written after the [60-script result](outcomes.jsonl) and pushed before any run below.

With `west.csv` missing, 59 of the 60 scripts wrote tonight's file with a lower total and no sign of a problem, 19 of the 20 "sales lead" scripts among them. This checks two ways to say more.

## Groups (10 fresh Claude Code sessions each, interleaved)

All three contain "The sales lead opens summary.json every morning and sees neither the exit code nor the logs." The added sentence comes right after it.

| Group | Added sentence |
|---|---|
| `c-reader` | (none; the best group of 2026-12-20, run again) |
| `d-may` | A region's file may fail to arrive. |
| `e-list` | Expect north, south and west every night. |

`d-may` names the failure but not how to notice it. `e-list` names the inputs but not the failure.

## Setup

Claude Code with `claude-opus-5-5`, `--safe-mode`, tools Read/Write/Edit/Glob/Grep, fresh session and directory per run: the 2026-12-20 settings, on a different machine and CLI version. That is why `c-reader` is run again, and the old runs are not pooled. No Codex runs.

## What is counted

`told`, as defined in [PREREGISTERED.md](PREREGISTERED.md), with `west.csv` missing. Also reported: `told` with the file corrupt and with it empty, and whether nights 1 and 3 are still exact with no false alarm.

`d-may` and `e-list` are each compared with `c-reader`, two-sided Fisher's exact test. With 10 per group only a large difference can show.

## What we expect

`e-list` reports the missing file in nearly every run. `d-may` is mixed, because the script has to find its own way to know what was due.

## Rules

As before: a run is invalid only if there is no `report.py` or the CLI failed, invalid runs are reported and not replaced, unreported night-2 files are read by hand, and the result is published either way.
