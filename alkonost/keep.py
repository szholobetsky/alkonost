"""keep.py - the Keep page: 1bcoder's `/flow keep` (keeping a long run) behind buttons.

Nothing here measures or reads a log: the digest, the log's structure (Drain-lite), its rhythm and the
model's answer all come from 1bcoder itself, launched like every other alkonost button (runner.launch,
the `keep_cmd` template = one line). This module only
  - lists the jobs of a project by name (`.1bcoder/keep/<name>/job.json`, the file 1bcoder writes), and
  - turns a button + the form's fields into that one 1bcoder line, checked (one line, a job name of
    plain characters, nothing that would end the line or start another command).

Nothing runs by itself and nothing runs periodically (the author): every launch is a button pressed.
`/flow keep watch` is left out for that reason - it is a loop that never ends by itself.
"""
import json
import os
import re

NAME = re.compile(r"[A-Za-z0-9_.\-]{1,64}")
TEMPLATE = re.compile(r"T\d{1,4}")
COMMANDS = ("list", "status", "drain", "tail", "attach", "start", "stop", "delete", "ask", "agent")


class KeepError(ValueError):
    pass


def keep_dir(project_root: str) -> str:
    return os.path.join(project_root, ".1bcoder", "keep")


def jobs(project_root: str) -> list:
    """The project's jobs: name, kind (started / attached), log, note, command - as job.json has them.
    Their state (running, finished, quiet ...) is 1bcoder's to tell (the Status button), not ours."""
    out = []
    d = keep_dir(project_root)
    if not os.path.isdir(d):
        return out
    for name in sorted(os.listdir(d)):
        path = os.path.join(d, name, "job.json")
        if not NAME.fullmatch(name) or not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                j = json.load(f)
        except (OSError, ValueError):
            j = {}
        out.append({"name": name, "kind": j.get("kind") or "", "log": j.get("log") or "",
                    "note": j.get("note") or "", "cmd": j.get("cmd") or ""})
    return out


def _one_line(value, what: str, required: bool = False) -> str:
    v = str(value if value is not None else "").strip()
    if "\n" in v or "\r" in v:
        raise KeepError(f"{what} must be one line")
    if required and not v:
        raise KeepError(f"{what} is required")
    return v


def _name(body: dict) -> str:
    n = _one_line(body.get("name"), "the job's name", required=True)
    if not NAME.fullmatch(n):
        raise KeepError("a job's name is letters, digits, _ . - (no spaces)")
    return n


def _quoted(value, what: str) -> str:
    """A --note / --progress value: one line, no double quote (1bcoder's option reader stops at it)."""
    v = _one_line(value, what)
    if '"' in v:
        raise KeepError(f"{what} cannot hold a double quote")
    return v


def _log_of(project_root: str, name: str) -> str:
    """The log file of a job: job.json's `log` (an attached one), else the started job's own log.txt."""
    for j in jobs(project_root):
        if j["name"] == name and j["log"]:
            return j["log"]
    return f".1bcoder/keep/{name}/log.txt"            # forward slashes: one form on every system


def command(body: dict, project_root: str) -> str:
    """The one 1bcoder line a Keep button runs, or KeepError."""
    cmd = (body.get("cmd") or "").strip()
    if cmd not in COMMANDS:
        raise KeepError(f"unknown keep command: {cmd!r}")
    if cmd == "list":
        return "/flow keep list"
    if cmd == "drain":
        target = _one_line(body.get("file"), "the file") if not (body.get("name") or "").strip() else _name(body)
        if not target:
            raise KeepError("drain needs a job or a file")
        t = _one_line(body.get("template"), "the template")
        if t and not TEMPLATE.fullmatch(t):
            raise KeepError("a template is T and its number, e.g. T3")
        return f"/flow keep drain {target}" + (f" {t}" if t else "")
    if cmd == "tail":                                  # the job's log when a job is named, else the file
        path = (_log_of(project_root, _name(body)) if (body.get("name") or "").strip()
                else _one_line(body.get("file"), "the file", required=True))
        n = _one_line(body.get("lines"), "the number of lines") or "40"
        if not n.isdigit() or not 1 <= int(n) <= 2000:
            raise KeepError("lines is a whole number from 1 to 2000")
        return f"/tail {path} {int(n)}"
    name = _name(body)
    if cmd == "status":
        return f"/flow keep status {name}"
    if cmd == "stop":
        return f"/flow keep stop {name} -y"           # the page asked already; no console reads [y/N]
    if cmd == "delete":                                # 1bcoder refuses a running job; an attached log stays
        return f"/flow keep delete {name} -y"         # the page asked already
    if cmd == "attach":
        log = _one_line(body.get("file"), "the log file", required=True)
        note = _quoted(body.get("note"), "the note")
        return f"/flow keep attach {name} {log}" + (f' --note "{note}"' if note else "")
    if cmd == "start":
        run = _one_line(body.get("command"), "the command", required=True)
        note = _quoted(body.get("note"), "the note")
        prog = _quoted(body.get("progress"), "the progress pattern")
        return (f"/flow keep start {name}" + (f' --note "{note}"' if note else "")
                + (f' --progress "{prog}"' if prog else "") + f" -- {run}")
    q = re.sub(r"\s+", " ", str(body.get("question") or "")).strip()   # a pasted question may hold line breaks
    if not q:
        raise KeepError("the question is empty")
    if cmd == "ask":                                   # the flow: one model call over the digest
        return f"/flow keep {name} {q}"
    return f"/agent keep_process Job {name}: {q}"      # the agent: the model searches the log itself
