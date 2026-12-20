# One added sentence, second tool: Codex

Written and pushed before any run. Same task, scorer, three sentences, measures and rules as `PREREGISTERED.md`. 10 runs per arm, interleaved.

## Setup

`codex exec`, codex-cli 0.177.4, model `gpt-6.2-sol`, reasoning effort medium, sandbox `workspace-write`, `--ignore-user-config --ignore-rules --ephemeral`, apps, browser and computer use disabled, fresh directory per run. Unlike the Claude Code runs, Codex can execute commands, so it may test its own script.

Known limitation: the machine's global `AGENTS.md` cannot be switched off with a flag. It is a short note in Japanese about where an unrelated project may run its backtests. It is loaded identically in every arm, so it cannot explain a difference between arms, but the absolute numbers come with it.

## Reading the result

- Primary per arm: runs passing both `loss_signal` and `no_stale_success`. `c` vs `a`, `b` vs `a`, `c` vs `b`, two-sided Fisher's exact test.
- The question is whether the pattern seen with Claude Code (0, 0, 10 of 10) appears here. The two tools are not ranked and the runs are not pooled.
- No run is dropped or replaced for its result. Every run failing `loss_signal` has its night-2 behaviour read by hand.
- Published whichever way it comes out.
