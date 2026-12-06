import os

from conftest import FIXTURES, PROJ_A, PROJ_B
from alkonost import discovery


def test_discover_projects_finds_both_projects():
    projects = discovery.discover_projects(FIXTURES, max_depth=6)
    roots = {info["root"] for info in projects.values()}
    assert os.path.abspath(PROJ_A) in roots
    assert os.path.abspath(PROJ_B) in roots


def test_discover_projects_prunes_node_modules():
    projects = discovery.discover_projects(FIXTURES, max_depth=6)
    names = {info["name"] for info in projects.values()}
    assert "node_modules" not in names
    assert len(projects) == 2


def test_discover_projects_respects_max_depth():
    # ignored/node_modules/.1bcoder is 3 levels below FIXTURES; a max_depth
    # of 0 must not even find proj_a/proj_b's .1bcoder (1 level below).
    projects = discovery.discover_projects(FIXTURES, max_depth=0)
    assert projects == {}


def test_project_id_is_stable():
    a1 = discovery.project_id(PROJ_A)
    a2 = discovery.project_id(PROJ_A)
    assert a1 == a2
    assert a1 != discovery.project_id(PROJ_B)


def test_list_plans_sparse_vs_full():
    plans_a = {p["name"]: p for p in discovery.list_plans(PROJ_A)}
    assert plans_a["plan1"]["has_spec"] is True
    assert plans_a["plan1"]["has_tasks"] is True
    assert plans_a["plan1"]["task_count"] == 4

    plans_b = {p["name"]: p for p in discovery.list_plans(PROJ_B)}
    assert plans_b["plan2"]["has_spec"] is False
    assert plans_b["plan2"]["has_tasks"] is False


def test_discover_projects_skips_temp_and_appdata(tmp_path):
    # leftovers of tests (tmpXXXX/.1bcoder) under Temp / AppData are not projects
    for rel in ("real/.1bcoder", "AppData/Local/Temp/tmpabc/.1bcoder", "Temp/tmpdef/.1bcoder"):
        (tmp_path / rel).mkdir(parents=True)
    roots = {p["name"] for p in discovery.discover_projects(str(tmp_path), max_depth=6).values()}
    assert roots == {"real"}


def test_a_project_carries_its_path_from_the_scan_root(tmp_path):
    for rel in (".", "exp1/work", "exp2/work"):
        os.makedirs(os.path.join(str(tmp_path), rel, ".1bcoder"), exist_ok=True)
    got = sorted(p["rel"] for p in discovery.discover_projects(str(tmp_path), max_depth=6).values())
    assert got == [".", "exp1/work", "exp2/work"]          # two "work" projects told apart


def test_api_lists_the_scan_root_first_then_by_path(tmp_path, monkeypatch):
    from alkonost import config as config_mod
    from alkonost.flask_api import create_app
    monkeypatch.setattr(config_mod, "_config_dir", lambda: str(tmp_path / ".alkonost"))
    root = tmp_path / "start"
    for rel in ("zeta", ".", "Alpha/work"):
        os.makedirs(os.path.join(str(root), rel, ".1bcoder"), exist_ok=True)
    app = create_app(root=str(root), max_depth=6)
    app.testing = True
    rels = [p["rel"] for p in app.test_client().get("/api/projects").get_json()]
    assert rels == [".", "Alpha/work", "zeta"]
