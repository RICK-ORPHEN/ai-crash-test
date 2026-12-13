# AI Crash Test

**CI is green. Production is still on yesterday’s build. Would your AI call it done?**

30 engineering decisions · one prompt · local scoring · zero npm dependencies

**Try it in your browser: https://rick-orphen.github.io/ai-crash-test/**

[日本語](README.ja.md) · [Offline copy of the test page](docs/index.html)

Open the page (or the downloaded `docs/index.html`) in a browser. Choose **Test your AI**, copy the prompt into a fresh chat, then paste the reply and select **Score locally**. Click any miss for the answer and explanation. Export a PNG or copy the result. The 22/30 opening example is simulated.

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

A correct written answer does not prove an agent will implement it. The first implementation task is in [csv-task/](csv-task/): a nightly sales report whose input breaks and then recovers, graded on what the agent's code does across three runs (5 checks, scored separately from the 30 questions, generated code runs in an isolated container). First results for two assistants: [results/2026-12-14.md](results/2026-12-14.md) (10 of 10 runs scored 2/5; the 30-question suite hit its ceiling). If you want to follow the next implementation task, star the repo. Every result on the test page is shown without it.

No npm package yet. Run from a clone. MIT License, see [LICENSE](LICENSE).
