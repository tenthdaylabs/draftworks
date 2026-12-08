import json
import os

import draftworks


def test_new_validate_draw_quantities(tmp_path, capsys):
    spec = str(tmp_path / "house with space.json")
    assert draftworks.main(["new", "house_30x40", spec]) == 0
    assert draftworks.main(["validate", spec]) == 0
    assert draftworks.main(["quantities", spec]) == 0
    assert "Built-up area" in capsys.readouterr().out
    out = str(tmp_path / "out dir")
    assert draftworks.main(["draw", spec, out, "--units", "ft"]) == 0
    files = set(os.listdir(os.path.join(out, "drawings")))
    assert {"GF.svg", "GF.dxf", "F1.svg", "F1.dxf", "site.svg", "site.dxf"} <= files
    assert os.path.isfile(os.path.join(out, "quantities.csv"))


def test_validate_fails_on_errors(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"kind": "bridge", "spans": [-1]}))
    assert draftworks.main(["validate", str(p)]) == 1
    assert draftworks.main(["build", str(p), str(tmp_path / "o")]) == 1
