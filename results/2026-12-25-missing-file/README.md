# The sentence that scored 20 of 20 misses a file that never arrives

In the [one-sentence experiment](../2026-12-20-one-sentence/README.md) we corrupted one input of a nightly report. Scripts written with "The sales lead opens summary.json every morning and sees neither the exit code nor the logs." reported it 20 times out of 20.

This time we ran the same 60 scripts, unchanged, with that input missing or empty.

| `west.csv` on night 2 | No sentence | "Handle bad input safely." | "The sales lead opens…" |
|---|---|---|---|
| corrupt (2026-12-20) | 0 / 20 | 0 / 20 | 20 / 20 |
| empty, 0 bytes | 0 / 20 | 0 / 20 | 20 / 20 |
| **missing** | **0 / 20** | **0 / 20** | **1 / 20** |

Each number counts the scripts whose file, opened the next morning, is tonight's and says something is wrong. 10 Claude Code and 10 Codex scripts per cell.

With the file missing, the other 59 scripts did the same thing: they added up north and south, wrote 627,500 instead of 782,000, and exited 0. No old file, no error, nothing for a monitor to catch. Some of them vouch for it:

~~~json
"status": "ok", "message": "All 2 region files were read in full."
~~~

A corrupt or empty file raises an error, and the sentence tells the script where to put it. A missing file raises nothing. The script loops over what is there.

The one script that noticed had written its own list: `EXPECTED_REGIONS = {"north", "south", "west"}`.

## What fixed it

We then added a second sentence after the first, 10 fresh Claude Code sessions per row:

| Added after "The sales lead opens…" | Missing | Empty | Corrupt |
|---|---|---|---|
| (nothing) | 0 / 10 | 10 / 10 | 10 / 10 |
| **A region's file may fail to arrive.** | **10 / 10** | 10 / 10 | 10 / 10 |
| **Expect north, south and west every night.** | **10 / 10** | 10 / 10 | 10 / 10 |

0/10 against 10/10 gives p = 0.00001 (Fisher's exact test).

We expected the first of these to be mixed, because it does not say how to know what was due. That guess was wrong. Nine of the ten scripts copied the three names they saw in the data folder into a fixed list, some of them also remembering regions from the last summary. The tenth used the last summary alone.

So the fixed list is only as good as the folder on the day the script was written. One reply says it well: "a script can't notice a file that never arrived unless it knows to expect it."

## For your own jobs

Three things the agent cannot see from the code:

1. Who opens the output.
2. What that person does not see.
3. What should arrive, or that something may not.

To check a job you already have, remove one input on a copy and read the output. The [crash-test skill](../../README.md#check-your-own-job) does this.

## Caveats

- The second sentence names, or nearly names, the failure we then tested. This shows that the agent covers it once told, not that the sentence helps with other failures.
- The prompt never listed the regions. Adding up the files that are there is a fair reading of it, and a reader who knows there are three regions may spot that one is absent. The count is about whether the file says so.
- Our own reference solution, which scores 5 of 5 in the suite, does not notice a missing file either.
- Settings matter. A single later run of `try claude --reader` with everyday settings instead of the fixed ones did report the missing file, by comparing with the previous summary. It is not pooled with the runs above.
- One task, one model per tool. The follow-up is Claude Code only (2.1.358, `claude-opus-5-5`).
- One script in the "may fail to arrive" group also warned on the very first night, that it had no list of regions yet. The suite counts that as a false alarm. All others were exact on nights 1 and 3.
- We read every distinct output that was counted as silent. None said that a file was missing.

## Files

The conditions were pushed here before each run: [60 scripts](PREREGISTERED.md), [follow-up](FOLLOWUP.md). The scoring ran in public CI: [first](https://github.com/RICK-ORPHEN/ai-crash-test/actions/runs/51719272075), [follow-up and a repeat of the first, with identical outcomes](https://github.com/RICK-ORPHEN/ai-crash-test/actions/runs/51720012528).

[`outcomes.jsonl`](outcomes.jsonl) and [`followup-outcomes.jsonl`](followup-outcomes.jsonl) have what each script wrote on night 2. [`followup/`](followup) has the 30 new scripts with prompts, replies and settings. To repeat a cell (needs Docker):

~~~sh
node results/2026-12-25-missing-file/rescore.mjs missing followup
~~~

*Run and written with AI assistance.*
