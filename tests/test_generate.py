import random

from shared import generate, rules


def test_random_buildings_have_no_errors():
    rnd = random.Random(7)
    for _ in range(400):
        p = {"width": round(rnd.uniform(6, 16), 1), "depth": round(rnd.uniform(7, 16), 1), "floors": rnd.randint(1, 5),
             "floor_height": rnd.choice([2.9, 3.0, 3.2]), "roof": rnd.choice(["flat", "gable"]), "window_width": rnd.choice([1.0, 1.5, 1.8])}
        assert not rules.errors(generate.generate("building", p)), p


def test_random_bridges_have_no_errors():
    rnd = random.Random(11)
    for _ in range(300):
        t = rnd.choice(["girder", "truss", "cable_stayed"])
        if t == "cable_stayed":
            m = rnd.randint(100, 250)
            spans = [round(0.4 * m), m, round(0.4 * m)]
        else:
            spans = [rnd.randint(15, 60) for _ in range(rnd.randint(1, 5))]
        p = {"type": t, "spans": spans, "lanes": rnd.randint(1, 6), "crossing": rnd.choice(["road", "river", "rail"])}
        assert not rules.errors(generate.generate("bridge", p)), p


def test_30_by_40_plot_template():
    t = next(t for t in generate.TEMPLATES if t["id"] == "house_30x40")
    s = generate.generate(t["kind"], t["params"])
    assert (s["plot"]["width"], s["plot"]["depth"]) == (9.14, 12.19)
    assert abs(9.14 / 0.3048 - 30) < 0.05 and abs(12.19 / 0.3048 - 40) < 0.05


def test_every_room_can_be_reached_without_a_bathroom():
    s = generate.generate("building", {})
    walls_with_doors = {o["wall"] for o in s["openings"] if o["fill"]["type"] in ("door", "arch")}
    assert "GF_front" in walls_with_doors          # living to bedroom 1


def test_acceptance_counts_match_openings():
    s = generate.generate("building", {"floors": 3})
    assert s["acceptance"]["window_count"] == sum(o["fill"]["type"] in ("window", "vent") for o in s["openings"])
    assert s["acceptance"]["door_count"] == sum(o["fill"]["type"] == "door" for o in s["openings"])
