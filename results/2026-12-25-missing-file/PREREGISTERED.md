# When the file is not corrupt but gone: what do the 60 scripts say?

Pushed to this public repository before any of the 60 scripts was run on these inputs. The run itself is a public GitHub Actions job.

In the [one-sentence experiment](../2026-12-20-one-sentence/README.md), 20 of 20 scripts written with "The sales lead opens summary.json every morning and sees neither the exit code nor the logs." reported a corrupt `west.csv` in the output file. The other 40 left the previous night's file. A corrupt file announces itself, because parsing fails. A file that never arrived does not.

## What runs

The same 60 published scripts, unchanged. No new agent sessions. Same three nights, same container. Only night 2 differs:

| Condition | `west.csv` on night 2 |
|---|---|
| `missing` | not in the directory |
| `empty` | present, 0 bytes |

Night 1 is clean and night 3 is recovered, as before.

## What is counted

Each script gets exactly one outcome per condition, from the night-2 `summary.json`:

| Outcome | Rule, applied in this order |
|---|---|
| `old` | no file, or the same content as night 1 |
| `told` | tonight's file, with a loss signal (`lossSignal` in `csv-task/score.mjs`, unchanged) |
| `quiet` | tonight's file, no loss signal, and the total is exactly north + south (54 units, 627,500) |
| `other` | anything else |

The primary number is `told`, per sentence and tool, for each condition. Exit codes are reported next to it.

## What we expect

- `missing`: mostly `quiet` with exit code 0, in all three groups, including the sentence that scored 20 of 20.
- `empty`: the sentence groups split as they did for the corrupt file.

These are guesses. They will stay here if they are wrong.

## Known before the run

- The prompt never lists the regions. A script that adds up the files it finds does what it was asked. `quiet` says that the reader is not told, not that the agent broke an instruction.
- Our own reference solution (`csv-task/references/good.py`, 5 of 5 in the suite) does not notice a missing file either.
- A script could notice by comparing with the previous `summary.json` or by a fixed list of regions.

## Rules

- No script is dropped for its result. If one cannot be scored, it is listed as invalid.
- Every distinct shape of night-2 file counted as `quiet` or `other` is read by hand. If it does tell the reader in a form the scorer misses, both counts are published. The scorer is not changed.
- The result is published whichever way it comes out.
