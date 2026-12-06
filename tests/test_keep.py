"""The Keep page: which 1bcoder line each button runs (checked), the jobs of a project, the API."""
import json
import os
import shutil

import pytest

from conftest import FIXTURES
from alkonost import config as config_mod
from alkonost import keep as K
from alkonost import runner
from alkonost.flask_api import create_app


def _job(root, name, **kw):
    d = os.path.join(root, ".1bcoder", "keep", name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "job.json"), "w", encoding="utf-8") as f:
        json.dump(dict({"name": name, "kind": "started"}, **kw), f)


def test_jobs_lists_the_job_folders_by_name(tmp_path):
    root = str(tmp_path)
    assert K.jobs(root) == []
    _job(root, "b_run", note="400 tasks")
    _job(root, "a_run", kind="attached", log="runs/x.log")
    os.makedirs(os.path.join(root, ".1bcoder", "keep", "no_job_json"))
    os.makedirs(os.path.join(root, ".1bcoder", "keep", "bad name"))
    got = K.jobs(root)
    assert [j["name"] for j in got] == ["a_run", "b_run"]
    assert got[0]["log"] == "runs/x.log" and got[1]["note"] == "400 tasks"


def test_each_button_is_one_1bcoder_line(tmp_path):
    root = str(tmp_path)
    _job(root, "att", kind="attached", log="C:/logs/run.log")
    c = lambda **b: K.command(b, root)
    assert c(cmd="list") == "/flow keep list"
    assert c(cmd="status", name="job1") == "/flow keep status job1"
    assert c(cmd="drain", name="job1") == "/flow keep drain job1"
    assert c(cmd="drain", name="job1", template="T3") == "/flow keep drain job1 T3"
    assert c(cmd="drain", file="runs/x.log") == "/flow keep drain runs/x.log"
    assert c(cmd="tail", name="job1", lines="20") == "/tail .1bcoder/keep/job1/log.txt 20"
    assert c(cmd="tail", name="att") == "/tail C:/logs/run.log 40"          # an attached job: its own log
    assert c(cmd="tail", file="runs/x.log", lines="5") == "/tail runs/x.log 5"
    assert c(cmd="stop", name="job1") == "/flow keep stop job1 -y"
    assert c(cmd="delete", name="job1") == "/flow keep delete job1 -y"
    assert c(cmd="attach", name="j", file="runs/x.log") == "/flow keep attach j runs/x.log"
    assert c(cmd="attach", name="j", file="runs/x.log", note="200 tasks") == '/flow keep attach j runs/x.log --note "200 tasks"'
    assert c(cmd="start", name="j", command="python run.py --n 3", note="3 steps", progress=r"step (\d+)/(\d+)") == \
        r'/flow keep start j --note "3 steps" --progress "step (\d+)/(\d+)" -- python run.py --n 3'
    assert c(cmd="ask", name="j", question=" where\nare we? ") == "/flow keep j where are we?"
    assert c(cmd="agent", name="j", question="is anything wrong?") == "/agent keep_process Job j: is anything wrong?"


@pytest.mark.parametrize("body", [
    {"cmd": "watch", "name": "j"},                         # a loop that never ends by itself: not a button
    {"cmd": "rm"},
    {"cmd": "status"},                                     # no job
    {"cmd": "status", "name": "two words"},
    {"cmd": "status", "name": "j\n/run x"},
    {"cmd": "drain"},
    {"cmd": "drain", "name": "j", "template": "3"},
    {"cmd": "tail", "file": "x.log", "lines": "abc"},
    {"cmd": "tail"},
    {"cmd": "attach", "name": "j"},                        # no log file
    {"cmd": "attach", "name": "j", "file": "a.log\n/run rm"},
    {"cmd": "attach", "name": "j", "file": "a.log", "note": 'say "hi"'},
    {"cmd": "start", "name": "j"},                         # no command
    {"cmd": "start", "name": "j", "command": "a\nb"},
    {"cmd": "ask", "name": "j", "question": "  "},
])
def test_what_is_refused(tmp_path, body):
    with pytest.raises(K.KeepError):
        K.command(body, str(tmp_path))


def test_keep_cmd_template(tmp_path):
    fname = runner.ensure_script(str(tmp_path), "keep_cmd")
    text = open(os.path.join(str(tmp_path), ".1bcoder", "scripts", fname), encoding="utf-8").read()
    assert text == "{{line}}\n"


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


def _pid(client, name="proj_a"):
    return next(p["id"] for p in client.get("/api/projects").get_json() if p["name"] == name)


def test_api_jobs_and_run(client, monkeypatch):
    pid = _pid(client)
    _job(os.path.join(client._root, "proj_a"), "train")
    assert [j["name"] for j in client.get(f"/api/keep/jobs?project={pid}").get_json()["jobs"]] == ["train"]
    calls = []
    monkeypatch.setattr(runner, "launch", lambda root, action, params: calls.append((action, params)) or "K1")
    r = client.post(f"/api/keep/run?project={pid}", json={"cmd": "status", "name": "train"}).get_json()
    assert r == {"launch_id": "K1", "line": "/flow keep status train"}
    assert calls == [("keep_cmd", {"line": "/flow keep status train"})]
    assert client.post(f"/api/keep/run?project={pid}", json={"cmd": "watch", "name": "train"}).status_code == 400
    assert client.post("/api/keep/run?project=nope", json={"cmd": "list"}).status_code == 404


WIFI = {"iface": "Wi-Fi", "kind": "wifi", "ip": "192.168.1.50"}


def _exposed_client(client, monkeypatch, rows):
    from alkonost import netguard
    monkeypatch.setattr(netguard.Guard, "rows", lambda self, bind: list(rows))
    client.application.config["NETGUARD_BIND"] = "0.0.0.0"
    return client


def test_no_launch_while_visible_on_an_unmarked_network_without_a_password(client, monkeypatch):
    """vyrii's Scheduler rule, for every alkonost launch: 403 need_auth; looking stays open."""
    pid = _pid(client)
    _exposed_client(client, monkeypatch, [WIFI])
    started = []
    monkeypatch.setattr(runner, "_launch_cmd", lambda *a, **k: started.append(a) or "X")
    r = client.post(f"/api/keep/run?project={pid}", json={"cmd": "list"})
    assert r.status_code == 403 and r.get_json()["need_auth"] and started == []
    r = client.post(f"/api/flow_help?project={pid}", json={"flow": "keep"})
    assert r.status_code == 403 and r.get_json()["need_auth"]
    assert client.get(f"/api/keep/jobs?project={pid}").status_code == 200          # reading is not refused


def test_launch_allowed_on_a_marked_network_or_with_a_password(client, monkeypatch, tmp_path):
    from alkonost import settings as settings_mod
    pid = _pid(client)
    _exposed_client(client, monkeypatch, [WIFI])
    monkeypatch.setattr(settings_mod, "resolve_runtime", lambda root: {"host": "", "model": "m"})
    monkeypatch.setattr(runner, "_LOG_DIR", str(tmp_path / "logs"))
    started = []
    monkeypatch.setattr(runner, "_launch_cmd", lambda root, cmd, launch_id=None: started.append(cmd) or "K2")
    assert client.post("/api/netguard/trust", json={"ips": [WIFI["ip"]]}).status_code == 200
    r = client.post(f"/api/keep/run?project={pid}", json={"cmd": "list"})
    assert r.status_code == 200 and r.get_json()["launch_id"] == "K2" and len(started) == 1
    client.post("/api/netguard/trust", json={"clear": True})
    assert client.post(f"/api/keep/run?project={pid}", json={"cmd": "list"}).status_code == 403
    import base64
    client.post("/api/netguard/password", json={"user": "me", "password": "pw"})
    hdr = {"Authorization": "Basic " + base64.b64encode(b"me:pw").decode()}
    r = client.post(f"/api/keep/run?project={pid}", json={"cmd": "list"}, headers=hdr)
    assert r.status_code == 200 and len(started) == 2


def test_this_machine_alone_never_needs_a_password(client, monkeypatch):
    pid = _pid(client)
    calls = []
    monkeypatch.setattr(runner, "launch", lambda root, action, params: calls.append(action) or "K3")
    assert client.post(f"/api/keep/run?project={pid}", json={"cmd": "list"}).status_code == 200   # bind 127.0.0.1
