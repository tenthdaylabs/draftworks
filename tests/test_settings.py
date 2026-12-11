"""Settings made under the old name, Draftworks, still work."""
from shared import blender, settings


def test_new_name_is_read(monkeypatch):
    monkeypatch.delenv("DRAFTWORKS_PORT", raising=False)
    monkeypatch.setenv("SHEETZERO_PORT", "8801")
    assert settings.env("PORT") == ("8801", "SHEETZERO_PORT")


def test_old_name_still_works(monkeypatch):
    monkeypatch.delenv("SHEETZERO_PROJECTS", raising=False)
    monkeypatch.setenv("DRAFTWORKS_PROJECTS", "/tmp/old-projects")
    assert settings.env("PROJECTS") == ("/tmp/old-projects", "DRAFTWORKS_PROJECTS")


def test_new_name_wins_when_both_are_set(monkeypatch):
    monkeypatch.setenv("SHEETZERO_PORT", "8802")
    monkeypatch.setenv("DRAFTWORKS_PORT", "8803")
    assert settings.env("PORT")[0] == "8802"


def test_nothing_set(monkeypatch):
    monkeypatch.delenv("SHEETZERO_BLENDER", raising=False)
    monkeypatch.delenv("DRAFTWORKS_BLENDER", raising=False)
    assert settings.env("BLENDER") == ("", "")


def test_blender_path_under_the_old_name_is_tried(monkeypatch, tmp_path):
    monkeypatch.delenv("SHEETZERO_BLENDER", raising=False)
    monkeypatch.setenv("DRAFTWORKS_BLENDER", str(tmp_path / "no-such-blender"))
    found = blender.find({})
    text = " ".join([str(found.get("label", ""))] + [str(n) for n in found.get("notes", [])])
    assert "DRAFTWORKS_BLENDER" in text or found.get("how") == "DRAFTWORKS_BLENDER" or found.get("ok")
