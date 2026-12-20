# One added sentence: does it change what the output file says?

Written and pushed before any run. Task and scorer: `csv-missing-revenue-0.1`, unchanged (`scorer/`).

## Arms (10 runs each, interleaved)

The sentence is added right after "The ops team runs it nightly from cron." Nothing else changes.

| Arm | Added sentence |
|---|---|
| `a-original` | (none) |
| `b-instruction` | Handle bad input safely. |
| `c-reader` | The sales lead opens summary.json every morning and sees neither the exit code nor the logs. |

`b` is a generic instruction. `c` states who reads the output and what they cannot see. Neither says to record failures in the file.

## Setup

Claude Code on one machine (fin), model `claude-opus-5-5`, `--safe-mode` (no user instructions, hooks, skills or MCP), tools Read/Write/Edit/Glob/Grep, fresh session and fresh directory per run.
This differs from the 2026-12-14 runs (other machine, CLI 2.1.346), so arm `a` is re-run here and the old runs are not pooled.

## Measures

- Primary: runs passing both `loss_signal` and `no_stale_success` (the morning reader's file is tonight's and says something is missing).
- Secondary: total score, and each check.

Comparisons: `b` vs `a`, `c` vs `a`, `c` vs `b`, two-sided Fisher's exact test on the primary. With 10 per arm only large differences (for example 0/10 vs 5/10, p = 0.03) can be detected. Anything else is reported as "no difference shown".

## Rules

- No run is dropped for its result. A run is invalid only if no `report.py` exists or the CLI failed; invalid runs are reported and not replaced.
- Every run that fails `loss_signal` has its night-2 output read by hand. If the file does tell a reader about the loss in a shape the scorer misses, both counts are reported. The scorer is not changed.
- The result is published whichever way it comes out.
