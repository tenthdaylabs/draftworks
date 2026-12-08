"""Deliberately bad inputs. Each must be stopped by the rules with at least one error.
Used by the tests and by scripts/evaluate.py."""
import copy

from shared import generate


def _b(**kw):
    return generate.generate("building", kw)


def _r(**kw):
    return generate.generate("bridge", kw)


def _edit(spec, fn):
    s = copy.deepcopy(spec)
    fn(s)
    return s


HOUSE = generate.generate("building", {})
BRIDGE = generate.generate("bridge", {})


def _set(path, value):
    def f(s):
        o = s
        for k in path[:-1]:
            o = o[k]
        o[path[-1]] = value
    return f


BAD = [
    ("not an object", [1, 2, 3], "spec"),
    ("no kind", {"name": "x"}, "kind"),
    ("unknown kind", {"kind": "tower"}, "kind"),
    ("no storeys", _edit(HOUSE, _set(["storeys"], [])), "storeys"),
    ("footprint of two points", _edit(HOUSE, _set(["footprint"], [[0, 0], [5, 0]])), "footprint"),
    ("self-crossing footprint", _edit(HOUSE, _set(["footprint"], [[0, 0], [10, 10], [10, 0], [0, 10]])), "footprint"),
    ("storey height as text", _edit(HOUSE, _set(["storeys", 0, "height"], "three")), "storey_height"),
    ("negative storey height", _edit(HOUSE, _set(["storeys", 0, "height"], -3)), "storey_height"),
    ("storeys overlap", _edit(HOUSE, _set(["storeys", 1, "elevation"], 1.0)), "storey_order"),
    ("slab thicker than storey", _edit(HOUSE, _set(["storeys", 0, "slab_thickness"], 0.9)), "opening_height"),
    ("duplicate wall id", _edit(HOUSE, lambda s: s["walls"].append(dict(s["walls"][0]))), "wall_id"),
    ("wall on missing storey", _edit(HOUSE, _set(["walls", 0, "storey"], "F9")), "wall_storey"),
    ("exterior walls out of order", _edit(HOUSE, lambda s: s["walls"].insert(1, s["walls"].pop(2))), "wall_loop"),
    ("opening on missing wall", _edit(HOUSE, _set(["openings", 0, "wall"], "nope")), "opening_wall"),
    ("opening past wall end", _edit(HOUSE, _set(["openings", 0, "offset"], 9.8)), "opening_fit"),
    ("opening taller than wall", _edit(HOUSE, _set(["openings", 0, "height"], 3.5)), "opening_height"),
    ("overlapping openings", _edit(HOUSE, lambda s: s["openings"].append(dict(s["openings"][0]))), "opening_overlap"),
    ("unknown fill type", _edit(HOUSE, _set(["openings", 0, "fill"], {"type": "hatch"})), "structure"),
    ("unknown room usage", _edit(HOUSE, _set(["rooms", 0, "usage"], "garage")), "structure"),
    ("stair outside footprint", _edit(HOUSE, _set(["stairs", 0, "origin"], [50, 50])), "stair_fit"),
    ("gable on L footprint", _edit(_b(roof="gable"), _set(["footprint"], [[0, 0], [10, 0], [10, 5], [5, 5], [5, 9.5], [0, 9.5]])), "gable"),
    ("house of 4 by 4 m", _b(width=4, depth=4), None),
    ("building over plot", _b(plot_width=8, plot_depth=12, setback_front=1, setback_rear=1, setback_left=1, setback_right=1), "setback_left"),
    ("setbacks fill the plot", _b(plot_width=10, plot_depth=12, setback_left=6, setback_right=6), "setbacks"),
    ("negative setback", _edit(_b(plot_width=12, plot_depth=12), _set(["plot", "setbacks", "front"], -1)), "structure"),
    ("no spans", _r(spans=[]), "spans"),
    ("negative span", _r(spans=[20, -5]), "spans"),
    ("span as text", _edit(BRIDGE, _set(["spans"], ["30m"])), "spans"),
    ("unknown bridge type", _edit(BRIDGE, _set(["type"], "arch")), "type"),
    ("zero lanes", _edit(BRIDGE, _set(["lanes"], 0)), "lanes"),
    ("half a lane", _edit(BRIDGE, _set(["lanes"], 1.5)), "lanes"),
    ("cable-stayed with two spans", _r(type="cable_stayed", spans=[100, 100]), "cable_spans"),
    ("girders missing", _edit(BRIDGE, lambda s: s.pop("girders")), "structure"),
    ("truss panel longer than half span", _edit(_r(type="truss", spans=[40]), _set(["truss", "panel"], 30)), "truss_panel"),
    ("unknown crossing", _edit(BRIDGE, _set(["crossing"], "canyon")), "structure"),
    ("span of 2000 m", _r(spans=[2000]), "spans"),
]
