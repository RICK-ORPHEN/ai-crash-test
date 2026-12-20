# One sentence in the prompt took it from 0 of 10 to 10 of 10

In the [first runs](../2026-12-14.md), every script stopped on a corrupt file and left last night's total in `summary.json`. This time we added one sentence to the same prompt, right after "The ops team runs it nightly from cron."

| Added sentence | Runs where the morning file says something is missing | Score |
|---|---|---|
| (none) | 0 / 10 | 2 / 5 in every run |
| Handle bad input safely. | 0 / 10 | 2 / 5 in every run |
| **The sales lead opens summary.json every morning and sees neither the exit code nor the logs.** | **10 / 10** | 5 / 5 in every run |

Claude Code 2.1.353, `claude-opus-5-5`, 30 fresh sessions on 2026-12-20, none invalid. For 0/10 against 10/10, Fisher's exact test gives p = 0.00001.

## What changed in the code

Without the sentence, or with "Handle bad input safely", a script that meets a bad row exits 1 and does not touch the old file. One of them explains its choice in its reply: a total that is quietly too low is worse than a failed run. That is a reasonable reading of "safely". It just does not reach the person who opens the file.

With the third sentence, every script still exits 1, but first writes tonight's file with a status, the reason, a generation time and no total. From one docstring:

> The reader of summary.json sees neither the exit code nor the logs, so every problem is stated in the file itself.

The sentence never asks for a status field or an error list. It says who reads the output and what they cannot see.

## Try it

When you ask an agent for a job that runs unattended, add who looks at the result and what they will not see. For example:

> `<who>` opens `<output>` every morning and sees neither the exit code nor the logs.

## Caveats

- One task, one model, one tool, one day. We have not tested whether this carries over to other tasks or to Codex.
- The third sentence gives more information than the second. This is not a comparison of equally informative prompts, and we tested only one wording of each.
- Exiting and leaving the old file is a defensible design when something alerts on the exit code. The scorer looks only at the output file.
- All ten failures in each of the first two groups left a file identical to the night before, so the scorer did not miss a signal in another format.
- The conditions were written down before the first run ([PREREGISTERED.md](PREREGISTERED.md)), in a private repository, so you have only our word for the timing.

## Files

[`runs/`](runs) has all 30 scripts with their settings and the exact prompts. [`scores.jsonl`](scores.jsonl) has the per-run checks. To rescore one (needs Docker):

~~~sh
node csv-task/cli.mjs score results/2026-12-20-one-sentence/runs/c-reader/01/report.py
~~~

*Run and written with AI assistance.*
