"""The Build tab: the idea cards (.1bcoder/pseudo/<plan>/) and the code + tests (.1bcoder/build/<plan>/) read,
never written; the launches of deepagent_pseudo / deepagent_build (the 1bcoder process is not run)."""
import json
import os
import shutil

import pytest

from conftest import FIXTURES
from alkonost import build
from alkonost import config as config_mod
from alkonost import runner as runner_mod
from alkonost.flask_api import create_app


def _fill(root):
    p = os.path.join(root, ".1bcoder", "pseudo", "plan1")
    b = os.path.join(root, ".1bcoder", "build", "plan1")
    os.makedirs(os.path.join(p, "templates"))
    os.makedirs(os.path.join(b, "tests"))
    open(os.path.join(p, "app.py"), "w").write("## spec 1.1\nadd_stock(item_id) -> None\n")
    open(os.path.join(p, "templates", "a.html"), "w").write("## spec 1.1\nthe form\n")
    json.dump({"1.1": ["app.py", "templates/a.html"], "1.2": ["app.py"]}, open(os.path.join(p, "_pseudo.json"), "w"))
    open(os.path.join(b, "app.py"), "w").write("def add_stock(item_id):\n    pass\n")
    open(os.path.join(b, "tests", "test_app.py"), "w").write("def test_x():\n    pass\n")
    os.makedirs(os.path.join(b, ".pytest_cache"))
    open(os.path.join(b, ".pytest_cache", "x"), "w").write("x")
    json.dump({"1.1": {"code": ["app.py"], "tests": ["tests/test_app.py"], "result": "failed",
                       "output": "no such table", "fixes": [{"files": ["app.py"], "result": "failed"}]}},
              open(os.path.join(b, "_build.json"), "w"))
    return p, b


def test_status_and_files(tmp_path):
    p, b = _fill(str(tmp_path))
    got = build.status(str(tmp_path), "plan1")
    assert [r["spec"] for r in got["specs"]] == ["1.1", "1.2"]
    first = got["specs"][0]
    assert first["cards"] == ["app.py", "templates/a.html"] and first["result"] == "failed" and first["fixes"] == 1
    assert got["specs"][1]["code"] == [] and got["specs"][1]["result"] == ""
    assert got["code"] == ["app.py", "tests/test_app.py"]                 # no dot folder, no _build.json
    assert build.read_file(b, "tests/test_app.py")["content"].startswith("def test_x")
    for bad in ("../x", "_build.json", ".pytest_cache/x", "nope.py"):
        with pytest.raises(ValueError):
            build.read_file(b, bad)
    with pytest.raises(ValueError):
        build.kind_dir(str(tmp_path), "../plan1", "build")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config_mod, "_config_dir", lambda: str(tmp_path / ".alkonost"))
    root = tmp_path / "fixtures"
    shutil.copytree(FIXTURES, root)
    app = create_app(root=str(root), max_depth=6)
    app.testing = True
    with app.test_client() as c:
        yield c


def test_routes(client, monkeypatch):
    p = next(p for p in client.get("/api/projects").get_json() if p["name"] == "proj_a")
    _fill(p["root"])
    pid = p["id"]
    got = client.get(f"/api/build/status?project={pid}&plan=plan1").get_json()
    assert got["specs"][0]["tests"] == ["tests/test_app.py"]
    f = client.get(f"/api/build/file?project={pid}&plan=plan1&kind=pseudo&path=app.py").get_json()
    assert "add_stock" in f["content"]
    assert client.get(f"/api/build/file?project={pid}&plan=plan1&kind=build&path=../x").status_code == 400
    seen = []
    monkeypatch.setattr(runner_mod, "launch", lambda r, action, params: seen.append((action, params)) or "id1")
    client.post(f"/api/build/run?project={pid}&plan=plan1", json={"step": "pseudo", "extra": "--max 1"})
    assert seen[-1] == ("build_pseudo", {"plan": "plan1", "extra": "--max 1"})
    client.post(f"/api/build/run?project={pid}&plan=plan1",
                json={"step": "code", "test_cmd": 'python -m pytest "-q"', "fix": 9})
    assert seen[-1] == ("build_code", {"plan": "plan1", "extra": '--test-cmd "python -m pytest -q" --fix 5'})
    assert client.post(f"/api/build/run?project={pid}&plan=plan1", json={"step": "x"}).status_code == 400
    assert "build_code" in runner_mod._TEMPLATES and "build_pseudo" in runner_mod._TEMPLATES
