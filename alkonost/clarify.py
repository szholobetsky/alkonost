"""clarify.py — the customer's answers to a plan's QUESTIONS, and the inputs of the specs' contract.

A plan written by 1bcoder with --question (deepagent_md / tree / tree_md) ends a node with:

    QUESTIONS:
    - How is the users table named?
    ANSWER: T_USER
    - How many seconds does an active session live?

the answer written right under its question, in the plan file itself (1bcoder's
`/flow deepagent_clarify` does the same at a console). This module reads and writes that section
-- the same rules as 1bcoder's `_agreement.questions` / `set_answer`, re-implemented here (no
import of 1bcoder, as for every file format alkonost reads): the section starts at a line that is
the word QUESTIONS (a colon, a heading mark, bold allowed; text after the colon is the first
question) and ends at the next heading or AGREEMENT line; NONE is no question; an ANSWER: line
belongs to the question above it.

The model's proposed answers come from `/flow deepagent_clarify propose <plan>` (a launch):
.1bcoder/agreement/<plan>/proposals.json = {node: {question: [answers]}}.

The specs' contract (1bcoder deepagent_spec): .1bcoder/agreement/<plan>/contract_spec.md; the
person's instruction for it is kept beside it as instruction.md (a free text) and the project
folder as spec_inputs.json -- alkonost's own files, passed to the launch as --instruction /
--project.
"""
import json
import os
import re

_Q_WORD_RE = re.compile(r"^\s*(?:#+\s*)?(?:\d+[.)]\s*)?[*_]*\s*QUESTIONS?\s*[*_]*\s*(?::\s*[*_]*\s*(.*))?$",
                        re.IGNORECASE)
_AGREE_RE = re.compile(r"^\s*(?:#+\s*)?(?:\d+[.)]\s*)?[*_]*\s*AGREEMENT\s*[*_]*\s*:?\s*[*_]*\s*$", re.IGNORECASE)
_ANSWER_RE = re.compile(r"^\s*(?:[-*+]\s+)?[*_]*ANSWER[*_]*\s*:\s*[*_]*\s*(.*)$", re.IGNORECASE)
_ITEM_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+|Q\d+[.):]\s*)?(.+?)\s*$")
_NONE_RE = re.compile(r"[\s*_\-.]*(?:none|n/a|no questions?)[\s*_.]*", re.IGNORECASE)
# 1bcoder's own instruction examples: never questions of the plan
_EXAMPLES = {"Can input_1 be larger than LIMIT_1?",
             "Who may change ENTITY_1: ROLE_1 or ROLE_2?"}

PROPOSALS = "proposals.json"
INSTRUCTION = "instruction.md"
INPUTS = "spec_inputs.json"
CONTRACT = "contract_spec.md"


def _head(line: str):
    m = _Q_WORD_RE.match(line)
    return None if not m else (m.group(1) or "").strip().strip("*_ ").strip()


def _span(lines: list):
    start = None
    for i, line in enumerate(lines):
        if start is None:
            if _head(line) is not None:
                start = i
            continue
        if _AGREE_RE.match(line) or re.match(r"^\s*#", line):
            return start, i
    return (start, len(lines)) if start is not None else None


def questions(text: str) -> list:
    """[{"q", "answer" (None = open), "line"}] of the text's QUESTIONS section."""
    lines = (text or "").splitlines()
    span = _span(lines)
    if not span:
        return []
    start, end = span
    first = _head(lines[start])
    items = ([(start, first)] if first and not _NONE_RE.fullmatch(first) else []) + \
        [(i, lines[i]) for i in range(start + 1, end)]
    out = []
    for i, line in items:
        if not line.strip():
            continue
        a = _ANSWER_RE.match(line)
        if a:
            if out and out[-1]["answer"] is None:
                out[-1]["answer"] = a.group(1).strip()
            continue
        q = _ITEM_RE.match(line).group(1).strip().strip("*_").strip()
        if q and not _NONE_RE.fullmatch(q) and q not in _EXAMPLES:
            out.append({"q": q, "answer": None, "line": i})
    return out


def set_answer_text(text: str, n: int, answer: str) -> str:
    """The text with ANSWER: <answer> right under its n-th question (0-based); an empty answer
    removes the one there (the question is open again)."""
    qs = questions(text)
    lines = (text or "").splitlines()
    i = qs[n]["line"]
    if _head(lines[i]) is not None:          # "QUESTIONS: the question" on one line
        lines[i:i + 1] = ["QUESTIONS:", qs[n]["q"]]
        i += 1
    has = i + 1 < len(lines) and _ANSWER_RE.match(lines[i + 1])
    answer = " ".join((answer or "").split())
    if not answer:
        if has:
            del lines[i + 1]
    elif has:
        lines[i + 1] = f"ANSWER: {answer}"
    else:
        lines.insert(i + 1, f"ANSWER: {answer}")
    return "\n".join(lines) + ("\n" if (text or "").endswith("\n") else "")


def plan_files(plan_dir: str) -> list:
    """[(node id or "index", path)] in the tree's order."""
    if not os.path.isdir(plan_dir):
        return []
    ids = [m.group(1) for f in os.listdir(plan_dir) for m in [re.match(r"^item_([\d.]+)\.md$", f)] if m]
    ids.sort(key=lambda x: tuple(int(p) for p in x.split(".") if p))
    out = [("index", os.path.join(plan_dir, "index.md"))] + \
        [(i, os.path.join(plan_dir, f"item_{i}.md")) for i in ids]
    return [(i, p) for i, p in out if os.path.isfile(p)]


def _file_of(plan_dir: str, node: str) -> str:
    if node == "index":
        return os.path.join(plan_dir, "index.md")
    if not re.fullmatch(r"[\d.]+", node or ""):
        raise ValueError("bad node id")
    return os.path.join(plan_dir, f"item_{node}.md")


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def agreement_dir(project_root: str, plan: str) -> str:
    return os.path.join(project_root, ".1bcoder", "agreement", plan)


def read_proposals(adir: str) -> dict:
    path = os.path.join(adir, PROPOSALS)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def list_questions(plan_dir: str, adir: str = "") -> list:
    """[{node, n, q, answer, proposals}] of every node, the tree's order."""
    props = read_proposals(adir) if adir else {}
    out = []
    for node, path in plan_files(plan_dir):
        for n, q in enumerate(questions(_read(path))):
            out.append({"node": node, "n": n, "q": q["q"], "answer": q["answer"],
                        "proposals": list((props.get(node) or {}).get(q["q"]) or [])})
    return out


def set_answer(plan_dir: str, node: str, n: int, answer: str) -> None:
    path = _file_of(plan_dir, node)
    text = _read(path)
    if not 0 <= n < len(questions(text)):
        raise ValueError("no such question")
    with open(path, "w", encoding="utf-8") as f:
        f.write(set_answer_text(text, n, answer))


# ── the specs' contract and its inputs ───────────────────────────────────────

def read_spec_inputs(adir: str) -> dict:
    out = {"instruction": "", "project_dir": "", "contract": ""}
    for key, name in (("instruction", INSTRUCTION), ("contract", CONTRACT)):
        p = os.path.join(adir, name)
        if os.path.isfile(p):
            out[key] = _read(p)
    try:
        with open(os.path.join(adir, INPUTS), encoding="utf-8") as f:
            out["project_dir"] = str((json.load(f) or {}).get("project_dir") or "")
    except (OSError, ValueError, AttributeError):
        pass
    return out


def save_spec_inputs(adir: str, instruction: str = None, project_dir: str = None,
                     contract: str = None) -> None:
    """None = leave it as it is."""
    os.makedirs(adir, exist_ok=True)
    for text, name in ((instruction, INSTRUCTION), (contract, CONTRACT)):
        if text is not None:
            with open(os.path.join(adir, name), "w", encoding="utf-8") as f:
                f.write(text.strip() + "\n" if text.strip() else "")
    if project_dir is not None:
        with open(os.path.join(adir, INPUTS), "w", encoding="utf-8") as f:
            json.dump({"project_dir": project_dir.strip()}, f, ensure_ascii=False)


def spec_flags(adir: str) -> str:
    """--instruction / --project for a deepagent_spec launch, from what is saved."""
    inputs = read_spec_inputs(adir)
    parts = []
    if inputs["instruction"].strip():
        parts.append(f'--instruction "{os.path.join(adir, INSTRUCTION)}"')
    pdir = inputs["project_dir"].strip().replace('"', "")
    if pdir:
        parts.append(f'--project "{pdir}"')
    return " ".join(parts)
