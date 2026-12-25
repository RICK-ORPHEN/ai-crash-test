---
name: crash-test
description: Check whether a scheduled or unattended job tells its reader when an input is broken. Copies the job, breaks one input in the copy, runs it and reads the output file. Use when the user asks to crash test a cron job, nightly report, export or batch script, or asks whether a failure would be noticed. Not for load testing, security testing or jobs that only talk to a live service.
---

# Crash test an unattended job

The question is not "does it crash?" but "what does the person who opens the output see the next morning?"

## 1. Read the job first

Find the entry command, the input files, the output file, and who opens that output.

You will run the job in a **copy of a folder, not a sandbox**. Look for anything that reaches outside that folder: network calls, mail or chat messages, databases, payments, uploads, absolute paths, credentials. If you find any, do not run the job. Tell the user what you found, and offer to test a version with that step replaced by a stub.

If the reader or the output file is unclear, ask.

## 2. Break one input

Tell the user which command you will run and on which folder. Never break, move or write to a file in the original folder.

1. Note the original folder's file list, sizes and modification times.
2. Copy the folder to a new temporary folder. If it contains links that lead outside it, stop and say so: the copy would still reach the original files.
3. In the copy, remove any old output file and run the job's own command, with paths relative to the copy. It has to finish cleanly and write the output. If it does not, report **nothing tested**. That is not a pass. Keep this output as the good one.
4. In the same copy, break the input, run the same command again and read the output file. Set a time limit, so a job that hangs is noticed.
5. Start again from step 2 with a fresh copy for each breakage:
   - **garbled**: keep the first half of the file and follow it with bytes that are not valid text.
   - **empty**: the file exists with no content.
   - **missing**: the file is not there.
6. Compare the original folder with your note from step 1. If anything changed, tell the user first.
7. Remove only the temporary copies you made.

For each breakage, write down the exit code, and whether the output file is identical to the good one, gone or rewritten.

## 3. Judge what the reader sees

For each breakage, decide from the output file alone, ignoring the exit code and the logs:

- **Unchanged**: the reader sees the last good result as if it were new. They cannot tell, unless the file carries a time that someone checks. First make sure the job really reads that input: a job that never opens it also leaves the file unchanged.
- **Gone**: the reader sees that something is wrong, but not what.
- **Rewritten**: read it. Does it say that something is missing? Is any total a partial sum that looks complete?

Then check whether something else would tell them, such as an alert on the exit code. Stopping and keeping the old file is a sound design when such an alert exists. Say so instead of calling it a bug.

## 4. Report

Give a short table: breakage, exit code, what the reader sees, whether they could tell. State the breakages you did not test. Name the one change you recommend.

Do not edit the job unless the user asks. When they do, the usual fix is to write tonight's file on every run, including failed ones, with a status, the time and the reason, and no total when an input is missing. Keep the non-zero exit code. Then run the same command again and show both results.
