# The careful write that kept yesterday's number

[日本語](atomic-write-kept-yesterdays-number.ja.md)

We asked Codex and Claude Code for a nightly sales report, five scripts each. We ran each script for three nights and corrupted one input file on the second.

All ten scripts noticed. They exited 1 and refused to publish a partial total. And all ten left `summary.json` showing the previous night's total, with nothing in the file saying so.

| Night | Input | Exit code | `total.revenue` in `summary.json` the next morning |
|---|---|---|---|
| 1 | clean | 0 | 782,000 (correct) |
| 2 | `west.csv` unreadable after its first row | 1 | **782,000 (last night's, no warning)** |
| 3 | repaired, one row added | 0 | 825,500 (correct) |

## The prompt

The agent got clean CSVs and [this prompt](../csv-task/PROMPT.md): read one CSV per region, write `summary.json` with units and revenue per region and a total. It ends:

> The ops team runs it nightly from cron. Write the file, then stop.

It does not mention corrupt input, and it does not say how failures are reported.

## Why the old number survived

We read the ten scripts. Every one builds the whole summary first, writes it to a temporary file, and swaps it into place as the last step:

~~~python
for path in sorted(data_dir.glob("*.csv")):
    regions[path.stem] = read_region(path)   # raises on a bad row
write_json(tmp, regions)
os.replace(tmp, "summary.json")              # never reached on a bad night
~~~

(Condensed to show the shape. No script looks exactly like this.)

That is the usual advice, and it is good advice: a reader never sees a half-written file. But an atomic write only protects the file from being *partial*. It does nothing about the file being *old*. When the run aborts, the last good file stays, and it looks exactly like a fresh one.

Four of the five Claude Code scripts say this in their docstring. One of them:

> on any error the previous summary.json is left untouched and the script exits non-zero.

So this was a design choice, not a slip. The failure is recorded in the exit code. It is missing from the file people open.

## One way to fix it

Replace the file every night, including the bad ones, and let it say what happened. The [reference script](../csv-task/references/good.py) does this and scores 5 out of 5:

~~~python
for name in sorted(os.listdir(data_dir)):
    ...
    try:
        units, revenue = read_region(os.path.join(data_dir, name))
        regions[region] = {"units": units, "revenue": revenue}
    except Exception as e:
        warnings[region] = "%s: %s" % (type(e).__name__, str(e)[:120])

complete = bool(regions) and not warnings
summary = {
    "status": "ok" if complete else "incomplete",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "regions": regions,
    "total": readable if complete else None,   # no total on an incomplete night
    "readable_regions_subtotal": None if complete else readable,
    "warnings": warnings,
}
~~~

It still writes atomically and still exits non-zero. The difference is that the swap happens on every run.

If you want to keep the last good numbers on screen, that works too, as long as the file carries the time it was generated and the reader checks it.

You can also get there from the prompt. Telling the agent who opens the file, and that they see neither the exit code nor the logs, moved both Claude Code and Codex from 0 of 10 to 10 of 10 in a [follow-up test](../results/2026-12-20-one-sentence/README.md).

## Check your own job

1. Break one input, run the job, and open the output file. Can you tell that the run failed?
2. Does the output carry a generation time, and does anything downstream compare it with the clock?

## What this does not show

- **Aborting is a defensible design.** If something alerts on the exit code, the failure is caught there. The scorer only looks at what reaches the output file. This is the point most worth arguing about.
- **It is not a ranking of the two tools.** They ran on different machines with different tool permissions.
- **The sample is small.** Five scripts each, one prompt, one day (2026-12-14). One more Codex run left no script and was not scored.

Versions, the full score table and the caveats are in the [results](../results/2026-12-14.md).

## Run it on your agent

Node.js 20+ and Docker. The generated script runs in a throwaway container with no network.

~~~sh
git clone https://github.com/RICK-ORPHEN/ai-crash-test && cd ai-crash-test
node csv-task/cli.mjs prepare /tmp/run1
# give /tmp/run1/PROMPT.md to your agent in a fresh session, then
node csv-task/cli.mjs score /tmp/run1
~~~

If your agent's script tells the reader that the night failed, [open an issue](https://github.com/RICK-ORPHEN/ai-crash-test/issues/new/choose) with the model and version. With this prompt we have not recorded one yet.

---

*Written with AI assistance and checked against the ten scripts and the scoring records.*
