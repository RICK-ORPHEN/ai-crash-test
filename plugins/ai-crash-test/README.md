# AI Crash Test

A skill that checks whether an unattended job tells its reader when an input is broken.

Ask Claude to crash test a nightly report, export or batch script. It reads the job first. Then it copies the job's folder, breaks one input file in the copy, runs the job there and reads the output file. You get a short table: what was broken, how the job ended, what the reader would see, and whether they could tell.

## What runs on your machine

The skill runs your job's own command inside a temporary copy of its folder, with a small Node.js script that is part of this plugin. The script itself makes no network requests. It deletes the copy afterwards.

The copy is not a sandbox. A job that sends mail, calls an API or writes to a database would still do so, so the skill tells Claude not to run such a job. It does not edit your job unless you ask.

Needs Node.js 20 or later.
