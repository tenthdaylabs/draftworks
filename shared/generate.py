"""Turn a short list of parameters into a full design spec. Pure Python."""
from .rules import WALL_T, carriageway_min

BUILDING_DEFAULTS = {
    "width": 10.0, "depth": 9.5, "floors": 2, "floor_height": 3.0, "plinth": 0.45,
    "roof": "flat", "parapet": 1.0, "wall_color": "#E6E9E4", "accent_color": "#4F6D7A",
    "window_width": 1.5, "sunshades": True,
    # Plot. Leave plot_width or plot_depth empty (None or 0) for no plot. No setback or FSI
    # numbers are built in: they differ by city and plot size, so the user types them.
    "plot_width": None, "plot_depth": None, "setback_front": 0.0, "setback_rear": 0.0,
    "setback_left": 0.0, "setback_right": 0.0, "road": "front", "coverage_limit": None, "fsi_limit": None,
}
BRIDGE_DEFAULTS = {
    "type": "girder", "spans": [25, 30, 25], "lanes": 2, "footpath": 1.5, "clearance": 5.5,
    "crossing": "road", "pier": "hammerhead",
}


def r3(x):
    return round(float(x), 3)


def generate(kind, params, name=None):
    if kind == "building":
        return building({**BUILDING_DEFAULTS, **(params or {})}, name)
    if kind == "bridge":
        return bridge({**BRIDGE_DEFAULTS, **(params or {})}, name)
    raise ValueError("kind must be building or bridge")


def building(p, name=None):
    W, D = float(p["width"]), float(p["depth"])
    n = max(1, int(p["floors"]))
    H = float(p["floor_height"])
    # Back row: kitchen or study | stair bay | bath. Same as 0.35 W and 0.65 W for widths of about
    # 7.7 to 10.7 m; narrower and wider houses keep a usable stair bay and kitchen.
    sb = min(max(0.3 * W, 2.3), 3.2)
    bw = min(max(0.35 * W, 1.8), 3.5)
    if W - sb - bw < 2.6:
        bw = max(1.8, W - sb - 2.6)
    xs2 = r3(W - bw)
    xs1 = r3(max(0.5, xs2 - sb))
    ys = r3(0.48 * D)                        # front / back split
    lobby = 1.2
    storeys, walls, openings, rooms, stairs = [], [], [], [], []
    ww = float(p["window_width"])

    def wall(st, wid, a, b, typ):
        walls.append({"id": "%s_%s" % (st, wid), "storey": st, "start": [r3(a[0]), r3(a[1])],
                      "end": [r3(b[0]), r3(b[1])], "type": typ})

    def opening(st, wid, offset, width, height, sill, fill):
        openings.append({"wall": "%s_%s" % (st, wid), "offset": r3(offset), "sill": r3(sill),
                         "width": r3(width), "height": r3(height), "fill": fill})

    def window(st, wid, a, b, wall_len=None, flip=False):
        """Centre a window on the stretch a..b (measured from the wall start)."""
        seg = b - a
        w = min(ww, seg - 1.0)
        if w < 0.6:
            return
        off = a + (seg - w) / 2.0
        if flip:
            off = wall_len - off - w
        opening(st, wid, off, w, 1.2, 0.9, {"type": "window"})

    def room(st, nm, usage, x0, y0, x1, y1):
        rooms.append({"storey": st, "name": nm, "usage": usage,
                      "polygon": [[r3(x0), r3(y0)], [r3(x1), r3(y0)], [r3(x1), r3(y1)], [r3(x0), r3(y1)]]})

    for i in range(n):
        st = "GF" if i == 0 else "F%d" % i
        storeys.append({"name": st, "elevation": r3(p["plinth"] + i * H), "height": H, "slab_thickness": 0.15})
        xf = r3(min(max(0.6 * W, xs1 + 1.65), W - 2.6)) if i == 0 else r3(min(max(0.5 * W, xs1 + 1.15), xs2 - 1.15))   # front row split
        # exterior walls: S (front, y=0) runs +x, E runs +y, N runs -x, Wst runs -y
        wall(st, "S", (0, 0), (W, 0), "ext")
        wall(st, "E", (W, 0), (W, D), "ext")
        wall(st, "N", (W, D), (0, D), "ext")
        wall(st, "W", (0, D), (0, 0), "ext")
        wall(st, "mid", (0, ys), (W, ys), "int")
        wall(st, "front", (xf, 0), (xf, ys), "int")
        wall(st, "back1", (xs1, ys), (xs1, D), "int")
        wall(st, "back2", (xs2, ys), (xs2, D), "int")
        if i == 0:
            room(st, "Living", "habitable", 0, 0, xf, ys)
            room(st, "Bedroom 1", "habitable", xf, 0, W, ys)
            room(st, "Kitchen", "kitchen", 0, ys, xs1, D)
            opening(st, "S", xf * 0.5 - 0.5, 1.0, 2.1, 0, {"type": "door", "main": True})
            window(st, "S", 0, xf * 0.5 - 0.5)
            window(st, "S", xf * 0.5 + 0.5, xf)
            opening(st, "mid", 0.5, 0.9, 2.1, 0, {"type": "door"})                 # living to kitchen
            opening(st, "front", ys - 1.25, 0.9, 2.1, 0, {"type": "door"})        # living to bedroom 1
            if xf - xs1 - 0.5 >= 0.8:
                opening(st, "mid", xs1 + 0.25, min(1.4, xf - xs1 - 0.5), 2.1, 0, {"type": "arch"})  # living to stair lobby
        else:
            room(st, "Bedroom %d" % (2 * i), "habitable", 0, 0, xf, ys)
            room(st, "Bedroom %d" % (2 * i + 1), "habitable", xf, 0, W, ys)
            room(st, "Study", "habitable", 0, ys, xs1, D)
            window(st, "S", 0, xf)
            opening(st, "mid", xs1 + 0.2, 0.9, 2.1, 0, {"type": "door"})            # lobby to left bedroom
            opening(st, "mid", xf + 0.2, 0.9, 2.1, 0, {"type": "door"})             # lobby to right bedroom
            opening(st, "back1", 0.15, 0.9, 2.1, 0, {"type": "door"})               # lobby to study
        room(st, "Stair", "circulation", xs1, ys, xs2, D)
        room(st, "Bath and utility", "wet", xs2, ys, W, D)
        window(st, "S", xf, W)
        opening(st, "mid", xs2 + 0.4, 0.75, 2.1, 0, {"type": "door"})               # bedroom to bath
        window(st, "E", 0, ys)
        opening(st, "E", ys + (D - ys) / 2 - 0.3, 0.6, 0.6, 1.5, {"type": "vent"})
        # north wall runs from x=W to x=0, so offsets are measured from the east end
        opening(st, "N", (W - xs2) + (xs2 - xs1) / 2 - 0.45, 0.9, 1.0, 1.3, {"type": "window"})   # stair window
        window(st, "N", W - xs1, W)                                                  # kitchen / study
        window(st, "W", 0, D - ys)                                                   # kitchen / study side (wall runs from y=D)
        window(st, "W", D - ys, D)                                                   # living / bedroom side
        if i < n - 1:
            stairs.append({"storey": st, "type": "dogleg",
                           "origin": [r3(xs1 + 0.1), r3(ys + lobby)],
                           "size": [r3(xs2 - xs1 - 0.2), r3(D - ys - lobby - 0.15)]})
    nwin = sum(1 for o in openings if o["fill"]["type"] in ("window", "vent"))
    ndoor = sum(1 for o in openings if o["fill"]["type"] == "door")
    spec = {
        "kind": "building", "name": name or ("House G+%d" % (n - 1) if n > 1 else "House, ground floor"),
        "units": "m", "params": p,
        "footprint": [[0, 0], [r3(W), 0], [r3(W), r3(D)], [0, r3(D)]],
        "storeys": storeys, "walls": walls, "openings": openings, "rooms": rooms, "stairs": stairs,
        "roof": {"type": p["roof"], "parapet_height": float(p["parapet"]), "overhang": 0.5, "pitch": 25},
        "finish": {"wall": p["wall_color"], "accent": p["accent_color"], "sunshades": bool(p["sunshades"])},
        "acceptance": {"storey_count": n, "window_count": nwin, "door_count": ndoor,
                       "footprint": [r3(W + 0.23), r3(D + 0.23)], "ground_contact": True},
    }
    pw, pd = p.get("plot_width"), p.get("plot_depth")
    if pw and pd:
        sbk = {k: float(p.get("setback_" + k) or 0) for k in ("front", "rear", "left", "right")}
        e = WALL_T["ext"] / 2
        avail = float(pw) - sbk["left"] - sbk["right"]
        # building sits on the front setback line, centred between the side setbacks
        ox = -e - sbk["left"] - (avail - (W + 2 * e)) / 2
        oy = -e - sbk["front"]
        lim = {"coverage": _opt(p.get("coverage_limit")), "fsi": _opt(p.get("fsi_limit"))}
        spec["plot"] = {"width": float(pw), "depth": float(pd), "origin": [r3(ox), r3(oy)], "setbacks": sbk,
                        "road": p.get("road") or "front", "limits": lim}
    return spec


def _opt(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def bridge(p, name=None):
    spans = [float(x) for x in p["spans"]]
    lanes = int(p["lanes"])
    t = p["type"]
    L = max(spans) if spans else 0.0         # bad input still gives a spec, so the rules can say what is wrong
    cw = float(p.get("carriageway") or carriageway_min(lanes))
    fp = float(p["footpath"])
    width = cw + 2 * fp + 2 * 0.45
    s = {
        "kind": "bridge", "name": name or {"girder": "Girder flyover", "truss": "Truss bridge",
                                           "cable_stayed": "Cable-stayed bridge"}.get(t, "Bridge"),
        "units": "m", "params": p, "type": t, "spans": spans, "lanes": lanes,
        "carriageway": r3(cw), "footpath": fp, "barrier": 0.45, "clearance": float(p["clearance"]),
        "crossing": p["crossing"], "deck": {"thickness": 0.25},
        "piers": {"type": p["pier"]},
        "acceptance": {"total_length": r3(sum(spans)), "deck_width": r3(width),
                       "span_count": len(spans), "min_clearance": float(p["clearance"]), "ground_contact": True},
    }
    if t == "girder":
        depth = max(0.9, round((0.040 if len(spans) == 1 else 0.032) * L + 0.249, 1))
        s["girders"] = {"count": max(3, int(round(width / 2.8)) + 1), "depth": depth, "width": 0.5}
    elif t == "truss":
        depth = max(4.5, round(L / 8.0, 1))
        L = max(L, 1.0)
        s["truss"] = {"depth": depth, "panel": r3(L / max(4, 2 * round(L / (2 * depth * 0.9)))), "pattern": "warren"}
    else:
        main = spans[1] if len(spans) > 1 else L
        s["cable"] = {"pylon_height": r3(max(5.0, 0.22 * main)), "cables_per_side": max(4, int(main // 14))}
        s["girders"] = {"count": 2, "depth": 1.6, "width": 0.8}
    return s


TEMPLATES = [
    {"id": "house_g1", "kind": "building", "title": "House, ground plus one",
     "note": "10 by 9.5 m, flat roof with parapet", "params": {}},
    {"id": "house_gable", "kind": "building", "title": "Single-storey house, gable roof",
     "note": "9 by 9 m, pitched roof", "params": {"width": 9, "depth": 9, "floors": 1, "roof": "gable",
                                                   "wall_color": "#DDE3DA", "accent_color": "#5A6B5D"}},
    {"id": "house_30x40", "kind": "building", "title": "House on a 30 by 40 ft plot",
     "note": "9.14 by 12.19 m plot, G+1, example setbacks", "params": {
         "width": 6.9, "depth": 9.4, "floors": 2, "plot_width": 9.14, "plot_depth": 12.19,
         "setback_front": 1.5, "setback_rear": 1.0, "setback_left": 1.0, "setback_right": 1.0,
         "wall_color": "#E3E8EC", "accent_color": "#0B5D4B"}},
    {"id": "apartment_g3", "kind": "building", "title": "Walk-up block, ground plus three",
     "note": "12 by 10 m, four floors", "params": {"width": 12, "depth": 10, "floors": 4,
                                                   "wall_color": "#E4E0D8", "accent_color": "#3E5C76"}},
    {"id": "flyover", "kind": "bridge", "title": "Two-lane girder flyover",
     "note": "three spans, 25 + 30 + 25 m over a road", "params": {}},
    {"id": "truss_river", "kind": "bridge", "title": "Steel truss river bridge",
     "note": "two 48 m spans", "params": {"type": "truss", "spans": [48, 48], "crossing": "river",
                                         "clearance": 6, "pier": "wall"}},
    {"id": "cable_stayed", "kind": "bridge", "title": "Cable-stayed bridge",
     "note": "60 + 150 + 60 m, four lanes", "params": {"type": "cable_stayed", "spans": [60, 150, 60], "lanes": 4,
                                                      "crossing": "river", "clearance": 12, "pier": "wall"}},
]
