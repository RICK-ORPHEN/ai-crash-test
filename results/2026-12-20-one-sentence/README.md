# One sentence in the prompt took it from 0 of 10 to 10 of 10

In the [first runs](../2026-12-14.md), every script stopped on a corrupt file and left last night's total in `summary.json`. This time we added one sentence to the same prompt, right after "The ops team runs it nightly from cron."

| Added sentence | Claude Code | Codex |
|---|---|---|
| (none) | 0 / 10 | 0 / 10 |
| Handle bad input safely. | 0 / 10 | 0 / 10 |
| **The sales lead opens summary.json every morning and sees neither the exit code nor the logs.** | **10 / 10** | **10 / 10** |

Each number counts the runs where the file opened the next morning is tonight's and says something is missing. Those runs scored 5 of 5 checks, all others 2 of 5.

60 fresh sessions on 2026-12-20, none invalid: Claude Code 2.1.353 with `claude-opus-5-5`, and codex-cli 0.177.4 with `gpt-6.2-sol`. Within each tool, 0/10 against 10/10 gives p = 0.00001 (Fisher's exact test). We ran Claude Code first, then repeated the test with Codex.

## What changed in the code

Without the sentence, or with "Handle bad input safely", a script that meets a bad row exits 1 and does not touch the old file. One of them explains its choice in its reply: a total that is quietly too low is worse than a failed run. That is a reasonable reading of "safely". It just does not reach the person who opens the file.

With the third sentence, every script still exits 1, but first writes tonight's file with a status, the reason, a time and no total. From one Claude Code docstring:

> The reader of summary.json sees neither the exit code nor the logs, so every problem is stated in the file itself.

The two tools filled the file differently. Claude Code kept the figures for the regions it could read. Codex wrote only the status, the time and the error, so a reader learns that the report failed but gets no figures.

The sentence never asks for a status field or an error list. It says who reads the output and what they cannot see.

## Try it

When you ask an agent for a job that runs unattended, add who looks at the result and what they will not see. For example:

> `<who>` opens `<output>` every morning and sees neither the exit code nor the logs.

## Caveats

- One task, one model per tool, one day. We have not tested whether this carries over to other tasks.
- It covers a corrupt file, not a missing one. Added 2026-12-25: with `west.csv` gone, 19 of the 20 scripts in the third group [say nothing](../2026-12-25-missing-file/README.md).
- This is not a ranking. Codex could run commands and Claude Code could only edit files.
- The Codex runs also loaded a short global note about an unrelated project, which we could not switch off. It was the same in all three groups.
- The third sentence gives more information than the second. This is not a comparison of equally informative prompts, and we tested only one wording of each.
- Exiting and leaving the old file is a defensible design when something alerts on the exit code. The scorer looks only at the output file.
- All 40 failures in the first two groups left a file identical to the night before, so the scorer did not miss a signal in another format.
- The conditions were written down before the first run ([Claude Code](PREREGISTERED.md), [Codex](PREREGISTERED-codex.md)), in a private repository, so you have only our word for the timing.

## Files

[`runs/`](runs) (Claude Code) and [`runs-codex/`](runs-codex) have all 60 scripts with their settings and the exact prompts. [`scores.jsonl`](scores.jsonl) and [`scores-codex.jsonl`](scores-codex.jsonl) have the per-run checks. To rescore one (needs Docker):

~~~sh
node csv-task/cli.mjs score results/2026-12-20-one-sentence/runs/c-reader/01/report.py
~~~

*Run and written with AI assistance.*
