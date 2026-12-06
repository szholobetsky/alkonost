"""The plan's QUESTIONS (1bcoder --question): read, answered in the plan files; the specs' contract
inputs; the launches that propose answers and write the contract (the 1bcoder process is not run)."""
import os
import shutil

import pytest

from conftest import FIXTURES
from alkonost import clarify
from alkonost import config as config_mod
from alkonost import runner as runner_mod
from alkonost.flask_api import create_app

NODE = """# Users

## 1. Login

Users log in.

QUESTIONS:
- How is the users table named?
ANSWER: T_USER
- How many seconds does an active session live?
- Can input_1 be larger than LIMIT_1?
"""


def test_questions_and_answers():
    qs = clarify.questions(NODE)
    assert [(q["q"], q["answer"]) for q in qs] == [
        ("How is the users table named?", "T_USER"),
        ("How many seconds does an active session live?", None)]
    assert clarify.questions("x\n\nQUESTIONS:\nNONE\n") == []
    assert clarify.questions("## 1. Help\n\nQuestions about orders go to the shop.\n") == []


def test_set_answer_inserts_replaces_and_clears():
    once = clarify.set_answer_text(NODE, 1, "900")
    assert "live?\nANSWER: 900" in once
    twice = clarify.set_answer_text(once, 0, "T_USERS")
    assert [q["answer"] for q in clarify.questions(twice)] == ["T_USERS", "900"]
    cleared = clarify.set_answer_text(twice, 1, "")
    assert [q["answer"] for q in clarify.questions(cleared)] == ["T_USERS", None]
    one_line = clarify.set_answer_text("x\n\nQUESTIONS: Guests may buy?\n", 0, "no")
    assert "QUESTIONS:\nGuests may buy?\nANSWER: no" in one_line


def test_spec_inputs_and_flags(tmp_path):
    adir = str(tmp_path / "agreement" / "p")
    assert clarify.spec_flags(adir) == ""
    clarify.save_spec_inputs(adir, instruction="Python, Flask", project_dir="C:/app")
    got = clarify.read_spec_inputs(adir)
    assert got["instruction"].strip() == "Python, Flask" and got["project_dir"] == "C:/app"
    flags = clarify.spec_flags(adir)
    assert f'--instruction "{os.path.join(adir, "instruction.md")}"' in flags and '--project "C:/app"' in flags


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config_mod, "_config_dir", lambda: str(tmp_path / ".alkonost"))
    root = tmp_path / "fixtures"
    shutil.copytree(FIXTURES, root)
    app = create_app(root=str(root), max_depth=6)
    app.testing = True
    with app.test_client() as c:
        c._root = str(root)
        yield c


def _proj(client):
    p = next(p for p in client.get("/api/projects").get_json() if p["name"] == "proj_a")
    plan_dir = os.path.join(p["root"], ".1bcoder", "planMD", "plan1")
    return p["id"], p["root"], plan_dir


def test_questions_route_and_answer(client):
    pid, root, plan_dir = _proj(client)
    with open(os.path.join(plan_dir, "item_9.md"), "w", encoding="utf-8") as f:
        f.write(NODE)
    adir = clarify.agreement_dir(root, "plan1")
    os.makedirs(adir, exist_ok=True)
    with open(os.path.join(adir, "proposals.json"), "w", encoding="utf-8") as f:
        f.write('{"9": {"How many seconds does an active session live?": ["600", "900"]}}')
    qs = client.get(f"/api/plan/questions?project={pid}&plan=plan1").get_json()["questions"]
    mine = [q for q in qs if q["node"] == "9"]
    assert [q["proposals"] for q in mine] == [[], ["600", "900"]]
    r = client.post(f"/api/plan/answer?project={pid}&plan=plan1", json={"node": "9", "n": 1, "answer": "900"})
    assert r.get_json() == {"ok": True}
    assert "live?\nANSWER: 900" in open(os.path.join(plan_dir, "item_9.md"), encoding="utf-8").read()
    bad = client.post(f"/api/plan/answer?project={pid}&plan=plan1", json={"node": "../x", "n": 0, "answer": "a"})
    assert bad.status_code == 400


def test_launches_carry_the_contract_inputs(client, monkeypatch):
    pid, root, _plan_dir = _proj(client)
    seen = []
    monkeypatch.setattr(runner_mod, "launch", lambda r, action, params: seen.append((action, params)) or "id1")
    r = client.post(f"/api/spec/contract/generate?project={pid}&plan=plan1",
                    json={"instruction": "Delphi forms, logic in Oracle packages", "project_dir": "D:/old"})
    assert r.get_json() == {"launch_id": "id1"}
    action, params = seen[-1]
    assert action == "spec_contract" and '--project "D:/old"' in params["extra"] and "--instruction" in params["extra"]
    client.post(f"/api/spec/generate?project={pid}&plan=plan1", json={})
    assert seen[-1][0] == "spec_generate" and "--instruction" in seen[-1][1]["extra"]
    client.post(f"/api/plan/propose?project={pid}&plan=plan1", json={})
    assert seen[-1] == ("plan_clarify_propose", {"plan": "plan1"})
    client.post(f"/api/spec/contract?project={pid}&plan=plan1", json={"contract": "MY CONTRACT"})
    got = client.get(f"/api/spec/contract?project={pid}&plan=plan1").get_json()
    assert got["contract"].strip() == "MY CONTRACT" and "Oracle" in got["instruction"]


def test_the_new_scripts_render():
    for key in ("spec_contract", "plan_clarify_propose"):
        assert key in runner_mod._TEMPLATES
    assert "--redo --yes" in runner_mod._TEMPLATES["spec_contract"][1]
