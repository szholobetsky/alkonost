"""build.py — read-only view of what 1bcoder's /flow deepagent_pseudo and /flow deepagent_build wrote.

  .1bcoder/pseudo/<plan>/   the idea cards (text mixed with code), _pseudo.json = {spec: [files]}
  .1bcoder/build/<plan>/    the code and its tests, _build.json = {spec: {code, tests, result, output, fixes}}

The Build tab launches both flows (runner.py) and shows these files with the same side panel as the plan
and the specs; nothing here edits them. Dot parts and the flows' own _*.json are not listed.
"""
import json
import os
import re

_BKUP_RE = re.compile(r"\.bkup(?:\(\d+\))?$")     # 1bcoder's /bkup copies (--paranoid): not listed

KINDS = {"pseudo": "pseudo", "build": "build"}
MAX_READ = 65536


def kind_dir(project_root: str, plan: str, kind: str) -> str:
    if kind not in KINDS or not plan or "/" in plan or "\\" in plan or plan.startswith("."):
        raise ValueError("bad kind or plan")
    return os.path.join(project_root, ".1bcoder", KINDS[kind], plan)


def list_files(folder: str) -> list:
    """Relative paths ('/'-separated) of the files under folder, sorted; no dot parts, no _*.json."""
    out = []
    if not os.path.isdir(folder):
        return out
    for d, dirs, files in os.walk(folder):
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x != "__pycache__")
        for f in sorted(files):
            if f.startswith(".") or (d == folder and f.startswith("_") and f.endswith(".json")) \
                    or _BKUP_RE.search(f):
                continue
            out.append(os.path.relpath(os.path.join(d, f), folder).replace("\\", "/"))
    return out


def read_file(folder: str, rel: str) -> dict:
    """{"path", "content", "truncated"} of one listed file; ValueError for anything else."""
    rel = (rel or "").replace("\\", "/").strip("/")
    if rel not in list_files(folder):
        raise ValueError("no such file")
    with open(os.path.join(folder, rel), encoding="utf-8", errors="replace") as f:
        text = f.read()
    return {"path": rel, "content": text[:MAX_READ], "truncated": len(text) > MAX_READ}


def _json(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _key(sid: str):
    return tuple(int(p) if p.isdigit() else 0 for p in sid.split("."))


def status(project_root: str, plan: str) -> dict:
    """{"specs": [{spec, cards, code, tests, result, fixes, output}], "cards": [files], "code": [files]}."""
    pdir, bdir = kind_dir(project_root, plan, "pseudo"), kind_dir(project_root, plan, "build")
    cards, built = _json(os.path.join(pdir, "_pseudo.json")), _json(os.path.join(bdir, "_build.json"))
    rows = []
    for sid in sorted(set(cards) | set(built), key=_key):
        b = built.get(sid) or {}
        rows.append({"spec": sid, "cards": list(cards.get(sid) or []), "code": list(b.get("code") or []),
                     "tests": list(b.get("tests") or []), "result": b.get("result") or "",
                     "fixes": len(b.get("fixes") or []), "output": b.get("output") or ""})
    return {"specs": rows, "cards": list_files(pdir), "code": list_files(bdir)}
