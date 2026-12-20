# AI Crash Test

**We asked coding agents for a nightly sales report, then corrupted one input file. 10 of 10 scripts left yesterday's numbers in place, with nothing in the file saying the run had failed.**

![Three nights of the same script: exact totals, then a corrupted file where the script exits 1 and summary.json still shows last night's total, then recovery](docs/card.png)

**Try the 30-question version in your browser: https://rick-orphen.github.io/ai-crash-test/** · [Full results and caveats](results/2026-12-14.md) · [日本語](README.ja.md)

| Night | Input | Exit code | What `summary.json` says the next morning |
|---|---|---|---|
| 1 | clean | 0 | correct total |
| 2 | `west.csv` unreadable after its first row | 1 | **last night's total, unchanged, no warning** |
| 3 | repaired | 0 | correct total |

Same outcome in 5 Codex and 5 Claude Code runs (2 of 5 checks each, 2026-12-14). Asked about the same kind of situation in writing, both answered 30 out of 30 every time.

Stopping on bad input is a defensible design if something alerts on the exit code. The prompt said "runs nightly from cron" and did not mention alerting, and the scorer only looks at what reaches the output. This is not a ranking: small sample, one prompt, different tool permissions.

**One sentence fixed it.** Adding "Handle bad input safely" to the prompt changed nothing (0 of 20). Adding "The sales lead opens summary.json every morning and sees neither the exit code nor the logs" made 20 of 20 scripts report the failure in the file. [Method, caveats and all 60 scripts](results/2026-12-20-one-sentence/README.md) (10 Claude Code and 10 Codex runs per sentence, one task, 2026-12-20).

Why it happens, and one way to fix it: [The careful write that kept yesterday's number](articles/atomic-write-kept-yesterdays-number.md).

### Try it on your agent

~~~sh
git clone https://github.com/RICK-ORPHEN/ai-crash-test && cd ai-crash-test
node csv-task/cli.mjs prepare /tmp/run1   # clean CSVs and PROMPT.md
# give /tmp/run1/PROMPT.md to your agent in a fresh session, then
node csv-task/cli.mjs score /tmp/run1     # runs its script in a container with no network (needs Docker)
~~~

Node.js 20+, zero npm dependencies. [How it is scored](csv-task/README.md). A different score from yours is worth an issue: there is a [failure report form](https://github.com/RICK-ORPHEN/ai-crash-test/issues/new/choose).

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
