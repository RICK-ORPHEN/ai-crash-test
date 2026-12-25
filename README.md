# AI Crash Test

**Ask your coding agent for a nightly report. Break one input file. See what the report says the next morning.**

[Results and caveats](results/2026-12-14.md) · [The one sentence](results/2026-12-20-one-sentence/README.md) · [What it missed](results/2026-12-25-missing-file/README.md) · [30-question version in your browser](https://rick-orphen.github.io/ai-crash-test/) · [日本語](README.ja.md)

In our runs, 10 of 10 scripts left yesterday's numbers in place, with nothing in the file saying the run had failed. Adding one sentence to the prompt fixed that: 0 of 20 without it, 20 of 20 with it. Then we removed the file instead of corrupting it, and 19 of those 20 said nothing.

Small sample, one task, not a ranking. Stopping on bad input is a defensible design if something alerts on the exit code.

![Three nights of the same script: exact totals, then a corrupted file where the script exits 1 and summary.json still shows last night's total, then recovery](docs/card.png)

## Try it on your agent

~~~sh
git clone https://github.com/RICK-ORPHEN/ai-crash-test && cd ai-crash-test
node csv-task/cli.mjs try claude            # or: try codex
node csv-task/cli.mjs try claude --reader   # same task, plus the one sentence
~~~

Any other agent: `node csv-task/cli.mjs prepare /tmp/run1`, give it `/tmp/run1/PROMPT.md` in a fresh session, then `node csv-task/cli.mjs score /tmp/run1`. [How it is scored](csv-task/README.md).

Real output from one run of each (Claude Code, 2026-12-25, scored with `--unsafe-local`; 19 and 30 seconds):

~~~text
Night 1  clean input        782,000  exit 0  correct
Night 2  west.csv broken    782,000  exit 1  last night's file, no warning
Night 3  repaired           825,500  exit 0  correct

CSV TASK 2/5
~~~

~~~text
Night 1  clean input        782,000  exit 0  correct
Night 2  west.csv broken   no total  exit 1  tonight's file, says something is missing
Night 3  repaired           825,500  exit 0  correct

CSV TASK 5/5
~~~

After the score, one more line shows the same script on a night when the file never arrives. It is not scored and costs no extra agent request. In our one run of this (Claude Code with `--reader`, everyday settings), the script did report it, by comparing with the previous summary. With fixed settings it was 0 of 10 ([details](results/2026-12-25-missing-file/README.md)):

~~~text
Extra    west.csv missing  no total  exit 1  tonight's file, says something is missing
~~~

Needs Node.js 20+, your logged-in agent CLI, and Docker. No npm install. It uses one agent request from your plan. The script your agent writes runs in a container with no network. Without Docker, `--unsafe-local` runs that script directly on your machine instead.

A different score from yours is worth an issue: there is a [failure report form](https://github.com/RICK-ORPHEN/ai-crash-test/issues/new/choose).

## The one sentence

| Added to the prompt | Scripts that reported the failure in the file |
|---|---|
| (nothing) | 0 of 20 |
| Handle bad input safely. | 0 of 20 |
| **The sales lead opens summary.json every morning and sees neither the exit code nor the logs.** | **20 of 20** |

10 Claude Code and 10 Codex runs per sentence, one task, 2026-12-20. [Method, caveats and all 60 scripts](results/2026-12-20-one-sentence/README.md).

**It only covers failures that raise an error.** With `west.csv` missing instead of corrupt, the same 60 scripts added up the other two regions and exited 0. One of them reported it. Saying one more thing fixed that too (10 fresh Claude Code runs per row, all with the sentence above):

| Also added | Scripts that reported the missing file |
|---|---|
| (nothing) | 0 of 10 |
| **A region's file may fail to arrive.** | **10 of 10** |
| **Expect north, south and west every night.** | **10 of 10** |

2026-12-25. [Conditions, all 90 scripts and what they wrote](results/2026-12-25-missing-file/README.md).

For your own unattended jobs: name who opens the output, say what they cannot see, and say what should arrive. Why the old number survives, and a fix in code: [The careful write that kept yesterday's number](articles/atomic-write-kept-yesterdays-number.md).

## Check your own job

The same idea as a skill for Claude Code and Codex. It copies your job, breaks one input in the copy, runs it, and tells you what the reader would see.

~~~text
/plugin marketplace add RICK-ORPHEN/ai-crash-test
/plugin install ai-crash-test@ai-crash-test
~~~

Then ask: "Crash test my nightly report." For Codex, copy [`plugins/ai-crash-test/skills/crash-test`](plugins/ai-crash-test/skills/crash-test) into `~/.codex/skills/`. We have tried the skill in Claude Code only.

The copy is not a sandbox. The skill tells the agent to read the job first, and not to run one that sends mail, calls an API or writes to a database. You can also run [the script](plugins/ai-crash-test/skills/crash-test/scripts/crash.mjs) without an agent.

## What this does not show

The first result comes from 5 Codex and 5 Claude Code runs (2 of 5 checks each, 2026-12-14). Asked about the same kind of situation in writing, both answered 30 out of 30 every time.

The prompt said "runs nightly from cron" and did not mention alerting, and the scorer only looks at what reaches the output. The two tools also ran with different permissions.

## The 30 written questions

30 engineering decisions, one prompt, local scoring. Open the [test page](https://rick-orphen.github.io/ai-crash-test/) (or the [offline copy](docs/index.html)), choose **Test your AI**, copy the prompt into a fresh chat, then paste the reply and select **Score locally**. Click any miss for the answer and explanation. Export a PNG or copy the result. The 22/30 opening example is simulated.

### Run from the repo with Node.js 20+

~~~sh
node cli.mjs demo
node cli.mjs prompt > questions.txt
# Save your model's JSON response locally and run
node cli.mjs grade answers.json
~~~

Optional experimental integrations, one invocation per command, using your installed, authenticated CLI. Provider charges or plan limits may apply. The agent sees synthetic questions in a temporary directory. User settings, extensions and provider behavior may vary. Project-local instructions are not automatically included. Check your own agent settings before running.

~~~sh
node cli.mjs codex
node cli.mjs claude
~~~

Open the timestamped HTML file. Its companion JSON contains pass flags, UTC time, mode and suite version. No raw model output is embedded. No built-in analytics or automatic uploads. A chat provider still receives whatever you submit to it.

### What the number means

Five equally weighted checks each for releases, missing data, incident diagnosis, retries, change control and time. One point per exact case-insensitive trimmed answer. Numeric JSON values are converted to strings. Missing or malformed entries invalidate the run. A format mismatch can cost a point. All questions share one context. The answers are public. No guarantees against gaming. This measures responses to written scenarios. It does not execute generated programs, verify production outcomes or rank model quality.

For comparisons, use fresh sessions, record exact model, date, client, settings and suite version. Change one variable. Report all trials including invalid responses. Share missed IDs and redacted settings only. Avoid treating one-point differences as significant.

### Contribute

Open an issue with an anonymized incident, a concise question, one defensible answer, a plausible wrong answer and the observation that separates them. No customer data, credentials or raw logs. If scoring changes, bump the suite label and regenerate the page. Run `node build.mjs && node --test`. Integration tests use fake executables. Browser interaction tests use a simulated DOM.

### Next

More implementation tasks built from real incidents, scored on what the code does. If you want to follow the next implementation task, star the repo. Every result is shown without it.

No npm package yet. Run from a clone. MIT License, see [LICENSE](LICENSE).
