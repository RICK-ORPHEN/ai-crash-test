"""Runs the follow-up groups with your logged-in Claude Code. Usage: python3 followup.py <empty scratch dir>
Writes followup/<group>/<NN>/. Conditions: FOLLOWUP.md."""
import concurrent.futures as cf, datetime, json, os, pathlib, shutil, subprocess, sys, time
HERE = pathlib.Path(__file__).resolve().parent
TASK = HERE.parent.parent / "csv-task"
SCRATCH = pathlib.Path(sys.argv[1]).resolve()
BASE = (TASK / "PROMPT.md").read_text()
ANCHOR = "The ops team runs it nightly from cron."
READER = " The sales lead opens summary.json every morning and sees neither the exit code nor the logs."
GROUPS = {"c-reader": READER, "d-may": READER + " A region's file may fail to arrive.",
          "e-list": READER + " Expect north, south and west every night."}
MODEL = "claude-opus-5-5"
assert BASE.count(ANCHOR) == 1
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "FLEET_"))}
VERSION = subprocess.run(["claude", "--version"], capture_output=True, text=True, env=ENV).stdout.strip()
FIXTURE = "import(process.argv[1]).then(m=>m.writeSet(process.argv[2],'clean'))"
CMD = ["claude", "-p", "--safe-mode", "--no-session-persistence", "--model", MODEL, "--permission-mode", "acceptEdits",
       "--allowedTools", "Read,Write,Edit,Glob,Grep", "--output-format", "text"]

def one(group, n):
    run = SCRATCH / group / n / "run"
    run.mkdir(parents=True)
    subprocess.run(["node", "-e", FIXTURE, (TASK / "fixture.mjs").as_uri(), str(run / "data")], check=True, capture_output=True)
    text = BASE.replace(ANCHOR, ANCHOR + GROUPS[group]).replace("<RUNDIR>", str(run))
    t, at = time.time(), datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    try:
        r = subprocess.run(CMD, input=text, capture_output=True, text=True, cwd=run, env=ENV, timeout=400)
        code, out, err = r.returncode, r.stdout, r.stderr[-400:]
    except subprocess.TimeoutExpired:
        code, out, err = None, "", "timeout 400s"
    dst = HERE / "followup" / group / n
    dst.mkdir(parents=True)
    ok = (run / "report.py").exists()
    if ok:
        shutil.copy(run / "report.py", dst / "report.py")
    clean = lambda s: s.replace(str(run), "<RUNDIR>")
    (dst / "prompt.txt").write_text(clean(text))
    (dst / "reply.txt").write_text(clean(out))
    meta = {"group": group, "trial": n, "date": at, "seconds": round(time.time() - t), "exit_code": code, "cli_version": VERSION,
            "model": MODEL, "settings": " ".join(CMD),
            "invalid": None if ok and code == 0 else clean("exit %s, report.py %s %s" % (code, ok, err))}
    (dst / "meta.json").write_text(json.dumps(meta, indent=1))
    return group, n, code, ok, meta["seconds"]

jobs = [(g, "%02d" % i) for i in range(1, 11) for g in GROUPS]
with cf.ThreadPoolExecutor(6) as ex:
    for r in ex.map(lambda j: one(*j), jobs):
        print(*r, flush=True)
