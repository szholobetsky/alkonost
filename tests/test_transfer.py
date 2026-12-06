"""transfer — Export / Import of an index (the generic part is the same test in every tool)."""
import io
import zipfile

import pytest

from alkonost import transfer


def zbytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_unpack_strips_the_top_folder_and_checks_what_is_needed(tmp_path):
    data = zbytes({"ix/meta.json": "{}", "ix/sub/a.bin": "x"})
    assert transfer.top_folder(data) == "ix"
    out = transfer.unpack(data, tmp_path / "new", strip_top="ix", require=("meta.json",))
    assert (out / "meta.json").is_file() and (out / "sub" / "a.bin").read_text() == "x"
    with pytest.raises(transfer.TransferError, match="missing"):
        transfer.unpack(data, tmp_path / "other", strip_top="ix", require=("triples.txt",))
    assert not (tmp_path / "other").exists()


def test_nothing_is_overwritten(tmp_path):
    (tmp_path / "ix").mkdir()
    with pytest.raises(transfer.TransferError, match="already exists"):
        transfer.unpack(zbytes({"ix/a": "1"}), tmp_path / "ix", strip_top="ix")


@pytest.mark.parametrize("bad", ["../evil.txt", "ix/../../evil.txt", "/abs.txt", "C:/win.txt"])
def test_unsafe_paths_refused_and_nothing_written(tmp_path, bad):
    data = zbytes({"ix/ok.txt": "1", bad: "2"})
    with pytest.raises(transfer.TransferError):
        transfer.unpack(data, tmp_path / "t" / "new")
    assert not (tmp_path / "t" / "new").exists() and not (tmp_path / "evil.txt").exists()
    assert not [p for p in (tmp_path / "t").glob(".import-*")] if (tmp_path / "t").exists() else True


def test_not_a_zip_and_names(tmp_path):
    with pytest.raises(transfer.TransferError, match="not a zip"):
        transfer.unpack(b"hello", tmp_path / "x")
    assert transfer.top_folder(zbytes({"a.txt": "1", "b/c": "2"})) is None
    for bad in ("", "..", "a/b", "a\\b", ".hidden"):
        with pytest.raises(transfer.TransferError):
            transfer.safe_name(bad)
    assert transfer.safe_name("sqlfluff-code_2") == "sqlfluff-code_2"


def test_inside(tmp_path):
    assert transfer.inside(tmp_path, "a") == str((tmp_path / "a").resolve())
    with pytest.raises(transfer.TransferError):
        transfer.inside(tmp_path / "a", str(tmp_path / "b"))
    with pytest.raises(transfer.TransferError):
        transfer.inside(tmp_path / "a", "../b")


def test_zip_folder_round_trip(tmp_path):
    src = tmp_path / "src"
    (src / "d").mkdir(parents=True)
    (src / "a.txt").write_text("A")
    (src / "d" / "b.txt").write_text("B")
    (src / "skip.me").write_text("S")
    buf = transfer.zip_folder(src, "top", skip={"skip.me"})
    out = transfer.unpack(buf.getvalue(), tmp_path / "back", strip_top="top")
    assert sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()) == ["a.txt", "d/b.txt"]


def imp(c, data, **form):
    return c.post("/api/transfer/import", data={"file": (io.BytesIO(data), "x.zip"), **form}, content_type="multipart/form-data")


def test_alkonost_glossary_export_import(tmp_path, monkeypatch):
    from alkonost import config as config_mod, discovery, flask_api
    monkeypatch.setattr(config_mod, "_config_dir", lambda: str(tmp_path / ".alkonost"))
    g = tmp_path / "a" / ".1bcoder" / "glossary" / "g1"
    g.mkdir(parents=True)
    (g / "glossary.md").write_text("- alias\n")
    (g / "alias.md").write_text("# alias\n")
    (tmp_path / "b" / ".1bcoder").mkdir(parents=True)
    c = flask_api.create_app(root=str(tmp_path)).test_client()
    lst = c.get("/api/transfer").get_json()
    assert [i["label"] for i in lst["items"]] == ["a / g1"]
    z = c.get(lst["items"][0]["url"]).data
    b = next(pid for pid, i in discovery.discover_projects(str(tmp_path), 6).items() if i["name"] == "b")
    r = imp(c, z, target=b).get_json()
    assert r["ok"] and (tmp_path / "b" / ".1bcoder" / "glossary" / "g1" / "alias.md").is_file()
    assert imp(c, z, target=b).status_code == 400
    assert imp(c, z, target="nope").status_code == 400

